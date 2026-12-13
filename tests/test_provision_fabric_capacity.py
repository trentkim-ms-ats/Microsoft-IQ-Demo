import contextlib
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import azure_demo_auth as auth, env_config, live_demo, provision_fabric_capacity as fabric

TENANT = "11111111-1111-4111-8111-111111111111"
SUB = "22222222-2222-4222-8222-222222222222"
CAPACITY = "33333333-3333-4333-8333-333333333333"
WORKSPACE = "44444444-4444-4444-8444-444444444444"
ADMIN = "admin@example.test"


class FabricCapacityTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.env = root / ".env"
        self.values = {
            "IQ_DEPLOYMENT_MODE": "single-tenant", "IQ_AZURE_TENANT_ID": TENANT,
            "IQ_M365_TENANT_ID": TENANT, "IQ_AZURE_ACCOUNT": ADMIN, "IQ_M365_ADMIN_ACCOUNT": ADMIN,
            "IQ_WORKIQ_ACCOUNT": "query@example.test", "AZURE_OPENAI_SUBSCRIPTION": SUB,
            "IQ_FABRIC_SUBSCRIPTION": SUB, "IQ_FABRIC_RESOURCE_GROUP": "rg-demo-fabric",
            "IQ_FABRIC_CAPACITY_NAME": "iqfabric123", "IQ_FABRIC_LOCATION": "eastus",
            "IQ_FABRIC_WORKSPACE_NAME": "IQ Demo F2", "AZURE_CONFIG_DIR": str(root / "cli"),
        }
        self.stack.enter_context(patch.dict(os.environ, self.values, clear=True))
        self.stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        env_config.write_env_defaults(self.values, environ={})
        self.target = fabric.Target.from_environment()
        self.identity = Mock(tenant=TENANT, account=ADMIN, config_dir=self.values["AZURE_CONFIG_DIR"])
        self.identity.token.return_value = "in-memory"
        self.identity.cli.return_value = "Registered"
        self.capacity = {
            "id": self.target.resource_id, "type": "Microsoft.Fabric/capacities", "location": "eastus",
            "sku": {"name": "F2", "tier": "Fabric"}, "tags": fabric.TAG,
            "properties": {"administration": {"members": [ADMIN]}, "provisioningState": "Succeeded", "state": "Active"},
        }
        self.workspace = {
            "id": WORKSPACE, "type": "Workspace", "displayName": self.target.workspace_name,
            "capacityId": CAPACITY, "description": self.target.description,
        }
        self.remote_capacity = copy.deepcopy(self.capacity)
        self.remote_workspace = copy.deepcopy(self.workspace)
        self.created_workspaces = []
        self.requests = []
        self.fail_post = False
        self.quota = {"name": {"value": "CapacityQuota"}, "unit": "CU", "currentValue": 0, "limit": 2}
        self.stack.enter_context(patch.object(fabric.live_demo, "_json_request", side_effect=self.request))
        self.stack.enter_context(patch.object(fabric.auth, "fabric_collection", side_effect=self.collection))
        self.stack.enter_context(patch.object(fabric.time, "sleep"))

    def request(self, url, *, method="GET", body=None, **options):
        self.requests.append((method, url, body))
        if "/Microsoft.Fabric/skus?" in url:
            return {"value": [{"name": "F2", "resourceType": "Capacities", "locations": ["East US"]}]}
        if "/Microsoft.Fabric/locations/" in url and "/usages?" in url:
            return {"value": [copy.deepcopy(self.quota)]}
        if self.target.resource_id in url:
            if method == "PUT":
                self.remote_capacity = self.capacity
            if self.remote_capacity is None:
                raise live_demo.LiveHttpError("not found", status=404, retry_after=None)
            return copy.deepcopy(self.remote_capacity)
        if "/workspaces/" in url:
            return copy.deepcopy(self.remote_workspace)
        if url.endswith("/workspaces") and method == "POST":
            self.assertTrue(os.environ.get(fabric.PENDING), "Reserve the request before the non-idempotent POST.")
            self.created_workspaces.append(body)
            if self.fail_post:
                raise live_demo.LiveServiceError("ambiguous request")
            self.remote_workspace = copy.deepcopy(self.workspace)
            return self.remote_workspace
        if "/resourceGroups/rg-demo-fabric?" in url:
            if method == "GET":
                raise live_demo.LiveHttpError("not found", status=404, retry_after=None)
            return {"id": self.target.group_id}
        raise AssertionError((method, url, body))

    def collection(self, name, token):
        if name == "capacities":
            return [{"id": CAPACITY, "displayName": self.target.name, "sku": "F2", "state": "Active", "region": "East US"}]
        if name == "workspaces":
            return [] if self.remote_workspace is None else [copy.deepcopy(self.remote_workspace)]
        raise AssertionError(name)

    def test_plan_is_offline_and_explicitly_f2_not_search_f2(self):
        result = self.target.plan()
        self.assertEqual(result["sku"], {"name": "F2", "tier": "Fabric"})
        self.assertFalse(result["cloudChanges"])
        self.assertFalse(self.requests)

    def test_existing_owned_f2_and_workspace_are_reused_without_cloud_writes(self):
        result = fabric.provision(self.target, self.identity, {})
        self.assertEqual(result["workspaceId"], WORKSPACE)
        self.assertEqual(result["capacityId"], CAPACITY)
        self.assertFalse(result["cloudChanges"])
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved["FABRIC_WORKSPACE_ID"], WORKSPACE)
        self.assertEqual(saved[fabric.PENDING], "")

    def test_create_reserves_workspace_before_post_and_uses_exact_f2_arm_body(self):
        self.remote_capacity = self.remote_workspace = None
        fabric.provision(self.target, self.identity, {})
        put = next(body for method, url, body in self.requests if method == "PUT" and self.target.resource_id in url)
        self.assertEqual(put["sku"], {"name": "F2", "tier": "Fabric"})
        self.assertEqual(put["properties"]["administration"]["members"], [ADMIN])
        self.assertEqual(self.created_workspaces, [{
            "displayName": self.target.workspace_name, "description": self.target.description, "capacityId": CAPACITY,
        }])
        writes = [(method, url) for method, url, _ in self.requests if method != "GET"]
        self.assertEqual(writes, [
            ("PUT", fabric._url(self.target.group_id, fabric.search.RESOURCE_GROUP_API)),
            ("PUT", fabric._url(self.target.resource_id)),
            ("POST", fabric.FABRIC_API + "/workspaces"),
        ])
        self.identity.token.assert_any_call(scope=f"{fabric.search.ARM}/.default", subscription=SUB)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)

    def test_nondefault_fabric_subscription_and_region_create_only_the_explicit_target(self):
        fabric._save({"IQ_FABRIC_SUBSCRIPTION": WORKSPACE, "IQ_FABRIC_LOCATION": "centralus"}, {})
        self.target = fabric.Target.from_environment()
        self.capacity.update(id=self.target.resource_id, location="Central US")
        self.workspace["description"] = self.target.description
        self.remote_capacity = self.remote_workspace = None
        collection = lambda name, token: [{
            "id": CAPACITY, "displayName": self.target.name, "sku": "F2", "state": "Active",
            "region": "Central US", "azureResourceId": self.target.resource_id,
        }] if name == "capacities" else []
        original_request = self.request

        def request(url, **options):
            if "/Microsoft.Fabric/skus?" in url:
                self.requests.append(("GET", url, None))
                return {"value": [{"name": "F2", "resourceType": "Capacities", "locations": ["Central US"]}]}
            return original_request(url, **options)

        with patch.object(fabric.auth, "fabric_collection", side_effect=collection), \
                patch.object(fabric.live_demo, "_json_request", side_effect=request):
            result = fabric.provision(self.target, self.identity, {})
        self.assertEqual(result["workspaceId"], WORKSPACE)
        self.identity.token.assert_any_call(scope=f"{fabric.search.ARM}/.default", subscription=WORKSPACE)
        for _, url, body in self.requests:
            if url.startswith(fabric.search.ARM):
                self.assertIn(f"/subscriptions/{WORKSPACE}/", url)
            if body and "location" in body:
                self.assertEqual(body["location"], "centralus")

    def test_fabric_capacity_mapping_rejects_another_azure_subscription_before_workspace_writes(self):
        with patch.object(fabric.auth, "fabric_collection", return_value=[{
            "id": CAPACITY, "displayName": self.target.name, "sku": "F2", "state": "Active",
            "region": "East US", "azureResourceId": self.target.resource_id.replace(SUB, WORKSPACE),
        }]), self.assertRaisesRegex(ValueError, "Azure resource"):
            fabric.provision(self.target, self.identity, {})
        self.assertFalse(self.created_workspaces)
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))

    def test_ambiguous_workspace_post_is_not_repeated_and_can_reconcile_visible_result(self):
        self.remote_workspace = None
        self.fail_post = True
        with self.assertRaisesRegex(live_demo.LiveServiceError, "ambiguous"):
            fabric.provision(self.target, self.identity, {})
        self.assertTrue(os.environ.get(fabric.PENDING))
        with self.assertRaisesRegex(ValueError, "no POST was retried"):
            fabric.provision(self.target, self.identity, {})
        self.assertEqual(len(self.created_workspaces), 1)
        self.remote_workspace = copy.deepcopy(self.workspace)
        result = fabric.provision(self.target, self.identity, {})
        self.assertEqual(result["workspaceId"], WORKSPACE)
        self.assertEqual(len(self.created_workspaces), 1)

    def test_existing_foreign_sku_tags_admin_or_paused_capacity_is_never_modified(self):
        for change in (
            {"sku": {"name": "F64", "tier": "Fabric"}}, {"tags": {}},
            {"properties": self.capacity["properties"] | {"administration": {"members": ["other@example.test"]}}},
            {"properties": self.capacity["properties"] | {"state": "Paused"}},
        ):
            self.remote_capacity = self.capacity | change
            self.requests.clear()
            with self.subTest(change=change), self.assertRaises(ValueError):
                fabric.provision(self.target, self.identity, {})
            self.assertTrue(all(method == "GET" for method, _, _ in self.requests))

    def test_wrong_workspace_capacity_or_saved_capacity_id_stops_without_reassignment(self):
        self.remote_workspace["capacityId"] = SUB
        with self.assertRaisesRegex(ValueError, "no reassignment"):
            fabric.provision(self.target, self.identity, {})
        self.assertFalse(self.created_workspaces)
        self.remote_workspace = copy.deepcopy(self.workspace)
        fabric._save({"IQ_FABRIC_CAPACITY_ID": SUB}, {})
        with self.assertRaisesRegex(ValueError, "saved ID"):
            fabric.provision(self.target, self.identity, {})

    def test_read_only_preflight_checks_availability_without_creating_capacity_or_local_bindings(self):
        self.remote_capacity = None
        before = self.env.read_bytes()
        result = fabric.provision(self.target, self.identity, {}, check_only=True)
        self.assertEqual(result["status"], "not-provisioned")
        self.assertTrue(result["f2Offered"])
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
        self.assertEqual(self.env.read_bytes(), before)

    def test_insufficient_regional_cu_quota_blocks_before_group_capacity_or_workspace_writes(self):
        self.remote_capacity = None
        for limit, usage in ((0, 0), (7, 6)):
            with self.subTest(limit=limit, usage=usage):
                self.quota.update(limit=limit, currentValue=usage)
                before = self.env.read_bytes()
                self.requests.clear()
                with self.assertRaisesRegex(ValueError, f"quota {limit}, usage {usage}"):
                    fabric.provision(self.target, self.identity, {})
                self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
                self.assertEqual(self.env.read_bytes(), before)
                self.assertFalse(self.created_workspaces)

    def test_exactly_two_available_cu_pass_preflight_and_existing_capacity_needs_no_extra_quota(self):
        self.remote_capacity = None
        self.quota.update(limit=8, currentValue=6)
        result = fabric.provision(self.target, self.identity, {}, check_only=True)
        self.assertEqual(result["quota"]["available"], 2)
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
        self.quota.update(limit=0, currentValue=0)
        self.remote_capacity = copy.deepcopy(self.capacity)
        result = fabric.provision(self.target, self.identity, {}, check_only=True)
        self.assertEqual(result["status"], "ready")

    def test_missing_duplicate_or_malformed_cu_quota_is_never_treated_as_unlimited(self):
        self.remote_capacity = None
        for data in ({"value": []}, {"value": [self.quota, self.quota]},
                     {"value": [self.quota | {"limit": None}]},
                     {"value": [self.quota | {"currentValue": True}]},
                     {"value": [self.quota | {"unit": "CUhrs"}]}):
            with self.subTest(data=data):
                original = self.request

                def request(url, **options):
                    if "/usages?" in url:
                        return copy.deepcopy(data)
                    return original(url, **options)

                self.requests.clear()
                with patch.object(fabric.live_demo, "_json_request", side_effect=request), \
                        self.assertRaises(ValueError):
                    fabric.provision(self.target, self.identity, {})
                self.assertTrue(all(method == "GET" for method, _, _ in self.requests))
                self.assertFalse(self.created_workspaces)

    def test_missing_provider_or_sku_and_untrusted_pagination_block_before_any_write(self):
        self.identity.cli.return_value = "NotRegistered"
        with self.assertRaisesRegex(ValueError, "Register Microsoft.Fabric"):
            fabric.provision(self.target, self.identity, {})
        self.assertFalse(self.requests)
        self.identity.cli.return_value = "Registered"
        for page, message in (
            ({"value": []}, "not offered"),
            ({"value": [], "nextLink": "https://untrusted.example/skus"}, "pagination"),
        ):
            with patch.object(fabric.live_demo, "_json_request", return_value=page) as request, \
                    self.assertRaisesRegex(ValueError, message):
                fabric.provision(self.target, self.identity, {})
            self.assertEqual(request.call_count, 1)

    def test_new_capacity_never_replaces_a_missing_saved_resource(self):
        self.remote_capacity = None
        fabric._save({"IQ_FABRIC_CAPACITY_ID": CAPACITY}, {})
        with self.assertRaisesRegex(ValueError, "replacement"):
            fabric.provision(self.target, self.identity, {})
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))

    def test_denied_capacity_reads_are_not_treated_as_missing_or_retried_as_creates(self):
        with patch.object(fabric.search, "_optional", side_effect=live_demo.LiveHttpError(
            "denied", status=403, retry_after=None,
        )), self.assertRaises(live_demo.LiveHttpError):
            fabric.provision(self.target, self.identity, {})
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))

    def test_malformed_capacity_objects_stop_explicitly_without_writes(self):
        for key in ("sku", "properties", "tags"):
            self.remote_capacity = self.capacity | {key: ["invalid"]}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid F2"):
                fabric.provision(self.target, self.identity, {})
        self.assertTrue(all(method == "GET" for method, _, _ in self.requests))

    def test_parallel_stage_or_changed_local_target_blocks_before_cloud_requests(self):
        with fabric.configuration_lock(), self.assertRaisesRegex(ValueError, "already running"):
            fabric.provision(self.target, self.identity, {})
        env_config.write_env_defaults(
            {"IQ_FABRIC_CAPACITY_NAME": "different"}, environ={},
            replace_existing={"IQ_FABRIC_CAPACITY_NAME": self.target.name},
        )
        with self.assertRaisesRegex(ValueError, "changed"):
            fabric.provision(self.target, self.identity, {})
        self.assertFalse(self.requests)
