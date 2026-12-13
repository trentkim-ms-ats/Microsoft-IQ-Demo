import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from tests.test_foundry_agent import RESOURCE
from tools import env_config, live_demo, provision_track4_remote as remote


class RemotePreparationTests(unittest.TestCase):
    def test_default_plan_requires_no_auth_and_keeps_the_existing_answer_account(self):
        values = {
            "AZURE_OPENAI_SUBSCRIPTION": RESOURCE.split("/")[2], "AZURE_RESOURCE_GROUP": "answer",
            "AZURE_AI_ACCOUNT_NAME": "answer-test",
        }
        with patch.dict(os.environ, values, clear=True), patch.object(remote, "administrator_graph") as graph, patch.object(
            live_demo, "_json_request"
        ) as request:
            plan = remote.plan()
        self.assertIn("/accounts/answer-test/projects/iq-track4", plan["values"]["FOUNDRY_PROJECT_RESOURCE_ID"])
        self.assertEqual(plan["hosting"]["sku"], "B1")
        self.assertNotIn("clientSecret", str(plan))
        graph.assert_not_called()
        request.assert_not_called()

    def test_conflicting_resource_is_not_redeployed(self):
        with patch.object(remote.search, "_optional", return_value={"properties": {"reserved": False}}), patch.object(
            live_demo, "_json_request"
        ) as request, self.assertRaisesRegex(ValueError, "conflicts"):
            remote._resource("resource", "token", body={"properties": {"reserved": True}})
        request.assert_not_called()

    def test_pending_creation_is_read_back_without_repeating_put(self):
        resource = "/resource/id"
        with patch.object(remote.search, "_optional", return_value=None), patch.object(live_demo, "_json_request", side_effect=[
            (None, 202, {}), {"id": resource, "properties": {"provisioningState": "Creating"}},
            {"id": resource, "properties": {"provisioningState": "Succeeded"}},
        ]) as request, patch.object(remote.time, "sleep"):
            remote._resource(resource, "token", body={"location": "eastus"})
        self.assertEqual(sum(call.kwargs.get("method") == "PUT" for call in request.call_args_list), 1)

    def test_authentication_blocker_occurs_before_paid_resource_creation(self):
        with patch.object(remote, "plan", return_value={"values": {}}), patch.object(
            remote, "administrator_graph", side_effect=ValueError("Consent required")
        ), patch.object(remote, "_resource") as create, self.assertRaisesRegex(ValueError, "Consent required"):
            remote.prepare(Mock(), {})
        create.assert_not_called()

    def test_pending_provider_registration_stops_before_any_resource_creation(self):
        graph, identity = Mock(), Mock()
        graph.request.return_value = {"userPrincipalName": "query@example.test", "accountEnabled": True}
        identity.cli.return_value = {"registrationState": "Registering"}
        with patch.dict(os.environ, {
            "IQ_WORKIQ_USER_OID": "00000000-0000-0000-0000-000000000002",
            "IQ_WORKIQ_ACCOUNT": "query@example.test",
        }), patch.object(remote, "plan", return_value={"subscription": "subscription"}), patch.object(
            remote, "administrator_graph", return_value=graph
        ), patch.object(remote, "_resource") as create, self.assertRaisesRegex(ValueError, "registration is pending"):
            remote.prepare(identity, {})
        create.assert_not_called()

    def test_missing_runtime_settings_stop_before_paid_hosting_creation(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            remote, "_resource"
        ) as create, self.assertRaisesRegex(ValueError, "Missing verified adapter settings"):
            remote.ensure_hosting({"target": {}, "token": "unused"})
        create.assert_not_called()

    def test_package_contains_runtime_contracts_but_not_secrets_caches_or_local_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            path = remote.package(Path(directory) / "adapter.zip")
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                self.assertIn("requirements.txt", names)
                self.assertIn("tools/track4_mcp_server.py", names)
                self.assertIn("track4/scenarios.json", names)
                self.assertIn("track1/queries.sql", names)
                self.assertTrue(any(name.startswith("track1/data/") for name in names))
                self.assertFalse(any(
                    name.endswith(".env") or ".local." in name or name.startswith(("outputs/", "tests/", ".azure/"))
                    for name in names
                ))
                root = Path(directory) / "extracted"
                archive.extractall(root)
            subprocess.run(
                [sys.executable, "-c", "from tools import fabric_graph, foundry_data_agent, metric_contract; assert len(metric_contract.expected_metrics()) == 5"],
                cwd=root, check=True, capture_output=True,
            )
            with self.assertRaises(FileExistsError):
                remote.package(path)
