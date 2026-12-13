"""Create and verify narrowly scoped Work IQ spending policies."""

import hashlib
import json
import re
from dataclasses import dataclass
from urllib.parse import urlencode
from uuid import UUID

GRAPH_BETA = "https://graph.microsoft.com/beta"
COST = GRAPH_BETA + "/copilot/costManagement"
POLICIES = COST + "/spendingPolicies"
POLICY_READ_SCOPE = "CopilotCostManagement-Policy.Read.All"
POLICY_WRITE_SCOPE = "CopilotCostManagement-Policy.ReadWrite.All"
USER_READ_SCOPE = "CopilotCostManagement-UserData.Read.All"
ASSIGN_SCOPE = "CopilotCostManagement-Assignment.ReadWrite.All"
SELECTED_GROUPS = "microsoft.graph.selectedGroupsSpendingPolicy"
ASSIGNED_GROUPS = f"/{SELECTED_GROUPS}/assignedGroups"
LIMITED_CREDITS = "#microsoft.graph.limitedCostManagementQuantity"
MODE = "IQ_WORKIQ_BILLING_MODE"
REVIEW = "IQ_WORKIQ_BILLING_REVIEW_SHA256"
POLICY = "IQ_WORKIQ_BILLING_POLICY_ID"
PENDING = ("IQ_WORKIQ_BILLING_CREATE_ID", "IQ_WORKIQ_BILLING_LINK_ID", "IQ_WORKIQ_BILLING_GROUP_CREATE_ID")


class BillingError(ValueError):
    """The selected user's effective Work IQ billing could not be verified."""


def reuses_effective_policy(values):
    mode = values.get(MODE, "").strip() or "managed"
    if mode not in ("managed", "existing-effective"):
        raise BillingError(f"{MODE} must be managed or existing-effective.")
    if mode == "existing-effective" and any(values.get(key, "").strip() for key in PENDING):
        raise BillingError("Reconcile pending billing/group writes before reusing an existing effective policy; do not erase reservations.")
    return mode == "existing-effective"


def validate_reuse_settings(values):
    _id(values.get(POLICY), "Approved effective policy ID")
    if not re.fullmatch(r"[a-f0-9]{64}", values.get(REVIEW, "")):
        raise BillingError("Review and explicitly approve the existing effective policy in wizard step 4 first.")


