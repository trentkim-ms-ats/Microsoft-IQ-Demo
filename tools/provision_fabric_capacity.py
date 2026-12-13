"""Provision an explicitly approved Azure Fabric F2 capacity and demo workspace."""

import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from tools import azure_demo_auth as auth, env_config, live_demo, provision_foundry_iq as search

API_VERSION = "2023-11-01"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
TAG = {"iq-demo-track": "fabric-f2"}
PENDING = "IQ_FABRIC_WORKSPACE_PENDING"
CONTEXT_KEYS = (
    "IQ_DEPLOYMENT_MODE", "IQ_M365_TENANT_ID", "IQ_M365_ADMIN_ACCOUNT",
    "IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT", "AZURE_CONFIG_DIR", "AZURE_OPENAI_SUBSCRIPTION",
    *auth.FABRIC_IDENTITY_KEYS,
    "IQ_FABRIC_SUBSCRIPTION", "IQ_FABRIC_RESOURCE_GROUP", "IQ_FABRIC_CAPACITY_NAME",
    "IQ_FABRIC_LOCATION", "IQ_FABRIC_WORKSPACE_NAME", "IQ_FABRIC_CAPACITY_ID", "FABRIC_WORKSPACE_ID", PENDING,
)


@contextmanager
def configuration_lock():
    if env_config.fcntl is None:
        raise ValueError("Fabric F2 configuration requires POSIX file locking.")
    fd = env_config._open(env_config.DEFAULT_PATH.with_suffix(".fabric.lock"), os.O_RDWR | os.O_CREAT)
    with os.fdopen(fd, "a+b") as lock:
        try:
            env_config.fcntl.flock(lock.fileno(), env_config.fcntl.LOCK_EX | env_config.fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Fabric F2 setup or migration is already running for this checkout.") from error
        yield


def _required(key, values=None):
    value = (os.environ if values is None else values).get(key, "").strip()
    if not value:
        raise ValueError(f"Set {key} for Azure-managed Fabric F2 provisioning.")
    return value


def configured(values=None):
    env = os.environ if values is None else values
    return bool(env.get("IQ_FABRIC_CAPACITY_NAME", "").strip())


@dataclass(frozen=True)
class Target:
    subscription: str
    group: str
    name: str
    location: str
    workspace_name: str

    @classmethod
    def from_environment(cls, values=None):
        env = os.environ if values is None else values
        auth.validate_topology(env)
        if not auth.single_tenant(env):
            raise ValueError("Azure-managed F2 setup requires the reviewed single-tenant configuration.")
        target = cls(
            str(UUID(_required("IQ_FABRIC_SUBSCRIPTION", env))),
            _required("IQ_FABRIC_RESOURCE_GROUP", env), _required("IQ_FABRIC_CAPACITY_NAME", env),
            _required("IQ_FABRIC_LOCATION", env), _required("IQ_FABRIC_WORKSPACE_NAME", env),
        )
        if not re.fullmatch(r"[a-z][a-z0-9]{2,62}", target.name):
            raise ValueError("Use a lowercase alphanumeric Fabric capacity name of 3-63 characters.")
        if not re.fullmatch(r"[A-Za-z0-9._()\-]{1,90}", target.group):
            raise ValueError("IQ_FABRIC_RESOURCE_GROUP has an invalid resource group name.")
        if not re.fullmatch(r"[a-z][a-z0-9]{1,63}", target.location):
            raise ValueError("Use an Azure region name such as eastus or centralus; F2 availability is checked before creation.")
        if (not env_config._safe_value(target.workspace_name) or not 1 <= len(target.workspace_name) <= 256
                or target.workspace_name.casefold() == "admin monitoring"):
            raise ValueError("Use a valid dedicated Fabric workspace display name.")
        if target.group.casefold() in {
            env.get(key, "").casefold()
            for key in ("IQ_SEARCH_RESOURCE_GROUP", "IQ_TRACK3_RESOURCE_GROUP", "AZURE_RESOURCE_GROUP")
        }:
            raise ValueError("Use a dedicated resource group for the billable F2 capacity.")
        return target

    @property
    def group_id(self):
        return f"/subscriptions/{self.subscription}/resourceGroups/{self.group}"

    @property
    def resource_id(self):
        return f"{self.group_id}/providers/Microsoft.Fabric/capacities/{self.name}"

    @property
    def description(self):
        return "Microsoft IQ demo: " + self.resource_id

    def plan(self, values=None):
        env = os.environ if values is None else values
        return {
            "resourceId": self.resource_id, "subscription": self.subscription, "location": self.location,
            "sku": {"name": "F2", "tier": "Fabric"}, "workspaceName": self.workspace_name,
            "capacityId": env.get("IQ_FABRIC_CAPACITY_ID") or None,
            "workspaceId": env.get("FABRIC_WORKSPACE_ID") or None,
            "cloudChanges": False,
            "warning": "F2 incurs charges while active. No automatic scaling, resuming, deletion or trial fallback.",
        }


def _url(path, version=API_VERSION):
    return f"{search.ARM}{path}?api-version={version}"


def _sku_available(target, token):
    path = f"/subscriptions/{target.subscription}/providers/Microsoft.Fabric/skus"
    url, seen, available = _url(path), set(), False
    while url:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.netloc != "management.azure.com"
                or parsed.path.casefold() != path.casefold() or parsed.fragment
                or url in seen or len(seen) >= 100):
            raise ValueError("Fabric SKU pagination was invalid; no capacity was created.")
        seen.add(url)
        data = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(data, dict) or not isinstance(data.get("value"), list):
            raise ValueError("Azure did not return a valid Fabric SKU list.")
        for item in data["value"]:
            if not isinstance(item, dict):
                raise ValueError("Azure returned an invalid Fabric SKU.")
            if item.get("name") == "F2" and str(item.get("resourceType", "")).casefold() == "capacities":
                locations = item.get("locations")
                if not isinstance(locations, list) or not all(isinstance(location, str) for location in locations):
                    raise ValueError("Azure returned invalid F2 region availability.")
                available |= target.location in {location.replace(" ", "").casefold() for location in locations}
        url = data.get("nextLink")
        if url is not None and not isinstance(url, str):
            raise ValueError("Azure returned an invalid Fabric SKU continuation link.")
    if not available:
        raise ValueError("F2 is not offered for this subscription/region; no different SKU or region was selected.")


