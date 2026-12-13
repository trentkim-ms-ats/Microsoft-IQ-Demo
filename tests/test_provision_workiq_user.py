import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch
from zipfile import ZipFile

from tools import env_config, m365_content, provision_workiq_user as setup
from tools.provision_workiq_auth import ProvisionError

TENANT = "10000000-0000-0000-0000-000000000001"
AZURE = "10000000-0000-0000-0000-000000000002"
USER = "10000000-0000-0000-0000-000000000003"
ADMIN = "10000000-0000-0000-0000-000000000004"
SKU = "10000000-0000-0000-0000-000000000005"
SHAREPOINT = "10000000-0000-0000-0000-000000000006"
OTHER_PLAN = "10000000-0000-0000-0000-000000000007"
UPN = "demo@workshop.onmicrosoft.com"
ADMIN_UPN = "admin@workshop.onmicrosoft.com"


class DemoUserTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.env = self.root / ".env"
        self.env.write_text(
            f"IQ_M365_TENANT_ID={TENANT}\nIQ_AZURE_TENANT_ID={AZURE}\n"
            f"IQ_M365_ADMIN_ACCOUNT={ADMIN_UPN}\nIQ_WORKIQ_ACCOUNT=\nIQ_WORKIQ_USER_OID=\n"
        )
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        stack.enter_context(patch.object(Path, "home", return_value=self.root))
        self.graph = Mock(scopes={"User.ReadWrite.All"})
        stack.enter_context(patch.object(setup.workiq, "_cached_admin_graph", return_value=self.graph))
        self.user = {"id": USER, "userPrincipalName": UPN, "accountEnabled": True, "userType": "Member"}
        self.exists = False
        self.writes = []
        self.graph.request.side_effect = self.request
        self.graph.collection.side_effect = self.collection
        self.apply = ["--apply", "--confirm-tenant", TENANT, "--confirm-user", UPN]

    def request(self, method, path, body=None, **options):
        if method == "POST" and path == "/users":
            self.writes.append((path, body))
            self.exists = True
            return self.user
        if method == "GET" and path.startswith("/me?"):
            return {"id": ADMIN, "userPrincipalName": ADMIN_UPN}
        if method == "GET" and path.startswith("/users/") and self.exists:
            return self.user
        raise AssertionError((method, path))

    def collection(self, path):
        if path.startswith("/organization?"):
            return [{"id": TENANT, "verifiedDomains": [{"name": "workshop.onmicrosoft.com", "isInitial": True}]}]
        if path.startswith("/users?"):
            return [self.user] if self.exists else []
        if path.endswith("/transitiveMemberOf"):
            return []
        if path.startswith("/subscribedSkus?"):
            return [{
                "skuId": SKU, "skuPartNumber": "WORKSHOP", "capabilityStatus": "Enabled",
                "prepaidUnits": {"enabled": 1}, "consumedUnits": 1,
                "servicePlans": [{"servicePlanName": "SHAREPOINTSTANDARD", "provisioningStatus": "Success"}],
            }]
        raise AssertionError(path)

    def run_setup(self, args):
        # A new command loads .env without process values from the previous invocation.
        with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = setup.main(args)
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_create_once_with_private_handoff_and_reuse_verified_account(self):
        code, result, _ = self.run_setup(self.apply)
        self.assertEqual((code, result["account"]), (0, "created"))
        path, body = self.writes[0]
        self.assertEqual(path, "/users")
        self.assertTrue(body["passwordProfile"]["forceChangePasswordNextSignIn"])
        self.assertEqual(body["userPrincipalName"], UPN)
        handoff = Path(result["bootstrapFile"])
        self.assertEqual(handoff.stat().st_mode & 0o777, 0o600)
        self.assertEqual(handoff.parent.stat().st_mode & 0o777, 0o700)
        password = body["passwordProfile"]["password"]
        self.assertIn(password, handoff.read_text())
        self.assertNotIn(password, self.env.read_text() + json.dumps(result))
        self.assertIn(f"IQ_WORKIQ_USER_OID={USER}", self.env.read_text())
        code, result, _ = self.run_setup(self.apply)
        self.assertEqual((code, result["account"]), (0, "reused"))
        self.assertEqual(len(self.writes), 1)

    def test_single_tenant_user_creation_preserves_exact_confirmation_and_non_admin_checks(self):
        self.env.write_text(self.env.read_text().replace(f"IQ_AZURE_TENANT_ID={AZURE}", f"IQ_AZURE_TENANT_ID={TENANT}"))
        code, result, _ = self.run_setup(self.apply)
        self.assertEqual((code, result["account"]), (0, "created"))
        code, result, error = self.run_setup(["--apply", "--confirm-tenant", AZURE, "--confirm-user", UPN])
        self.assertEqual(code, 2)
        self.assertIn("exact UUID", error)
        self.assertEqual(len(self.writes), 1)

    def test_ambiguous_create_preserves_handoff_and_stops_before_replaying(self):
        def disconnected(method, path, body=None, **options):
            if method == "POST":
                raise ProvisionError("Unconfirmed request")
            return self.request(method, path, body, **options)

        self.graph.request.side_effect = disconnected
        code, result, _ = self.run_setup(self.apply)
        self.assertEqual(code, 2)
        self.assertTrue(Path(result["bootstrapFile"]).exists())
        self.graph.request.reset_mock()
        code, _, error = self.run_setup(self.apply)
        self.assertEqual(code, 2)
        self.assertIn("already exists", error)
        self.assertTrue(all(call.args[0] == "GET" for call in self.graph.request.call_args_list))

    def test_wrong_recipient_unpinned_collision_and_full_sku_never_write(self):
        code, _, error = self.run_setup([*self.apply[:-1], ADMIN_UPN])
        self.assertEqual(code, 2)
        self.assertIn("Confirm the exact query user UPN", error)
        self.exists = True
        code, _, error = self.run_setup(self.apply)
        self.assertEqual(code, 2)
        self.assertIn("not pinned", error)
        self.exists = False
        code, result, _ = self.run_setup([])
        self.assertEqual((code, result["sharePointSkus"][0]["unusedSeats"]), (0, 0))
        code, _, error = self.run_setup([*self.apply, "--license-sku", SKU, "--usage-location", "KR"])
        self.assertEqual(code, 2)
        self.assertIn("No unused seat", error)
        self.assertEqual(self.writes, [])
        self.assertFalse((self.root / ".iq-workshop-workiq").exists())

    def test_reuses_an_explicitly_pinned_existing_non_default_user(self):
        upn = "reader@workshop.onmicrosoft.com"
        self.user["userPrincipalName"] = upn
        self.exists = True
        pins = f"IQ_WORKIQ_ACCOUNT={upn}\nIQ_WORKIQ_USER_OID={USER}\n"
        self.env.write_text(self.env.read_text().replace("IQ_WORKIQ_ACCOUNT=\nIQ_WORKIQ_USER_OID=\n", pins))
        code, result, _ = self.run_setup([])
        self.assertEqual((code, result["queryUpn"], result["account"]), (0, upn, "verified"))
        code, result, _ = self.run_setup([*self.apply[:-1], upn])
        self.assertEqual((code, result["account"]), (0, "reused"))
        self.assertNotIn("bootstrapFile", result)
        self.assertEqual(self.writes, [])

    def test_non_default_user_is_not_created_or_adopted_without_a_matching_pin(self):
        upn = "reader@workshop.onmicrosoft.com"
        self.user["userPrincipalName"] = upn
        template = self.env.read_text().replace("IQ_WORKIQ_ACCOUNT=\n", f"IQ_WORKIQ_ACCOUNT={upn}\n")
        for saved_id, exists, expected in (
            ("", False, "Pin IQ_WORKIQ_USER_OID"),
            ("", True, "Pin IQ_WORKIQ_USER_OID"),
            (ADMIN, True, "not pinned"),
            (USER, False, "pinned query user is missing"),
        ):
            with self.subTest(saved_id=saved_id, exists=exists):
                self.exists = exists
                self.env.write_text(template.replace("IQ_WORKIQ_USER_OID=\n", f"IQ_WORKIQ_USER_OID={saved_id}\n"))
                code, _, error = self.run_setup([*self.apply[:-1], upn])
                self.assertEqual(code, 2)
                self.assertIn(expected, error)
        self.assertEqual(self.writes, [])
        self.assertFalse((self.root / ".iq-workshop-workiq").exists())

    def test_license_enables_only_sharepoint_without_removing_any_seat(self):
        graph = Mock(scopes={"User.ReadWrite.All"})
        graph.request.return_value = {"id": USER, "usageLocation": "KR"}
        active = {
            "skuId": SKU, "servicePlans": [{"servicePlanId": SHAREPOINT, "provisioningStatus": "Success"}],
        }
        graph.collection.side_effect = [[], [active], [active]]
        sku = {
            "prepaidUnits": {"enabled": 2}, "consumedUnits": 1,
            "servicePlans": [
                {"servicePlanName": "SHAREPOINTENTERPRISE", "servicePlanId": SHAREPOINT, "provisioningStatus": "Success"},
                {"servicePlanName": "EXCHANGE", "servicePlanId": OTHER_PLAN},
            ],
        }
        self.assertEqual(setup._assign_license(graph, USER, SKU, "KR", sku), "assigned")
        self.assertEqual(graph.request.call_args_list, [
            call("GET", f"/users/{USER}?$select=id,usageLocation"),
            call("POST", f"/users/{USER}/assignLicense", {
                "addLicenses": [{"skuId": SKU, "disabledPlans": [OTHER_PLAN]}], "removeLicenses": [],
            }, expected_status=200),
        ])
        graph.request.reset_mock()
        sku["consumedUnits"] = 2
        self.assertEqual(setup._assign_license(graph, USER, SKU, "KR", sku), "verified")
        graph.request.assert_called_once_with("GET", f"/users/{USER}?$select=id,usageLocation")