def review_digest(review):
    return hashlib.sha256(json.dumps(review, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _id(value, label):
    try:
        return str(UUID(str(value)))
    except ValueError:
        raise BillingError(f"{label} must be a UUID.") from None


@dataclass(frozen=True)
class BillingTarget:
    subscription: str
    resource_group: str
    region: str
    monthly_credits: int

    @classmethod
    def parse(cls, subscription, resource_group, region, monthly_credits):
        if not re.fullmatch(r"[a-zA-Z0-9._()-]{1,90}", resource_group) or resource_group.endswith("."):
            raise BillingError("Specify the approved Azure billing resource group name.")
        if not re.fullmatch(r"[A-Z][A-Za-z0-9]{0,63}", region):
            raise BillingError("Specify a supported billing geography key, such as UnitedStates, not an Azure region.")
        if not re.fullmatch(r"[1-9][0-9]{0,15}", monthly_credits) or int(monthly_credits) >= 2**53:
            raise BillingError("Specify an approved positive whole-number monthly Copilot Credits limit.")
        return cls(_id(subscription, "Billing subscription ID"), resource_group, region, int(monthly_credits))

    def instrument(self):
        return {"billingSubscriptionId": self.subscription, "billingResourceGroup": self.resource_group,
                "billingRegion": self.region}

    def limit(self):
        return {"@odata.type": LIMITED_CREDITS, "value": self.monthly_credits, "unit": "copilotCredit"}

    def verify(self, policy):
        instrument = policy.get("billingInstrument")
        if (policy.get("billingMethods") != "payAsYouGo" or not isinstance(instrument, dict)
                or instrument.get("billingRegion") != self.region
                or any(str(instrument.get(key, "")).casefold() != value.casefold()
                       for key, value in self.instrument().items() if key != "billingRegion")):
            raise BillingError("The policy differs from the approved pay-as-you-go billing target.")
        if any(not _bounded_credit_limit(policy.get(key)) or policy[key]["value"] != self.monthly_credits
               for key in ("periodLimit", "perUserLimit")):
            raise BillingError("The policy differs from the approved monthly policy and per-user limits.")


def inventory(graph):
    policies = graph.collection(POLICIES + "?$select=id,status")
    return {"count": len(policies), "enabled": sum(policy.get("status") == "enabled" for policy in policies)}


def _balance(graph, user_id):
    result = graph.request("GET", f"{COST}/userBalances/{user_id}?$expand=serviceBalances")
    if _id(result.get("id"), "Balance user ID") != user_id:
        raise BillingError("Graph returned the balance of a different user.")
    rows = result.get("serviceBalances")
    unevaluated = result.get("unevaluatedServices", [])
    if (not isinstance(rows, list) or not isinstance(unevaluated, list)
            or any(not isinstance(row, dict) or not isinstance(row.get("serviceId"), str)
                   or not row["serviceId"] for row in (*rows, *unevaluated))
            or any(row.get("serviceId") == "workIQ" for row in unevaluated)
            or result.get("serviceBalances@odata.nextLink") or result.get("unevaluatedServices@odata.nextLink")):
        raise BillingError("Graph did not return a complete Work IQ billing decision for the selected user.")
    matches = [row for row in rows if row.get("serviceId") == "workIQ"]
    if len(matches) > 1:
        raise BillingError("Graph returned conflicting Work IQ billing decisions.")
    if not matches and "unevaluatedServices" not in result:
        raise BillingError("Graph did not report whether Work IQ evaluation was complete.")
    return matches[0] if matches else None


def _verify_policy(policy, policy_id, *, assigning=False):
    if _id(policy.get("id"), "Spending policy ID") != policy_id:
        raise BillingError("Graph returned a different spending policy.")
    allowed_states = ("enabled", "disabled") if assigning else ("enabled",)
    status = policy.get("status")
    if status == "provisioning":
        raise BillingError("The spending policy is still provisioning; wait for its state to propagate.")
    if status == "provisioningFailed":
        raise BillingError("The spending policy failed to provision; inspect it in Microsoft 365.")
    if status not in allowed_states:
        raise BillingError("The selected spending policy is not in the required ready state.")
    methods = policy.get("billingMethods")
    instrument = policy.get("billingInstrument")
    if not isinstance(methods, str) or "payAsYouGo" not in methods.split(",") or not isinstance(instrument, dict):
        raise BillingError("The policy has no verified, provisioned pay-as-you-go Azure billing target.")
    if instrument.get("provisioningStatus") == "inProgress":
        raise BillingError("The Azure billing resource is still provisioning; wait before applying this policy.")
    if instrument.get("provisioningStatus") == "failed":
        raise BillingError("Azure billing resource provisioning failed; inspect the approved billing target.")
    if instrument.get("provisioningStatus") != "succeeded":
        raise BillingError("The policy has no verified, provisioned pay-as-you-go Azure billing target.")
    subscription = _id(instrument.get("billingSubscriptionId"), "Billing subscription ID")
    group = instrument.get("billingResourceGroup")
    resource = instrument.get("billingResourceId")
    if (not isinstance(group, str) or not re.fullmatch(r"[a-zA-Z0-9._()-]{1,90}", group)
            or not isinstance(resource, str) or not re.fullmatch(
                rf"/subscriptions/{subscription}/resourceGroups/{re.escape(group)}"
                r"/providers/Microsoft\.PowerPlatform/accounts/[^/\s?#]+", resource, re.IGNORECASE)):
        raise BillingError("The policy's Azure billing resource does not match its subscription and resource group.")


def _bounded_credit_limit(container):
    return (isinstance(container, dict) and container.get("unit") == "copilotCredit"
            and container.get("@odata.type") == LIMITED_CREDITS
            and type(container.get("value")) in (int, float) and 0 < container["value"] < float("inf"))


def _validate_workiq_only(graph, path, policy):
    if (policy.get("@odata.type") != f"#{SELECTED_GROUPS}"
            or not _bounded_credit_limit(policy.get("periodLimit"))):
        raise BillingError("Use a selected-groups policy with a finite positive monthly credit cap.")
    settings = graph.collection(path + "/serviceSettings")
    services = [setting.get("serviceId") for setting in settings]
    if (any(not isinstance(service, str) or not service for service in services)
            or len(set(services)) != len(services)
            or any(setting.get("state") not in ("enabled", "disabled") for setting in settings)
            or [setting.get("serviceId") for setting in settings if setting["state"] == "enabled"] != ["workIQ"]):
        raise BillingError("The approved spending policy must enable Work IQ only.")


def _validate_group(graph, group_id, user_id, *, name=None):
    group = graph.request(
        "GET", f"/groups/{group_id}?$select=id,displayName,groupTypes,securityEnabled,mailEnabled,isAssignableToRole,visibility",
    )
    role_assignable = group.get("isAssignableToRole", True)
    if (_id(group.get("id"), "Approved group ID") != group_id or group.get("groupTypes") != []
            or group.get("securityEnabled") is not True or group.get("mailEnabled") is not False
            or (role_assignable is not False and role_assignable is not None)
            or group.get("visibility") not in (None, "Private")):
        raise BillingError("Use a private, static, non-mail-enabled security group that cannot be assigned directory roles.")
    if name is not None and group.get("displayName") != name:
        raise BillingError("The live group name differs from the reviewed billing group name.")
    members = graph.collection(f"{GRAPH_BETA}/groups/{group_id}/members")
    if [(item.get("@odata.type"), item.get("id")) for item in members] != [("#microsoft.graph.user", user_id)]:
        raise BillingError("The approved billing group must contain only the selected query user.")


def _assigned_group_ids(graph, path):
    return [_id(item.get("id"), "Assigned group ID") for item in graph.collection(path + ASSIGNED_GROUPS)]


def _assign_group(graph, policy_id, group_id, user_id, *, target=None, may_link=True, before_link=None):
    path = f"{POLICIES}/{policy_id}"
    policy, headers = graph.request("GET", path, with_headers=True)
    _verify_policy(policy, policy_id, assigning=True)
    if target is not None:
        target.verify(policy)
    _validate_workiq_only(graph, path, policy)
    _validate_group(graph, group_id, user_id)
    group_ids = _assigned_group_ids(graph, path)
    if group_ids == [group_id]:
        return "verified"
    if group_ids:
        raise BillingError("The policy already has a different audience; no assignment was changed.")
    if not may_link:
        raise BillingError("The effective decision has no matching group link; no assignment was changed.")
    if policy["status"] != "disabled":
        raise BillingError("An enabled selected-groups policy returned no audience; no assignment was changed.")
    etag = headers.get("ETag")
    if not isinstance(etag, str) or not re.fullmatch(r'(?:W/)?"[^"\r\n]+"', etag):
        raise BillingError("Graph did not return a policy ETag; no assignment was changed.")
    if before_link is not None:
        before_link()
    graph.request("POST", path + ASSIGNED_GROUPS + "/$ref", {"@odata.id": f"{GRAPH_BETA}/groups/{group_id}"},
                  headers={"If-Match": etag}, expected_status=204)
    if _assigned_group_ids(graph, path) != [group_id]:
        raise BillingError("Graph did not confirm the linked group. Inspect the policy before retrying.")
    return "linked"


def _effective_policy_id(balance):
    if balance is None:
        raise BillingError("No effective Work IQ decision is visible for this user; check assignment or propagation.")
    if balance.get("isConsumptionAllowed") is not True or balance.get("accessDecisionReason") != "allowed":
        reason = balance.get("accessDecisionReason")
        detail = f" ({reason})" if reason in ("notEntitled", "limitExhausted") else ""
        raise BillingError(f"Microsoft Graph does not allow Work IQ consumption for this user{detail}.")
    return _id(balance.get("spendingPolicyId"), "Effective spending policy ID")


def _verify_effective_policy(graph, balance, expected_id=None, *, target=None):
    policy_id = _effective_policy_id(balance)
    if expected_id is not None and policy_id != expected_id:
        raise BillingError("The effective Work IQ policy differs from the approved demo policy.")
    policy = graph.request("GET", f"{POLICIES}/{policy_id}")
    _verify_policy(policy, policy_id)
    if target is not None:
        target.verify(policy)
    return policy_id


def effective_policy_review(graph, tenant, user_id, *, approved_policy=None):
    """Read the actual allowed decision and its policy without changing its audience or limits."""
    user_id = _id(user_id, "Query user ID")
    policy_id = _effective_policy_id(_balance(graph, user_id))
    if approved_policy is not None and policy_id != _id(approved_policy, "Approved effective policy ID"):
        raise BillingError("The effective Work IQ policy differs from the saved policy ID; re-review it first.")
    path = f"{POLICIES}/{policy_id}"
    policy = graph.request("GET", path)
    _verify_policy(policy, policy_id)
    if (not isinstance(policy.get("@odata.type"), str) or not policy["@odata.type"]
            or not isinstance(policy.get("displayName"), str) or not policy["displayName"]
            or not isinstance(policy.get("periodLimit"), dict) or not policy["periodLimit"].get("@odata.type")):
        raise BillingError("The effective policy's scope, name or monthly limit was not returned for review.")
    settings = graph.collection(path + "/serviceSettings")
    services = [item.get("serviceId") for item in settings]
    if (any(not isinstance(service, str) or not service for service in services)
            or len(services) != len(set(services))
            or any(item.get("state") not in ("enabled", "disabled") for item in settings)
            or not any(item["serviceId"] == "workIQ" and item["state"] == "enabled" for item in settings)):
        raise BillingError("The effective policy does not have verified enabled Work IQ service settings.")
    groups = sorted(_assigned_group_ids(graph, path)) if policy["@odata.type"] == f"#{SELECTED_GROUPS}" else None
    return {
        "tenant": _id(tenant, "M365 tenant"), "queryUserId": user_id, "policyId": policy_id,
        "policy": {key: policy.get(key) for key in (
            "@odata.type", "displayName", "status", "billingMethods", "billingInstrument", "periodLimit", "perUserLimit",
        )},
        "serviceSettings": sorted(
            [{key: value for key, value in item.items() if key not in ("@odata.context", "@odata.etag")} for item in settings],
            key=lambda item: item["serviceId"],
        ),
        "assignedGroupIds": groups,
    }


def verify_review(review, values):
    validate_reuse_settings(values)
    if review["policyId"] != _id(values[POLICY], "Approved effective policy ID") or review_digest(review) != values[REVIEW]:
        raise BillingError("The effective policy or reviewed billing details changed; re-review wizard step 4 before continuing.")


def verify_user(graph, user_id, *, approved_policy=None, approved_group=None):
    """Require the selected user's effective Work IQ decision, not just group membership."""
    user_id = _id(user_id, "Query user ID")
    if approved_group is not None and approved_policy is None:
        raise BillingError("Linking an approved billing group requires a policy ID.")
    if approved_policy is not None:
        approved_policy = _id(approved_policy, "Approved spending policy ID")
    if approved_group is not None:
        approved_group = _id(approved_group, "Approved billing group ID")
    balance = _balance(graph, user_id)
    if balance is None and approved_group is not None:
        _assign_group(graph, approved_policy, approved_group, user_id)
        balance = _balance(graph, user_id)
    return _verify_effective_policy(graph, balance, approved_policy)


def _by_name(graph, path, name):
    escaped = name.replace("'", "''")
    query = urlencode({"$filter": f"displayName eq '{escaped}'", "$select": "id,displayName"})
    return graph.collection(f"{path}?{query}")


def _resolve_name(graph, path, name, pinned_id, label):
    matches = _by_name(graph, path, name)
    if len(matches) != 1 or matches[0].get("displayName") != name:
        raise BillingError(f"The reviewed {label} name did not resolve to one exact match.")
    resolved = _id(matches[0].get("id"), f"{label} ID")
    if pinned_id is not None and pinned_id != resolved:
        raise BillingError(f"The reviewed {label} name conflicts with the selected ID.")
    return resolved


def discover_group(graph, user_id, *, name=None, group_id=None):
    if name is not None:
        group_id = _resolve_name(graph, "/groups", name, group_id, "billing group")
    if group_id is None:
        raise BillingError("No billing group is linked. Specify the exact approved --billing-group-name.")
    _validate_group(graph, group_id, user_id, name=name)
    return group_id


def discover_ids(graph, user_id, *, policy_id=None, group_id=None, policy_name=None, group_name=None, target=None):
    """Resolve existing verified IDs without changing the Graph policy or group."""
    balance = _balance(graph, user_id)
    effective_id = _effective_policy_id(balance) if balance is not None else None
    if effective_id is not None and policy_id not in (None, effective_id):
        raise BillingError("The effective Work IQ policy differs from the saved policy ID.")
    policy_id = policy_id or effective_id
    if policy_name is not None:
        policy_id = _resolve_name(graph, POLICIES, policy_name, policy_id, "spending policy")
    if policy_id is None:
        raise BillingError("No effective Work IQ policy was found. Specify the exact approved --billing-policy-name.")

    path = f"{POLICIES}/{policy_id}"
    policy = graph.request("GET", path)
    _verify_policy(policy, policy_id, assigning=effective_id is None)
    if policy_name is not None and policy.get("displayName") != policy_name:
        raise BillingError("The live policy name differs from the reviewed spending policy name.")
    if target is not None:
        target.verify(policy)
    _validate_workiq_only(graph, path, policy)
    assigned = _assigned_group_ids(graph, path)
    if len(assigned) > 1 or (assigned and group_id not in (None, assigned[0])):
        raise BillingError("The spending policy has a different or non-exclusive group audience.")
    if not assigned and policy["status"] != "disabled":
        raise BillingError("An enabled selected-groups policy returned no audience.")
    group_id = discover_group(graph, user_id, name=group_name, group_id=assigned[0] if assigned else group_id)
    return group_id, policy_id, effective_id is not None


def create_policy(graph, user_id, target, *, reserve):
    """Create only an unassigned policy; reserve local state before the non-idempotent POST."""
    display_name = "IQ Workshop Work IQ " + UUID(user_id).hex
    if _by_name(graph, POLICIES, display_name):
        raise BillingError(f"Policy {display_name!r} already exists. Review it and pin its exact policy ID; no duplicate was made.")
    reserve()
    created = graph.request("POST", POLICIES, {
        "@odata.type": f"#{SELECTED_GROUPS}", "displayName": display_name,
        "periodLimit": target.limit(), "perUserLimit": target.limit(),
        "billingMethods": "payAsYouGo", "billingInstrument": target.instrument(),
        "serviceSettings": [{"serviceId": "workIQ", "state": "enabled"}],
    }, expected_status=201)
    if (created.get("@odata.type") != f"#{SELECTED_GROUPS}" or created.get("displayName") != display_name
            or created.get("status") != "disabled"):
        raise BillingError(f"Creation of policy {display_name!r} could not be verified. Inspect it before resuming.")
    return _id(created.get("id"), "Created spending policy ID")


def apply_assignment(graph, user_id, group_id, policy_id, *, target, create, reserve_link, result):
    """Refuse to replace another effective decision and verify the actual assignment."""
    balance = _balance(graph, user_id)
    if balance is not None and _effective_policy_id(balance) != policy_id:
        raise BillingError("The user already has a different effective Work IQ policy; no billing was changed.")
    if policy_id is None:
        _validate_group(graph, group_id, user_id)
        policy_id = create()
    result["policyId"] = policy_id

    def before_link():
        if _balance(graph, user_id) is not None:
            raise BillingError("The effective Work IQ decision changed during setup; no group was linked.")
        reserve_link()

    result["assignment"] = _assign_group(
        graph, policy_id, group_id, user_id, target=target, may_link=balance is None, before_link=before_link,
    )
    _verify_effective_policy(graph, _balance(graph, user_id), policy_id, target=target)