def _quota_available(target, token):
    url = _url(f"/subscriptions/{target.subscription}/providers/Microsoft.Fabric/locations/{target.location}/usages")
    data = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
    if (not isinstance(data, dict) or not isinstance(data.get("value"), list)
            or not all(isinstance(item, dict) for item in data["value"])):
        raise ValueError("Azure did not return valid Fabric CU quota usage; no capacity was created.")
    matches = [item for item in data["value"] if isinstance(item.get("name"), dict)
               and item["name"].get("value") == "CapacityQuota"]
    if len(matches) != 1:
        raise ValueError("Azure did not return one Fabric CapacityQuota; no unlimited quota was assumed.")
    quota = matches[0]
    limit, usage = quota.get("limit"), quota.get("currentValue")
    if (quota.get("unit") != "CU" or any(not isinstance(value, int) or isinstance(value, bool) or value < 0
                                       for value in (limit, usage))):
        raise ValueError("Azure returned invalid Fabric CU quota units or values; no capacity was created.")
    available = limit - usage
    if available < 2:
        raise ValueError(
            f"Fabric F2 requires 2 available CU in {target.location}; subscription {target.subscription} "
            f"has quota {limit}, usage {usage}, available {available}. Request a Fabric regional quota increase "
            "in Azure Quotas, then resume the same target. No capacity or workspace was created."
        )
    return {"limit": limit, "usage": usage, "available": available, "required": 2}


def _verify_capacity(target, data, account, *, ready=True):
    if not isinstance(data, dict):
        raise ValueError("Azure returned an invalid Fabric capacity.")
    props, sku, tags = data.get("properties"), data.get("sku"), data.get("tags")
    if (not isinstance(props, dict) or not isinstance(sku, dict) or not isinstance(tags, dict)
            or not isinstance(props.get("administration"), dict)):
        raise ValueError("Azure returned invalid F2 capacity properties, SKU, ownership or administration.")
    members = props["administration"].get("members")
    if (str(data.get("id", "")).casefold() != target.resource_id.casefold()
            or str(data.get("location", "")).replace(" ", "").casefold() != target.location
            or str(data.get("type", "")).casefold() != "microsoft.fabric/capacities"
            or sku.get("name") != "F2" or sku.get("tier") != "Fabric"
            or not isinstance(members, list) or not all(isinstance(member, str) for member in members)
            or {member.casefold() for member in members} != {account}
            or any(tags.get(key) != value for key, value in TAG.items())):
        raise ValueError("Existing capacity differs from the dedicated F2 target; refusing to resize or overwrite it.")
    if ready and (props.get("provisioningState") != "Succeeded" or props.get("state") != "Active"):
        raise ValueError("The F2 capacity is not active and successfully provisioned; no automatic resume or scaling.")


