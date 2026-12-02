import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from tools import env_config, provision_workiq_billing as setup, workiq_billing as billing


USER, POLICY, GROUP, SUBSCRIPTION, OTHER = (str(UUID(int=n)) for n in range(1, 6))
M365, AZURE, ADMIN_ID = (str(UUID(int=n)) for n in range(6, 9))
UPN, ADMIN = "query@example.com", "admin@example.com"
POLICY_URL = f"{billing.POLICIES}/{POLICY}"
BALANCE = f"{billing.COST}/userBalances/{USER}?$expand=serviceBalances"
ASSIGNED = f"{POLICY_URL}/{billing.SELECTED_GROUPS}/assignedGroups"
MEMBERS = f"{billing.GRAPH_BETA}/groups/{GROUP}/members"
DISPLAY_NAME = "IQ Workshop Work IQ " + UUID(USER).hex
GROUP_NAME = "Alex's Work IQ billing"
DECISION = {"serviceId": "workIQ", "spendingPolicyId": POLICY,
            "isConsumptionAllowed": True, "accessDecisionReason": "allowed"}
APPLY = ["--apply", "--confirm-tenant", M365, "--confirm-user", UPN, "--ack-preview-and-billing"]
DISCOVER = ["--discover-ids"]
GROUP_ONLY = [*DISCOVER, "group", "--billing-group-name", GROUP_NAME]
NAMED = [*DISCOVER, "--billing-policy-name", DISPLAY_NAME, "--billing-group-name", GROUP_NAME]


