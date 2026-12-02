import os
import unittest
from unittest.mock import Mock, patch

from tools import live_demo, provision_foundry_iq as provision

SUB = "00000000-0000-0000-0000-000000000001"
TENANT = "00000000-0000-0000-0000-000000000002"
M365 = "00000000-0000-0000-0000-000000000003"
PRINCIPAL = "00000000-0000-0000-0000-000000000004"
ENV = {
    "AZURE_OPENAI_SUBSCRIPTION": SUB,
    "AZURE_RESOURCE_GROUP": "demo-rg",
    "AZURE_AI_ACCOUNT_NAME": "demo-model",
    "IQ_SEARCH_NAME": "demo-search",
    "IQ_KB_MODEL_DEPLOYMENT": "planning",
    "FABRIC_WORKSPACE_ID": SUB,
    "FABRIC_ONTOLOGY_ID": TENANT,
    "FOUNDRY_IQ_KNOWLEDGE_BASE": "ontology-kb",
    "FOUNDRY_IQ_ONTOLOGY_SOURCE": "ontology-source",
    "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": "workiq-kb",
    "FOUNDRY_IQ_WORKIQ_SOURCE": "workiq-source",
}


class ProvisionFoundryIQTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, ENV, clear=True):
            self.target = provision.Target.from_environment()
        self.identity = Mock(account="azure@example.com", tenant=TENANT)
        self.identity.token.return_value = "token"
        self.model = {
            "resourceUri": "https://demo-model.openai.azure.com",
            "deploymentId": "planning", "modelName": "gpt-5.6-sol",
        }
        self.service = {
            "id": self.target.search_id, "tags": {provision.TAG: provision.TAG_VALUE},
            "location": "eastus", "sku": {"name": "basic"},
            "properties": {"disableLocalAuth": True, "endpoint": self.target.endpoint,
                           "provisioningState": "Succeeded"},
            "identity": {"type": "SystemAssigned", "principalId": PRINCIPAL},
        }

    def test_target_rejects_bad_names_regions_and_shared_bases(self):
        for update in (
            {"IQ_SEARCH_NAME": "../bad"}, {"IQ_SEARCH_LOCATION": "unverified"},
            {"FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": "ontology-kb"},
            {"FABRIC_ONTOLOGY_ID": "not-a-uuid"},
        ):
            with self.subTest(update=update), patch.dict(os.environ, ENV | update, clear=True):
                with self.assertRaises(ValueError):
                    provision.Target.from_environment()

    def test_knowledge_bases_are_separate_and_use_managed_model(self):
        sources, bases = provision.knowledge_definitions(self.target, self.model, M365, SUB, PRINCIPAL)
        self.assertEqual([source["kind"] for source in sources], ["fabricOntology", "workIQ"])
        self.assertEqual(bases[0]["knowledgeSources"], [{"name": "ontology-source"}])
        self.assertEqual(bases[1]["knowledgeSources"], [{"name": "workiq-source"}])
        self.assertEqual(bases[0]["models"][0]["azureOpenAIParameters"], self.model)
        self.assertEqual(sources[1]["workIQParameters"]["entraAppAuthentication"]["tenantId"], M365)

    def test_approved_existing_service_is_reused_without_admin_writes(self):
        service = self.service | {"identity": self.service["identity"] | {"tenantId": TENANT}}
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(provision, "_validate_fabric"),
            patch.object(provision, "_model", return_value=self.model),
            patch.object(live_demo, "_json_request", return_value=service) as request,
            patch.object(provision, "_ensure_role") as roles,
        ):
            self.assertEqual(provision.verify_knowledge_service(self.target, self.identity), (PRINCIPAL, self.model))
        request.assert_called_once_with(provision._arm_url(self.target.search_id), token="token", no_redirect=True)
        roles.assert_not_called()

    def test_ontology_uses_only_its_own_source_when_workiq_is_unconfigured(self):
        with (
            patch.dict(os.environ, {k: v for k, v in ENV.items() if not k.startswith("FOUNDRY_IQ_WORKIQ")}, clear=True),
            patch.object(provision.foundry_ontology, "_token", return_value="token"),
            patch.object(provision, "_ensure_definition", side_effect=[True, False]) as ensure,
        ):
            target = provision.Target.from_environment(ontology_only=True)
            status = provision.ensure_ontology(target, self.identity, self.model)
        self.assertEqual(status, "applied")
        source, base = [call.args[2] for call in ensure.call_args_list]
        self.assertEqual(source["kind"], "fabricOntology")
        self.assertEqual(base["knowledgeSources"], [{"name": source["name"]}])

    def test_mismatched_definition_is_never_overwritten(self):
        body = {"name": "ontology-kb", "knowledgeSources": [{"name": "ontology-source"}]}
        other = {"name": "ontology-kb", "knowledgeSources": [{"name": "other"}]}
        with patch.object(provision, "_optional", return_value=other), \
             patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
                provision._ensure_definition(self.target.endpoint, "knowledgebases", body, "token")
            request.assert_not_called()

    def test_new_definition_uses_create_only_precondition_and_verifies(self):
        body = {"name": "ontology-source", "kind": "fabricOntology"}
        with patch.object(provision, "_optional", return_value=None), \
             patch.object(live_demo, "_json_request", side_effect=[body, body]) as request:
            provision._ensure_definition(self.target.endpoint, "knowledgesources", body, "token")
        self.assertEqual(request.call_args_list[0].kwargs["extra_headers"]["If-None-Match"], "*")
        self.assertEqual(request.call_args_list[1].kwargs["method"] if "method" in request.call_args_list[1].kwargs else "GET", "GET")

    def test_service_rejects_unmanaged_existing_resources(self):
        self.assertEqual(provision._verify_service(self.target, self.service), PRINCIPAL)
        for change in (
            {"tags": {}}, {"identity": {"type": "None"}}, {"sku": {"name": "free"}},
            {"location": "East US 2"},
            {"properties": {"disableLocalAuth": False, "endpoint": self.target.endpoint}},
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "refusing"):
                provision._verify_service(self.target, self.service | change)

    def test_workiq_ack_and_wrong_tenant_fail_before_network(self):
        with patch.dict(os.environ, {"IQ_M365_TENANT_ID": TENANT}, clear=True), \
             patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(ValueError, "governance"):
                provision.provision_knowledge(self.target, self.identity)
            os.environ["IQ_WORKIQ_PREVIEW_ACK"] = "acknowledged"
            with self.assertRaisesRegex(ValueError, "separately"):
                provision.provision_knowledge(self.target, self.identity)
            request.assert_not_called()

    def test_model_must_be_supported_and_ready(self):
        account = {"properties": {"customSubDomainName": "demo-model"}}
        deployment = {"properties": {"provisioningState": "Succeeded",
                                      "model": {"format": "OpenAI", "name": "gpt-5.6-sol"}}}
        with patch.object(live_demo, "_json_request", side_effect=[account, deployment]):
            self.assertEqual(provision._model(self.identity, self.target, "token"), self.model)
        deployment["properties"]["model"]["name"] = "gpt-6.2-sol"
        with patch.object(live_demo, "_json_request", side_effect=[account, deployment]):
            with self.assertRaisesRegex(ValueError, "supported"):
                provision._model(self.identity, self.target, "token")

    def test_role_existing_or_create_at_exact_scope(self):
        existing = {"scope": self.target.search_id, "principalId": PRINCIPAL,
                    "roleDefinitionName": "Search Service Contributor"}
        with patch.object(provision.auth, "cli_json", return_value=[existing]) as cli:
            provision._ensure_role(self.target, self.target.search_id, PRINCIPAL, "Search Service Contributor", "User")
            self.assertEqual(cli.call_count, 1)
        created = existing | {"roleDefinitionName": None}
        with patch.object(provision.auth, "cli_json", side_effect=[[], created, [existing]]) as cli:
            provision._ensure_role(self.target, self.target.search_id, PRINCIPAL, "Search Service Contributor", "User")
            self.assertEqual([call.args[2] for call in cli.call_args_list], ["list", "create", "list"])
        inherited = existing | {"scope": self.target.group_id}
        with patch.object(provision.auth, "cli_json", side_effect=[[], created, [inherited]]):
            with self.assertRaisesRegex(ValueError, "did not confirm"):
                provision._ensure_role(self.target, self.target.search_id, PRINCIPAL, "Search Service Contributor", "User")

    def test_create_and_reuse_search_without_overwriting_existing_service(self):
        service = self.service | {"location": "East US"}
        for existing in (None, service):
            responses = [service] if existing else [{}, service]
            with self.subTest(existing=bool(existing)), \
                 patch.object(provision.auth, "token_claims", return_value={"oid": SUB}), \
                 patch.object(provision, "_validate_fabric"), \
                 patch.object(provision, "_model", return_value=self.model), \
                 patch.object(provision, "_optional", return_value=existing), \
                 patch.object(provision, "_ensure_role") as roles, \
                 patch.object(live_demo, "_json_request", side_effect=[{}, *responses]) as request:
                result = provision.provision_search(self.target, self.identity)
            self.assertEqual(result["principalId"], PRINCIPAL)
            writes = [call for call in request.call_args_list if call.kwargs.get("method") == "PUT"]
            self.assertEqual(len(writes), 0 if existing else 1)
            if writes:
                self.assertEqual(writes[0].kwargs["extra_headers"]["If-None-Match"], "*")
            self.assertEqual(roles.call_count, 3)

    def test_creates_only_the_explicit_separate_search_group_without_retargeting_the_model(self):
        with patch.dict(os.environ, ENV | {"IQ_SEARCH_RESOURCE_GROUP": "search-rg"}, clear=True):
            target = provision.Target.from_environment()
            service = self.service | {"id": target.search_id}
            with patch.object(provision.auth, "token_claims", return_value={"oid": SUB}), \
                 patch.object(provision, "_validate_fabric"), \
                 patch.object(provision, "_model", return_value=self.model), \
                 patch.object(provision, "_optional", side_effect=[None, service]), \
                 patch.object(provision, "_ensure_role"), \
                 patch.object(live_demo, "_json_request", side_effect=[{}, service]) as request:
                provision.provision_search(target, self.identity)
        self.assertEqual(target.account_id, self.target.account_id)
        writes = [call for call in request.call_args_list if call.kwargs.get("method") == "PUT"]
        self.assertEqual(len(writes), 1)
        self.assertTrue(writes[0].args[0].endswith("/resourceGroups/search-rg?api-version=2021-04-01"))
        self.assertEqual(writes[0].kwargs["extra_headers"], {"If-None-Match": "*"})
        self.assertEqual(writes[0].kwargs["expected_status"], 201)

    def test_unavailable_model_blocks_creation(self):
        with patch.object(provision.auth, "token_claims", return_value={"oid": SUB}), \
             patch.object(provision, "_validate_fabric"), \
             patch.object(provision, "_model", side_effect=ValueError("unsupported model")), \
             patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(ValueError, "unsupported model"):
                provision.provision_search(self.target, self.identity)
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