def _save(settings, original_env):
    pins = {key: os.environ[key] for key in CONTEXT_KEYS if key in os.environ}
    before = {key: os.environ.get(key, "") for key in pins.keys() | settings.keys()}
    values = pins | settings
    env_config.write_env_defaults(
        values, environ=original_env, fill_empty=True, match_existing=before,
        replace_existing={key: before[key] for key in before},
    )
    saved = {}
    env_config.load_env(environ=saved)
    if any(saved.get(key) != value for key, value in settings.items()):
        raise ValueError("Fabric bindings could not be saved; preserve cloud resources and inspect .env before retrying.")
    os.environ.update(settings)


def _fabric_capacity(target, token):
    saved = os.environ.get("IQ_FABRIC_CAPACITY_ID", "").strip()
    for attempt in range(60):
        rows = auth.fabric_collection("capacities", token)
        matches = [row for row in rows if row.get("displayName") == target.name]
        if len(matches) > 1:
            raise ValueError("Multiple Fabric capacities match the selected Azure resource; reconcile manually.")
        if matches:
            capacity = matches[0]
            capacity_id = str(UUID(str(capacity.get("id", ""))))
            if (capacity.get("sku") != "F2" or capacity.get("state") != "Active"
                    or str(capacity.get("region", "")).replace(" ", "").casefold() != target.location
                    or (capacity.get("azureResourceId") is not None
                        and str(capacity["azureResourceId"]).casefold() != target.resource_id.casefold())
                    or (saved and capacity_id != str(UUID(saved)))):
                raise ValueError("Fabric did not confirm the selected active F2 capacity, region, Azure resource and saved ID.")
            return capacity_id
        if attempt != 59:
            time.sleep(5)
    raise ValueError("The Azure F2 capacity is not visible in Fabric yet; rerun the same stage, not a second purchase.")


def _workspace(target, capacity, token, original_env):
    created = False
    pinned = os.environ.get("FABRIC_WORKSPACE_ID", "").strip()
    if pinned:
        item = live_demo._json_request(
            f"{FABRIC_API}/workspaces/{str(UUID(pinned))}", token=token, no_redirect=True, expected_status=200,
        )
    else:
        rows = auth.fabric_collection("workspaces", token)
        matches = [row for row in rows if str(row.get("displayName", "")).casefold() == target.workspace_name.casefold()]
        if len(matches) > 1:
            raise ValueError("Multiple matching workspace names; no new workspace was created.")
        if matches:
            item = matches[0]
            if item.get("description") != target.description:
                raise ValueError("An unpinned workspace with this name is not owned by this F2 deployment.")
        else:
            if os.environ.get(PENDING):
                raise ValueError("A prior workspace POST is unconfirmed. Reconcile it in Fabric; no POST was retried.")
            _save({PENDING: str(uuid4())}, original_env)
            created = True
            item = live_demo._json_request(
                f"{FABRIC_API}/workspaces", method="POST", token=token, no_redirect=True, expected_status=201,
                body={"displayName": target.workspace_name, "description": target.description, "capacityId": capacity},
            )
        if not isinstance(item, dict):
            raise ValueError("Fabric did not confirm the workspace creation; inspect the pending operation.")
        workspace = str(UUID(str(item.get("id", ""))))
        item = live_demo._json_request(
            f"{FABRIC_API}/workspaces/{workspace}", token=token, no_redirect=True, expected_status=200,
        )
    if (not isinstance(item, dict) or item.get("type") != "Workspace"
            or item.get("capacityId") != capacity
            or item.get("displayName") != target.workspace_name):
        raise ValueError("Fabric workspace name/type/capacity does not match; no reassignment was attempted.")
    workspace = str(UUID(str(item.get("id", ""))))
    if pinned and workspace != str(UUID(pinned)):
        raise ValueError("Fabric returned a different workspace ID.")
    _save({"FABRIC_WORKSPACE_ID": workspace, PENDING: ""}, original_env)
    return workspace, created