class WorkIQBillingTests(unittest.TestCase):
    def setUp(self):
        self.graph = Mock(request=Mock(side_effect=self.request), collection=Mock(side_effect=self.collection))
        self.policy = {
            "id": POLICY, "@odata.type": f"#{billing.SELECTED_GROUPS}", "status": "enabled", "displayName": DISPLAY_NAME,
            "billingMethods": "prepaidCredits,payAsYouGo",
            "billingInstrument": {
                "billingSubscriptionId": SUBSCRIPTION, "billingResourceGroup": "approved",
                "provisioningStatus": "succeeded",
                "billingResourceId": (
                    f"/subscriptions/{SUBSCRIPTION}/resourceGroups/approved/providers/Microsoft.PowerPlatform/accounts/policy"
                ),
            },
            "periodLimit": {"@odata.type": "#microsoft.graph.limitedCostManagementQuantity",
                            "unit": "copilotCredit", "value": 500},
        }
        self.group = {"id": GROUP, "displayName": GROUP_NAME, "groupTypes": [], "securityEnabled": True,
                      "mailEnabled": False, "isAssignableToRole": False, "visibility": "Private"}
        self.group_members = [{"@odata.type": "#microsoft.graph.user", "id": USER}]
        self.service_settings = [{"serviceId": "workIQ", "state": "enabled"}]
        self.assigned = []
        self.balance = {"id": USER, "serviceBalances": [dict(DECISION)], "unevaluatedServices": []}
        self.etag = 'W/"1"'
        self.applied = []
        self.propagate = True
        self.collision = []
        self.groups_by_name = [{"id": GROUP, "displayName": GROUP_NAME}]
        self.errors = {}

    def request(self, method, url, body=None, **options):
        if error := self.errors.get((method, url)):
            raise error
        if (method, url) == ("POST", billing.POLICIES):
            self.applied.append((url, body, options))
            self.assertTrue(self._saved()[setup.CREATE_ID])
            self.policy.update(body, status="disabled")
            return self.policy
        if method == "POST":
            self.applied.append((url, body, options))
            self.assigned.append({"id": GROUP})
            if self.propagate:
                self.policy["status"] = "enabled"
                self.balance["serviceBalances"].append(dict(DECISION))
            return {}
        if (method, url) == ("GET", BALANCE):
            return self.balance
        if (method, url) == ("GET", POLICY_URL):
            return (self.policy, {"ETag": self.etag}) if options.get("with_headers") else self.policy
        if method == "GET" and url.startswith(f"/groups/{GROUP}?"):
            return self.group
        if (method, url) == ("GET", "/me?$select=id,userPrincipalName"):
            return {"id": ADMIN_ID, "userPrincipalName": ADMIN}
        if method == "GET" and url.startswith("/users/query%40example.com?"):
            return {"id": USER, "userPrincipalName": UPN, "accountEnabled": True, "userType": "Member"}
        raise AssertionError((method, url))

    def collection(self, url):
        if url.startswith("/groups?"):
            self.assertEqual(parse_qs(urlsplit(url).query), {
                "$filter": ["displayName eq 'Alex''s Work IQ billing'"], "$select": ["id,displayName"],
            })
            return self.groups_by_name
        if url.startswith(billing.POLICIES + "?"):
            self.assertEqual(parse_qs(urlsplit(url).query), {
                "$filter": [f"displayName eq '{DISPLAY_NAME}'"], "$select": ["id,displayName"],
            })
            return self.collision
        return {MEMBERS: self.group_members, ASSIGNED: self.assigned,
                POLICY_URL + "/serviceSettings": self.service_settings,
                "/organization?$select=id": [{"id": M365}],
                f"/users/{USER}/transitiveMemberOf": []}[url]

    def assignment(self):
        billing.verify_user(self.graph, USER, approved_policy=POLICY, approved_group=GROUP)

    def test_existing_effective_billing_reuses_policy_without_writing(self):
        billing.verify_user(self.graph, USER)
        self.assignment()
        self.assertFalse(self.applied)
        self.graph.collection.assert_not_called()

    def test_assignment_uses_etag_and_rechecks_effective_user_entitlement(self):
        self.balance["serviceBalances"] = []
        self.policy["status"] = "disabled"
        self.assignment()
        self.assertEqual(self.applied, [(
            ASSIGNED + "/$ref", {"@odata.id": f"{billing.GRAPH_BETA}/groups/{GROUP}"},
            {"headers": {"If-Match": 'W/"1"'}, "expected_status": 204},
        )])
        self.assignment()
        self.assertEqual(len(self.applied), 1)

    def test_pending_decision_is_not_success_and_does_not_repeat_group_write(self):
        self.balance["serviceBalances"] = []
        self.policy["status"] = "disabled"
        self.propagate = False
        with self.assertRaisesRegex(billing.BillingError, "propagation"):
            self.assignment()
        with self.assertRaisesRegex(billing.BillingError, "propagation"):
            self.assignment()
        self.assertEqual(len(self.applied), 1)

    def test_unknown_billing_and_explicit_denial_never_link_a_group(self):
        self.balance["serviceBalances"][0].update(isConsumptionAllowed=False, accessDecisionReason="limitExhausted")
        with self.assertRaisesRegex(billing.BillingError, "limitExhausted"):
            self.assignment()
        self.balance["serviceBalances"] = []
        self.balance["unevaluatedServices"] = [{"serviceId": "workIQ"}]
        with self.assertRaisesRegex(billing.BillingError, "complete"):
            self.assignment()
        self.balance["unevaluatedServices"] = [{}]
        with self.assertRaisesRegex(billing.BillingError, "complete"):
            self.assignment()
        self.assertFalse(self.applied)

    def test_policy_requires_provisioned_azure_target_even_if_user_is_allowed(self):
        del self.policy["billingInstrument"]["provisioningStatus"]
        with self.assertRaisesRegex(billing.BillingError, "provisioned"):
            billing.verify_user(self.graph, USER)
        self.assertFalse(self.applied)

    def test_assignment_refuses_broader_group_policy_or_missing_etag(self):
        self.balance["serviceBalances"] = []
        self.group_members.append({"@odata.type": "#microsoft.graph.user", "id": OTHER})
        with self.assertRaisesRegex(billing.BillingError, "only the selected"):
            self.assignment()
        self.group_members.pop()
        self.service_settings.append({"serviceId": "cowork", "state": "enabled"})
        with self.assertRaisesRegex(billing.BillingError, "Work IQ only"):
            self.assignment()
        self.service_settings.pop()
        self.assigned.append({"id": OTHER})
        with self.assertRaisesRegex(billing.BillingError, "different audience"):
            self.assignment()
        self.assigned.clear()
        with self.assertRaisesRegex(billing.BillingError, "enabled selected-groups policy returned no audience"):
            self.assignment()
        self.policy["status"] = "disabled"
        self.etag = None
        with self.assertRaisesRegex(billing.BillingError, "ETag"):
            self.assignment()
        self.assertFalse(self.applied)

    def _configure_cli(self, values):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.env = Path(directory.name) / ".env"
        self.cache = str((Path(directory.name) / "admin-cli").resolve())
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        env_config.write_env_defaults({
            "IQ_M365_TENANT_ID": M365, "IQ_AZURE_TENANT_ID": AZURE, "IQ_WORKIQ_ACCOUNT": UPN,
            "IQ_M365_ADMIN_ACCOUNT": ADMIN, "IQ_WORKIQ_USER_OID": USER, "IQ_WORKIQ_AZURE_CONFIG_DIR": self.cache,
            **values,
        }, environ={})
        self.graph.scopes = frozenset((
            "User.Read", "Directory.Read.All", billing.POLICY_WRITE_SCOPE, billing.USER_READ_SCOPE, billing.ASSIGN_SCOPE,
        ))
        self.auth = stack.enter_context(patch.object(setup.wi, "_cached_admin_graph", return_value=self.graph))
        self.azure = stack.enter_context(patch.object(setup.auth, "cli_json", side_effect=[
            {"id": SUBSCRIPTION, "tenantId": M365, "state": "Enabled", "user": {"name": ADMIN}},
            {"id": f"/subscriptions/{SUBSCRIPTION}/resourceGroups/approved"},
        ]))

    def _saved(self):
        values = {}
        env_config.load_env(environ=values)
        return values

    def _cli(self, args=APPLY, **overrides):
        stdout = io.StringIO()
        with patch.dict(os.environ, overrides, clear=True), contextlib.redirect_stdout(stdout):
            code = setup.main(args)
        return code, json.loads(stdout.getvalue())

    def _creation_settings(self):
        return {setup.GROUP: GROUP, **dict(zip(setup.COORDINATES, (SUBSCRIPTION, "approved", "UnitedStates", "250")))}

    def test_create_saves_its_id_before_provisioning_and_resumes_with_the_same_policy(self):
        self._configure_cli(self._creation_settings())
        self.balance["serviceBalances"].clear()
        code, result = self._cli()
        self.assertEqual(code, 2)
        self.assertIn("provisioned", result["error"])
        self.assertEqual(result["policyId"], POLICY)
        self.assertEqual(self._saved()[setup.POLICY], POLICY)
        self.assertNotIn(setup.LINK_ID, self._saved())
        limit = {"@odata.type": "#microsoft.graph.limitedCostManagementQuantity", "unit": "copilotCredit", "value": 250}
        self.assertEqual(self.applied, [(billing.POLICIES, {
            "@odata.type": "#microsoft.graph.selectedGroupsSpendingPolicy", "displayName": DISPLAY_NAME,
            "periodLimit": limit, "perUserLimit": limit, "billingMethods": "payAsYouGo",
            "billingInstrument": {"billingSubscriptionId": SUBSCRIPTION, "billingResourceGroup": "approved",
                                  "billingRegion": "UnitedStates"},
            "serviceSettings": [{"serviceId": "workIQ", "state": "enabled"}],
        }, {"expected_status": 201})])
        self.assertEqual([seen.args for seen in self.azure.call_args_list], [
            ("account", "show", "--subscription", SUBSCRIPTION),
            ("group", "show", "--subscription", SUBSCRIPTION, "--name", "approved"),
        ])
        self.assertTrue(all(seen.kwargs["env"]["AZURE_CONFIG_DIR"] == self.cache for seen in self.azure.call_args_list))

        self.policy["billingInstrument"]["provisioningStatus"] = "inProgress"
        code, result = self._cli()
        self.assertEqual(code, 2)
        self.assertIn("still provisioning", result["error"])
        self.assertEqual(len(self.applied), 1)

        self.policy["billingInstrument"].update(
            provisioningStatus="succeeded",
            billingResourceId=f"/subscriptions/{SUBSCRIPTION}/resourceGroups/approved/providers/Microsoft.PowerPlatform/accounts/policy",
        )
        self.etag = 'W/"4"'
        code, result = self._cli()
        self.assertEqual((code, result["assignment"], result["effectiveBilling"]), (0, "linked", "verified"))
        self.assertEqual(self.applied[1], (
            ASSIGNED + "/$ref", {"@odata.id": f"{billing.GRAPH_BETA}/groups/{GROUP}"},
            {"headers": {"If-Match": 'W/"4"'}, "expected_status": 204},
        ))
        self.assertEqual(self._cli()[1]["assignment"], "verified")
        self.assertEqual(len(self.applied), 2)
        self.assertEqual(self.azure.call_count, 2)

    def test_missing_approval_settings_and_delegated_scopes_stop_before_writes(self):
        self._configure_cli({})
        code, result = self._cli()
        self.assertEqual(code, 2)
        self.assertEqual(result["missingApplySettings"], [setup.GROUP, *setup.COORDINATES])
        self.auth.assert_not_called()
        approved = self._creation_settings()
        self.graph.scopes -= {billing.POLICY_WRITE_SCOPE, billing.USER_READ_SCOPE, billing.ASSIGN_SCOPE}
        code, result = self._cli(**approved)
        self.assertEqual(code, 2)
        self.assertIn(billing.POLICY_WRITE_SCOPE, result["error"])
        self.assertIn(billing.USER_READ_SCOPE, result["error"])
        self.assertIn(billing.ASSIGN_SCOPE, result["error"])
        self.graph.request.assert_not_called()
        self.azure.assert_not_called()
        self.assertNotIn(setup.CREATE_ID, self._saved())

    def test_balance_access_denied_is_not_absence_and_never_prompts_or_writes(self):
        self._configure_cli(self._creation_settings())
        self.errors["GET", BALANCE] = setup.wi.ProvisionError("Graph GET returned HTTP 403")
        before = self.env.read_bytes()
        with patch.object(setup.wi, "_approved_admin_graph") as sign_in:
            for args in ([], APPLY, DISCOVER, NAMED):
                with self.subTest(args=args):
                    code, result = self._cli(args)
                    self.assertEqual(code, 2)
                    self.assertEqual(result["queryUser"], "verified")
                    self.assertEqual(result["effectiveBilling"], "unverified")
                    self.assertIn("HTTP 403", result["error"])
            sign_in.assert_not_called()
        self.azure.assert_not_called()
        self.assertFalse(self.applied)
        self.assertEqual(self.env.read_bytes(), before)

    def test_discovers_effective_policy_and_group_and_persists_ids_for_apply(self):
        self._configure_cli({setup.GROUP: "", setup.POLICY: ""})
        self.assigned = [{"id": GROUP}]
        code, result = self._cli(DISCOVER)
        self.assertEqual((code, result["mode"], result["effectiveBilling"]), (0, "discover-ids", "verified"))
        self.assertEqual(result["savedIds"], {setup.GROUP: GROUP, setup.POLICY: POLICY})
        self.assertEqual(result["missingApplySettings"], [])
        self.assertEqual({key: self._saved()[key] for key in result["savedIds"]}, result["savedIds"])
        self.auth.assert_called_once_with(M365, ADMIN, self.cache, read_only=True)
        self.assertEqual(self._cli()[1]["assignment"], "verified")
        self.assertFalse(self.applied)
        self.azure.assert_not_called()

    def test_discovers_reviewed_names_even_before_a_policy_is_assigned(self):
        self._configure_cli({})
        self.balance["serviceBalances"].clear()
        self.policy["status"] = "disabled"
        self.collision = [{"id": POLICY, "displayName": DISPLAY_NAME}]
        code, result = self._cli(NAMED)
        self.assertEqual((code, result["effectiveBilling"]), (0, "unverified"))
        self.assertEqual(result["savedIds"], {setup.GROUP: GROUP, setup.POLICY: POLICY})
        self.assertEqual(self._saved()[setup.GROUP], GROUP)
        self.assertEqual(self._saved()[setup.POLICY], POLICY)
        self.assertFalse(self.applied)

    def test_group_only_saves_the_approved_group_without_querying_cost_management(self):
        self._configure_cli({})
        self.group["isAssignableToRole"] = None
        self.errors["GET", BALANCE] = AssertionError("Group-only discovery must not read billing")
        code, result = self._cli(GROUP_ONLY)
        self.assertEqual((code, result["effectiveBilling"]), (0, "not-checked"))
        self.assertEqual(result["savedIds"], {setup.GROUP: GROUP})
        self.assertEqual(self._saved()[setup.GROUP], GROUP)
        self.assertNotIn(setup.POLICY, self._saved())
        self.assertFalse(self.applied)

    def test_discovery_does_not_save_unrelated_or_ambiguous_policies_and_groups(self):
        self._configure_cli({})
        before = self.env.read_bytes()
        self.collision = [{"id": POLICY, "displayName": DISPLAY_NAME}, {"id": OTHER, "displayName": DISPLAY_NAME}]
        self.assertIn("one exact match", self._cli(NAMED)[1]["error"])
        self.groups_by_name.append({"id": OTHER, "displayName": GROUP_NAME})
        self.assertIn("one exact match", self._cli(GROUP_ONLY)[1]["error"])
        self.groups_by_name.pop()
        self.group["displayName"] = "Renamed during discovery"
        self.assertIn("live group name differs", self._cli(GROUP_ONLY)[1]["error"])
        self.group.update(displayName=GROUP_NAME, visibility="Public")
        self.assertIn("private, static", self._cli(GROUP_ONLY)[1]["error"])
        self.group["visibility"] = "Private"
        self.assigned = [{"id": GROUP}, {"id": OTHER}]
        self.assertIn("non-exclusive group audience", self._cli(DISCOVER)[1]["error"])
        self.assigned.pop()
        self.group_members.append({"@odata.type": "#microsoft.graph.group", "id": OTHER})
        self.assertIn("only the selected", self._cli(DISCOVER)[1]["error"])
        self.assertEqual(self.env.read_bytes(), before)
        self.assertFalse(self.applied)

    def test_discovery_preserves_conflicting_saved_pins_and_unreconciled_writes(self):
        self._configure_cli({setup.GROUP: OTHER})
        self.assigned = [{"id": GROUP}]
        before = self.env.read_bytes()
        self.assertIn("different or non-exclusive", self._cli(DISCOVER)[1]["error"])
        self.assertEqual(self.env.read_bytes(), before)
        env_config.write_env_defaults({setup.CREATE_ID: OTHER}, environ={})
        before = self.env.read_bytes()
        self.assertIn("previous policy write", self._cli(DISCOVER)[1]["error"])
        self.assertEqual(self.env.read_bytes(), before)

    def test_read_only_rejects_an_effective_policy_other_than_the_pin(self):
        self._configure_cli({setup.POLICY: OTHER})
        code, result = self._cli([])
        self.assertEqual(code, 2)
        self.assertIn("differs from the approved demo policy", result["error"])
        self.auth.assert_called_once_with(M365, ADMIN, self.cache, read_only=True)
        self.assertFalse(self.applied)

    def test_refuses_a_mismatched_target_another_policy_or_a_name_collision(self):
        self._configure_cli(self._creation_settings())
        self.assertIn("different effective", self._cli()[1]["error"])
        self.balance["serviceBalances"].clear()
        self.assertIn("differs from the approved pay-as-you-go", self._cli(**{setup.POLICY: POLICY})[1]["error"])
        self.group_members.append({"@odata.type": "#microsoft.graph.user", "id": OTHER})
        self.assertIn("only the selected", self._cli()[1]["error"])
        self.azure.assert_not_called()
        self.group_members.pop()
        self.collision.append({"id": OTHER, "displayName": DISPLAY_NAME})
        self.assertIn("already exists", self._cli()[1]["error"])
        self.assertNotIn(setup.CREATE_ID, self._saved())
        self.assertFalse(self.applied)

    def test_refuses_an_azure_target_from_the_other_tenant_without_falling_back(self):
        self._configure_cli(self._creation_settings())
        self.balance["serviceBalances"].clear()
        self.azure.side_effect = [{"id": SUBSCRIPTION, "tenantId": AZURE, "state": "Enabled", "user": {"name": ADMIN}}]
        code, result = self._cli()
        self.assertEqual(code, 2)
        self.assertIn("could not verify", result["error"])
        self.assertEqual(self.azure.call_count, 1)
        self.assertNotIn(setup.CREATE_ID, self._saved())
        self.assertFalse(self.applied)

    def test_ambiguous_policy_create_reserves_before_post_and_does_not_repeat(self):
        self._configure_cli(self._creation_settings())
        self.balance["serviceBalances"].clear()
        self.errors["POST", billing.POLICIES] = setup.wi.ProvisionError("Graph request failed")
        self.assertIn("Graph request failed", self._cli()[1]["error"])
        self.assertTrue(self._saved()[setup.CREATE_ID])
        self.assertNotIn(setup.POLICY, self._saved())
        self.assertIn("previous policy write", self._cli()[1]["error"])
        self.assertEqual(sum(seen.args[:2] == ("POST", billing.POLICIES)
                             for seen in self.graph.request.call_args_list), 1)

    def test_ambiguous_group_link_is_only_reconciled_by_readback(self):
        self._configure_cli({setup.GROUP: GROUP, setup.POLICY: POLICY})
        self.balance["serviceBalances"].clear()
        self.policy["status"] = "disabled"
        self.errors["POST", ASSIGNED + "/$ref"] = setup.wi.ProvisionError("Graph request failed")
        self.assertIn("Graph request failed", self._cli()[1]["error"])
        self.assertTrue(self._saved()[setup.LINK_ID])
        self.assertIn("group link is unconfirmed", self._cli()[1]["error"])
        self.assigned.append({"id": GROUP})
        self.assertIn("propagation", self._cli()[1]["error"])
        self.policy["status"] = "enabled"
        self.balance["serviceBalances"].append(dict(DECISION))
        self.assertEqual(self._cli()[1]["assignment"], "verified")
        self.assertEqual(sum(seen.args[:2] == ("POST", ASSIGNED + "/$ref")
                             for seen in self.graph.request.call_args_list), 1)
        self.azure.assert_not_called()