class DemoSharingTests(unittest.TestCase):
    def test_read_grant_is_scoped_to_the_pinned_object_and_verified(self):
        path = "/drives/workshop/items/sample"
        permission = {"id": "test-permission", "roles": ["read"], "grantedToV2": {"user": {"id": USER}}}
        graph = Mock()
        graph.collection.side_effect = [[], [permission], [permission]]
        graph.request.return_value = {"value": [permission]}
        result = {}
        setup._share_samples(graph, {"SP10": path}, USER, UPN, result)
        self.assertEqual(result, {"SP10": "granted"})
        graph.request.assert_called_once_with("POST", path + "/invite", {
            "recipients": [{"objectId": USER}], "roles": ["read"], "requireSignIn": True, "sendInvitation": False,
        }, expected_status=200)
        setup._share_samples(graph, {"SP10": path}, USER, UPN, result)
        self.assertEqual(result, {"SP10": "verified"})
        self.assertEqual(graph.request.call_count, 1)

    def test_conflicting_permission_stops_before_granting_any_sample(self):
        graph = Mock()
        graph.collection.side_effect = [[], [
            {"id": "p1", "roles": ["write"], "grantedToV2": {"user": {"id": USER}}},
        ]]
        with self.assertRaisesRegex(ProvisionError, "not the selected user's read-only"):
            setup._share_samples(graph, {"SP10": "/items/one", "SP06": "/items/two"}, USER, UPN, {})
        graph.request.assert_not_called()

    def test_sharepoint_membership_claim_verifies_existing_grant_without_oid_facet(self):
        graph = Mock()
        grant = {"id": "p1", "roles": ["read"], "grantedToV2": {
            "siteUser": {"id": "26", "loginName": f"i:0#.f|membership|{UPN}"},
        }}
        graph.collection.return_value = [grant]
        result = {}
        setup._share_samples(graph, {"SP10": "/items/one"}, USER, UPN, result)
        self.assertEqual(result, {"SP10": "verified"})
        graph.request.assert_not_called()
        grant["grantedToV2"]["user"] = {"id": ADMIN}
        with self.assertRaisesRegex(ProvisionError, "not the selected user's"):
            setup._read_share(graph, "/items/one", USER, UPN)

    def test_sharepoint_document_body_must_match_even_with_server_metadata(self):
        def doc(body, metadata="local metadata"):
            contents = io.BytesIO()
            with ZipFile(contents, "w") as archive:
                archive.writestr("word/document.xml", body)
                archive.writestr("docProps/custom.xml", metadata)
            return contents.getvalue()

        remote = {
            "webUrl": "https://workshop.sharepoint.com/sample.docx",
            "@microsoft.graph.downloadUrl": "https://workshop.sharepoint.com/download",
        }
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample.docx"
            original = doc(
                f'<w:document xmlns:w="{m365_content.W}"><w:body>'
                '<w:p><w:r><w:t>approved</w:t></w:r></w:p></w:body></w:document>'
            )
            path.write_bytes(original)
            with ZipFile(io.BytesIO(m365_content.Corrections().document(original))) as corrected:
                body = corrected.read("word/document.xml")
            fetch = Mock(return_value=io.BytesIO(doc(body, "server metadata")))
            self.assertTrue(setup._same_document_body(remote, path, fetch))
            fetch.return_value = io.BytesIO(doc(body.replace(b"approved", b"changed"), "server metadata"))
            self.assertFalse(setup._same_document_body(remote, path, fetch))
            fetch.return_value = io.BytesIO(original)
            self.assertFalse(setup._same_document_body(remote, path, fetch))

    def test_all_samples_accept_exact_publisher_output_without_changing_originals(self):
        catalog = {item["id"]: item for item in setup.publish_m365._catalog()}
        remote = {
            "id": "published-item", "webUrl": "https://workshop.sharepoint.com/sample.docx",
            "@microsoft.graph.downloadUrl": "https://workshop.sharepoint.com/download",
        }
        for sample in setup.SAMPLES.values():
            with self.subTest(sample=sample):
                item = catalog[sample]
                local = setup.publish_m365.DATA_ROOT / item["location"]
                original = local.read_bytes()
                with patch.object(setup.publish_m365, "_request", side_effect=[
                    {"uploadUrl": "https://upload.example.test/document"}, remote,
                ]) as request:
                    setup.publish_m365._upload_document(item, {
                        "sharepoint": {"driveId": "drive", "folders": {item["collection"]: "approved"}},
                    }, "in-memory-test-token")
                uploaded = request.call_args.kwargs["raw"]
                fetch = Mock(return_value=io.BytesIO(uploaded))
                self.assertTrue(setup._same_document_body(remote, local, fetch))
                fetch.return_value = io.BytesIO(original)
                self.assertFalse(setup._same_document_body(remote, local, fetch))
                self.assertEqual(local.read_bytes(), original)

    def test_sample_sharing_rejects_receipts_for_an_unknown_content_version(self):
        config = {"tenantId": TENANT, "publisherUpn": ADMIN_UPN, "sharepoint": {}, "onedrive": {}, "teams": {}}
        for version in (None, "original-archive"):
            with self.subTest(version=version):
                state = {
                    "items": {"SP10": {"completed": True}},
                    "context": setup.publish_m365._state_context(config),
                }
                if version is not None:
                    state["contentVersion"] = version
                graph = Mock()
                with patch.object(setup.publish_m365, "_catalog", return_value=[]), \
                        patch.object(setup.publish_m365, "_validate_config"), \
                        patch.object(setup.publish_m365, "_load_state", return_value=state), \
                        self.assertRaisesRegex(setup.LiveServiceError, "predate the corrected"):
                    setup._sample_items(graph, config)
                graph.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