def provision(target, identity, original_env, *, check_only=False):
    if check_only:
        return _provision(target, identity, original_env, check_only=True)
    if set(CONTEXT_KEYS).intersection(original_env):
        raise ValueError("Unset Fabric deployment process overrides before applying; use the reviewed .env configuration.")
    with configuration_lock():
        current = {}
        env_config.load_env(environ=current)
        if any(current.get(key, "") != os.environ.get(key, "") for key in CONTEXT_KEYS):
            raise ValueError("Fabric configuration changed before setup; reload and review it before creating resources.")
        return _provision(target, identity, original_env)


def _provision(target, identity, original_env, *, check_only=False):
    if identity.tenant != _required("IQ_M365_TENANT_ID") or identity.account != _required("IQ_M365_ADMIN_ACCOUNT").casefold():
        raise ValueError("Fabric F2 must be provisioned by the pinned single-tenant administrator.")
    token = identity.token(scope=f"{search.ARM}/.default", subscription=target.subscription)
    provider = identity.cli(
        "provider", "show", "--namespace", "Microsoft.Fabric", "--subscription", target.subscription,
        "--query", "registrationState",
    )
    if provider != "Registered":
        raise ValueError("Register Microsoft.Fabric through the reviewed azure-providers stage first.")
    _sku_available(target, token)
    url = _url(target.resource_id)
    data = search._optional(url, token)
    if data is not None:
        _verify_capacity(target, data, identity.account, ready=False)
    elif os.environ.get("IQ_FABRIC_CAPACITY_ID") or os.environ.get("FABRIC_WORKSPACE_ID"):
        raise ValueError("The saved capacity is missing in Azure; do not purchase a replacement automatically.")
    quota = _quota_available(target, token) if data is None else None
    if check_only:
        if data is not None:
            _verify_capacity(target, data, identity.account)
        return target.plan() | {
            "status": "ready" if data is not None else "not-provisioned", "f2Offered": True,
            "quota": quota if quota is not None else {"required": 0, "reason": "Reusing the verified existing F2."},
        }
    capacity_created = data is None
    if capacity_created:
        group_url = _url(target.group_id, search.RESOURCE_GROUP_API)
        if search._optional(group_url, token) is None:
            live_demo._json_request(
                group_url, method="PUT", token=token, no_redirect=True, extra_headers={"If-None-Match": "*"},
                body={"location": target.location, "tags": TAG}, expected_status=201,
            )
        else:
            resources = identity.cli(
                "resource", "list", "--subscription", target.subscription, "--resource-group", target.group,
            )
            if resources:
                raise ValueError("The dedicated Fabric group contains other resources; review ownership before creating F2.")
        live_demo._json_request(
            url, method="PUT", token=token, no_redirect=True, extra_headers={"If-None-Match": "*"},
            body={"location": target.location, "sku": {"name": "F2", "tier": "Fabric"}, "tags": TAG,
                  "properties": {"administration": {"members": [identity.account]}}},
        )
    for attempt in range(90):
        data = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        _verify_capacity(target, data, identity.account, ready=False)
        props = data["properties"]
        if props.get("provisioningState") == "Succeeded" and props.get("state") == "Active":
            break
        if props.get("provisioningState") in ("Failed", "Canceled", "Deleting") or props.get("state") in (
            "Failed", "Deleting", "Suspending", "Suspended", "Pausing", "Paused",
        ):
            raise ValueError("F2 provisioning is failed, canceled or paused. Inspect Azure; no resize or resume was attempted.")
        if attempt == 89:
            raise ValueError("F2 is still provisioning. Rerun this stage to reconcile the same resource.")
        time.sleep(10)
    _verify_capacity(target, data, identity.account)
    fabric_token = identity.token(resource="https://api.fabric.microsoft.com")
    capacity = _fabric_capacity(target, fabric_token)
    _save({"IQ_FABRIC_CAPACITY_ID": capacity}, original_env)
    workspace, workspace_created = _workspace(target, capacity, fabric_token, original_env)
    return target.plan() | {"status": "succeeded", "capacityId": capacity, "workspaceId": workspace,
                            "cloudChanges": capacity_created or workspace_created}
