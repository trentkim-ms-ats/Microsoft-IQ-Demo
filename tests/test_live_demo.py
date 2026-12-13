import base64
import io
import json
import os
import ssl
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from unittest.mock import MagicMock, patch

from tools import azure_demo_auth, demo_tls, live_demo


def graph_token(claims):
    payload = base64.urlsafe_b64encode(
        json.dumps(claims).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"header.{payload}.signature"


class LiveDemoTests(unittest.TestCase):
    def test_split_search_reuses_fabric_without_changing_the_answer_operator_or_subscription(self):
        azure = azure_demo_auth.AzureDemoIdentity("azure-tenant", "azure@example.test")
        fabric = azure_demo_auth.AzureDemoIdentity(
            "00000000-0000-0000-0000-000000000002", "fabric@example.test", "/private/fabric"
        )
        settings = {
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "AZURE_OPENAI_SUBSCRIPTION": "00000000-0000-0000-0000-000000000001",
            "IQ_FABRIC_TENANT_ID": fabric.tenant, "IQ_FABRIC_ACCOUNT": fabric.account,
            "IQ_FABRIC_AZURE_CONFIG_DIR": fabric.config_dir,
        }
        with patch.dict(os.environ, settings, clear=True), patch.object(
            azure_demo_auth, "require_fabric_identity", return_value=fabric
        ):
            self.assertEqual(azure_demo_auth.search_identity(azure), fabric)
            self.assertEqual(azure_demo_auth.ontology_identity(azure), fabric)
            with self.assertRaisesRegex(ValueError, "IQ_SEARCH_SUBSCRIPTION"):
                azure_demo_auth.search_subscription()
            os.environ["IQ_SEARCH_SUBSCRIPTION"] = "00000000-0000-0000-0000-000000000002"
            self.assertEqual(azure_demo_auth.search_subscription(), os.environ["IQ_SEARCH_SUBSCRIPTION"])
            self.assertNotEqual(azure_demo_auth.search_subscription(), os.environ["AZURE_OPENAI_SUBSCRIPTION"])
            os.environ["IQ_FABRIC_ACCOUNT"] = ""
            with self.assertRaisesRegex(ValueError, "complete dedicated Fabric"):
                azure_demo_auth.search_identity(azure)
        with patch.dict(os.environ, {"IQ_SEARCH_USE_FABRIC_IDENTITY": "typo"}, clear=True):
            with self.assertRaisesRegex(ValueError, "true or false"):
                azure_demo_auth.search_identity(azure)

    def test_fabric_identity_uses_its_cache_for_profile_and_token_without_switching_azure(self):
        tenant = "00000000-0000-0000-0000-000000000001"
        with tempfile.TemporaryDirectory() as temporary:
            env = {
                "IQ_FABRIC_TENANT_ID": tenant, "IQ_FABRIC_ACCOUNT": "fabric@example.test",
                "IQ_FABRIC_AZURE_CONFIG_DIR": str(Path(temporary) / "fabric"),
                "AZURE_CONFIG_DIR": str(Path(temporary) / "azure"),
            }
            token = graph_token({"tid": tenant, "upn": "fabric@example.test"})
            profile = {"tenantId": tenant, "user": {"name": "fabric@example.test"}}
            with patch.dict(os.environ, env, clear=True), patch.object(
                azure_demo_auth, "cli_json", side_effect=[profile, token]
            ) as cli:
                identity = azure_demo_auth.fabric_identity()
                self.assertEqual(identity.token(resource="https://api.fabric.microsoft.com"), token)
                self.assertEqual(os.environ["AZURE_CONFIG_DIR"], env["AZURE_CONFIG_DIR"])
                self.assertTrue(all(call.kwargs["env"]["AZURE_CONFIG_DIR"] == str(Path(env["IQ_FABRIC_AZURE_CONFIG_DIR"]).resolve())
                                    for call in cli.call_args_list))
            for update in (
                {"IQ_FABRIC_TENANT_ID": ""},
                {"IQ_FABRIC_AZURE_CONFIG_DIR": env["AZURE_CONFIG_DIR"]},
                {"IQ_FABRIC_AZURE_CONFIG_DIR": env["AZURE_CONFIG_DIR"] + "/child"},
                {"IQ_FABRIC_AZURE_CONFIG_DIR": "relative-cache"},
                {"IQ_FABRIC_AZURE_CONFIG_DIR": str(Path.home() / ".azure-iq-m365-admin")},
                {"IQ_WORKIQ_ACCOUNT": "fabric@example.test"},
            ):
                with self.subTest(update=update), patch.dict(os.environ, env | update, clear=True):
                    with self.assertRaises(azure_demo_auth.AzureContextError):
                        azure_demo_auth.fabric_identity()
            with patch.dict(os.environ, env, clear=True), patch.object(
                azure_demo_auth, "cli_json", side_effect=[profile, graph_token({"tid": tenant, "upn": "wrong@example.test"})]
            ):
                with self.assertRaisesRegex(azure_demo_auth.AzureContextError, "configured Azure demo account"):
                    azure_demo_auth.fabric_identity().token(resource="https://api.fabric.microsoft.com")

    def test_outlook_search_preserves_message_web_link(self):
        with patch.object(live_demo, "_json_request", return_value={"value": [{"hitsContainers": [{
            "hits": [{"resource": {"id": "mail", "subject": "sample", "webLink": "https://outlook.office.com/mail/item"}}],
        }]}]}):
            self.assertEqual(live_demo._graph_search("message", "sample", "token")[0]["url"],
                             "https://outlook.office.com/mail/item")

    def test_legacy_cli_returns_failure_for_unsuccessful_sources(self):
        for track in ("fabric", "work", "web", "all"):
            target = {"fabric": "_fabric_query", "work": "_work_search", "web": "_web_search", "all": "run_live"}[track]
            with (
                self.subTest(track=track),
                patch("sys.argv", ["live_demo", "--track", track, "--scenario", "Q1"]),
                patch.object(live_demo.env_config, "load_env"),
                patch.object(live_demo, target, return_value={"status": "failed"}),
                patch("builtins.print"),
            ):
                self.assertEqual(live_demo.main(), 1)

    def test_https_context_adds_certifi_to_default_trust(self):
        context = MagicMock()
        certifi = SimpleNamespace(where=lambda: "/bundled/public-roots.pem")
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.dict(sys.modules, {"certifi": certifi}),
            patch.object(ssl, "create_default_context", return_value=context) as default_context,
        ):
            self.assertIs(demo_tls.create_https_context(), context)
        default_context.assert_called_once_with()
        context.load_verify_locations.assert_called_once_with(cafile=certifi.where())

    def test_explicit_ca_bundle_remains_authoritative(self):
        context = MagicMock()
        bundle = "/approved/roots.pem"
        with (
            patch.dict(os.environ, {"SSL_CERT_FILE": bundle}, clear=True),
            patch.object(ssl, "create_default_context", return_value=context) as default_context,
        ):
            self.assertIs(demo_tls.create_https_context(), context)
        default_context.assert_called_once_with(cafile=bundle, capath=None)
        context.load_verify_locations.assert_not_called()

    def test_json_request_uses_demo_trust_with_and_without_redirects(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.return_value = b'{"value": []}'
        opener = SimpleNamespace(open=MagicMock(return_value=response))
        url = "https://api.fabric.microsoft.com/v1/workspaces"
        with (
            patch.object(live_demo, "create_https_context", return_value=context),
            patch.object(live_demo.urllib.request, "HTTPSHandler", wraps=live_demo.urllib.request.HTTPSHandler) as handler,
            patch.object(live_demo.urllib.request, "build_opener", return_value=opener) as build,
            patch.object(live_demo.urllib.request, "urlopen", return_value=response) as urlopen,
        ):
            self.assertEqual(live_demo._json_request(url, no_redirect=True), {"value": []})
            handler.assert_called_once_with(context=context)
            self.assertTrue(any(isinstance(item, live_demo._NoRedirect) for item in build.call_args.args))
            urlopen.assert_not_called()

            self.assertEqual(live_demo._json_request(url), {"value": []})
            self.assertIs(urlopen.call_args.kwargs["context"], context)

    def test_json_request_reports_untrusted_certificates_without_retrying(self):
        failure = URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        with (
            patch.object(live_demo, "create_https_context"),
            patch.object(live_demo.urllib.request, "urlopen", side_effect=failure) as urlopen,
            self.assertRaisesRegex(live_demo.LiveServiceError, r"api\.fabric\.microsoft\.com.*SSL_CERT_FILE"),
        ):
            live_demo._json_request("https://api.fabric.microsoft.com/v1/workspaces")
        urlopen.assert_called_once()

    def test_explicit_mcp_event_stream_selects_one_matching_response(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.headers = {"Content-Type": "text/event-stream; charset=utf-8"}
        response.read.return_value = (b'data: {"jsonrpc":"2.0","method":"notifications/progress"}\n\n'
                                      b'data: {"jsonrpc":"2.0","id":3,"result":{}}\n\n')
        with patch.object(live_demo, "create_https_context"), \
                patch.object(live_demo.urllib.request, "urlopen", return_value=response):
            self.assertEqual(live_demo._json_request("https://api.fabric.microsoft.com/mcp",
                             event_stream_response_id=3)["id"], 3)
            response.read.return_value += b'data: {"jsonrpc":"2.0","id":3,"result":{}}\n\n'
            with self.assertRaisesRegex(live_demo.LiveServiceError, "exactly one"):
                live_demo._json_request("https://api.fabric.microsoft.com/mcp", event_stream_response_id=3)

    def test_documented_empty_write_response_requires_explicit_opt_in_and_status_metadata(self):
        response = MagicMock(status=201)
        response.__enter__.return_value = response
        response.read.return_value = b""
        response.headers = {"ETag": "version"}
        with patch.object(live_demo, "create_https_context"), \
                patch.object(live_demo.urllib.request, "urlopen", return_value=response):
            result = live_demo._json_request(
                "https://api.fabric.microsoft.com/roles", method="POST",
                with_metadata=True, allow_empty=True,
            )
            self.assertEqual(result, (None, 201, {"ETag": "version"}))
            for arguments in ({}, {"with_metadata": True}, {"allow_empty": True}):
                with self.subTest(arguments=arguments), self.assertRaises(live_demo.LiveServiceError):
                    live_demo._json_request("https://api.fabric.microsoft.com/roles", **arguments)

    def test_json_request_keeps_native_source_error_codes_and_request_id_without_secrets(self):
        request_id = "47928229-0ce0-40ec-940a-edbef225b3c5"
        body = {"error": {
            "code": "", "message": "All retrieval tasks failed; private prompt and bearer-token",
            "activity": [
                {"type": "modelQueryPlanning"},
                {"type": "workIQ", "knowledgeSourceName": "demo-workiq",
                 "error": {"message": "Failed to acquire token. AADSTS700236; private-token"}},
            ],
        }}
        failure = HTTPError(
            "https://demo.search.windows.net/retrieve", 502, "Bad Gateway",
            {"request-id": request_id}, io.BytesIO(json.dumps(body).encode()),
        )
        opener = SimpleNamespace(open=MagicMock(side_effect=failure))
        with (
            patch.object(live_demo, "create_https_context"),
            patch.object(live_demo.urllib.request, "build_opener", return_value=opener),
            self.assertRaises(live_demo.LiveHttpError) as caught,
        ):
            live_demo._json_request(failure.url, no_redirect=True)
        message = str(caught.exception)
        self.assertIn("demo-workiq: AADSTS700236", message)
        self.assertIn(request_id, message)
        self.assertEqual(caught.exception.status, 502)
        for secret in ("private prompt", "bearer-token", "private-token"):
            self.assertNotIn(secret, message)
        opener.open.assert_called_once()

    def test_json_request_preserves_permission_retry_contract_and_rejects_unsafe_diagnostics(self):
        for body, headers, expected in (
            (b'{"error":{"code":"PermissionDenied","message":"secret"}}',
             {"Retry-After": "30"}, "PermissionDenied"),
            (b'{"error":{"code":"unsafe secret","activity":[{"knowledgeSourceName":"secret value",'
             b'"error":{"code":"unsafe secret","message":"secret AADSTS70021"}}]}}',
             {"request-id": "secret-header"}, "source: AADSTS70021"),
            (b"secret invalid JSON", {}, "See service access and diagnostics."),
            (b'{"error":null}', {}, "See service access and diagnostics."),
        ):
            with self.subTest(body=body):
                failure = HTTPError(
                    "https://demo.search.windows.net/retrieve", 403, "Forbidden", headers, io.BytesIO(body),
                )
                opener = SimpleNamespace(open=MagicMock(side_effect=failure))
                with (
                    patch.object(live_demo, "create_https_context"),
                    patch.object(live_demo.urllib.request, "build_opener", return_value=opener),
                    self.assertRaises(live_demo.LiveHttpError) as caught,
                ):
                    live_demo._json_request(failure.url, no_redirect=True)
                self.assertTrue(str(caught.exception).endswith(": " + expected))
                self.assertNotIn("secret", str(caught.exception))
                self.assertEqual(caught.exception.retry_after, headers.get("Retry-After"))

    def test_parameter_errors_keep_only_known_api_fields_not_echoed_prompt_or_private_keys(self):
        for fields, expected in (
            ({"code": "unknown_parameter", "param": "agent_reference", "message": "private prompt"},
             "unknown_parameter; parameter=agent_reference"),
            ({"code": "unknown_parameter", "param": None, "message": "Unknown parameter: 'agent_reference'."},
             "unknown_parameter; parameter=agent_reference"),
            ({"code": "unsupported_parameter", "param": "reasoning.effort", "message": "private prompt"},
             "unsupported_parameter; parameter=reasoning.effort"),
            ({"code": "unknown_parameter", "param": "private_key", "message": "private prompt"},
             "unknown_parameter"),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(live_demo._safe_http_error_detail(json.dumps({"error": fields})), expected)

    def test_nested_http_error_signals_do_not_export_messages_or_credentials(self):
        body = {"error": {
            "code": "tool_user_error",
            "message": "private prompt Bearer private-token; HTTP 403: user token required; "
                       "x-ms-query-source-authorization; AADSTS70021",
            "innererror": {"code": "PermissionDenied", "statusCode": 403,
                           "message": "Fabric data agent unauthorized: client_secret=private-secret"},
        }}
        failure = HTTPError(
            "https://demo.services.ai.azure.com/responses", 400, "Bad Request", {},
            io.BytesIO(json.dumps(body).encode()),
        )
        opener = SimpleNamespace(open=MagicMock(side_effect=failure))
        with patch.object(live_demo, "create_https_context"), \
                patch.object(live_demo.urllib.request, "build_opener", return_value=opener), \
                self.assertRaises(live_demo.LiveHttpError) as caught:
            live_demo._json_request(failure.url, no_redirect=True)
        self.assertEqual(caught.exception.diagnostics, {
            "codes": ["AADSTS70021", "PermissionDenied", "tool_user_error"],
            "httpStatuses": [403],
            "messageIndicators": ["fabric-data-agent", "missing-token", "permission-denied",
                                  "source-authorization-header", "user-token"],
        })
        for secret in ("private prompt", "private-token", "private-secret"):
            self.assertNotIn(secret, json.dumps(caught.exception.diagnostics))

    def test_nested_tool_client_status_is_preserved_without_echoing_arguments(self):
        result = live_demo._http_error_diagnostics(json.dumps({"error": {
            "code": "tool_user_error",
            "message": "Error invoking tool: MCP error: 400 Bad Request; "
                       "invalid arguments; private prompt Bearer private-token",
        }}))
        self.assertEqual(result["httpStatuses"], [400])
        self.assertEqual(result["messageIndicators"], [
            "bad-request", "invalid-tool-arguments", "mcp-error", "tool-invocation-error",
        ])
        self.assertNotIn("private", json.dumps(result))

    def test_onelake_xml_and_flat_fabric_error_keep_only_safe_codes_and_signals(self):
        for payload, code in (
            ('<Error><Code>InvalidHeaderValue</Code><Message>private-token; invalid arguments</Message></Error>',
             "InvalidHeaderValue"),
            (json.dumps({"errorCode": "InsufficientPrivileges", "message": "private-user forbidden"}),
             "InsufficientPrivileges"),
        ):
            with self.subTest(payload=payload):
                result = live_demo._http_error_diagnostics(payload)
                self.assertEqual(result["codes"], [code])
                self.assertNotIn("private", json.dumps(result))
        self.assertEqual(live_demo._http_error_diagnostics("<Error>invalid"), {})
        self.assertEqual(live_demo._http_error_diagnostics("<Other><Code>NotAnError</Code></Other>"), {})

    def test_arm_error_explains_failed_resource_request_without_logging_credentials(self):
        body = {"error": {"code": "BadRequest", "message": (
            "If-None-Match is not supported for this resource. "
            "Bearer bearer-secret; access_token='access-secret'; clientSecret=\"client-secret\"; "
            "api-key=key-secret; password=password-secret; admin@demo.example; "
            "eyJheader.payload.signature"
        )}}
        for host in ("management.azure.com", "demo.search.windows.net"):
            with self.subTest(host=host):
                failure = HTTPError(
                    f"https://{host}/resource", 400, "Bad Request", {},
                    io.BytesIO(json.dumps(body).encode()),
                )
                opener = SimpleNamespace(open=MagicMock(side_effect=failure))
                with patch.object(live_demo, "create_https_context"), \
                        patch.object(live_demo.urllib.request, "build_opener", return_value=opener), \
                        self.assertRaises(live_demo.LiveHttpError) as caught:
                    live_demo._json_request(
                        failure.url, token="access-secret", api_key="key-secret", no_redirect=True,
                    )
                message = str(caught.exception)
                self.assertIn("BadRequest", message)
                self.assertEqual("If-None-Match is not supported" in message, host == "management.azure.com")
                for secret in ("bearer-secret", "access-secret", "client-secret", "key-secret",
                               "password-secret", "admin@demo.example", "eyJheader.payload.signature"):
                    self.assertNotIn(secret, message)

    def test_all_live_scenarios_match_track3_queries(self):
        scenarios = live_demo._read_json("track4/scenarios.json")
        queries = live_demo._read_json("track3/data/queries.json")
        self.assertEqual(set(scenarios), {f"Q{i}" for i in range(1, 6)})
        self.assertEqual(set(queries) - {"executionMode"}, set(scenarios))
        self.assertEqual(queries["executionMode"], "live")
        for scenario_id in scenarios:
            self.assertIn("workSearchTerms", scenarios[scenario_id])
            self.assertIn("limitations", scenarios[scenario_id])
            self.assertNotIn("publicSearchQuery", scenarios[scenario_id])

    def test_graph_token_rejects_non_graph_audience(self):
        token = graph_token({"aud": "https://example.invalid", "scp": "Mail.Read"})
        with self.assertRaisesRegex(live_demo.LiveServiceError, "not issued for Microsoft Graph"):
            live_demo._graph_token_claims(token)

    def test_graph_search_scopes_fail_per_source_not_as_a_global_gate(self):
        token = graph_token({
            "aud": "https://graph.microsoft.com/",
            "preferred_username": "demo@example.com",
            "scp": "Sites.Read.All Mail.Read",
        })
        env = {
            "TRACK2_SHAREPOINT_SCOPE": 'path:"/sites/demo"',
            "TRACK2_ONEDRIVE_SCOPE": 'path:"/users/demo"',
            "TRACK2_OUTLOOK_SCOPE": 'subject:demo',
            "TRACK2_TEAMS_SCOPE": 'channel:demo',
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            live_demo, "_graph_search", return_value=[]
        ) as search:
            result = live_demo._work_search(
                live_demo._scenario("Q1"), token=token
            )
        self.assertEqual(result["identity"], "demo@example.com")
        self.assertEqual(result["sources"]["SharePoint"]["status"], "no-evidence")
        self.assertEqual(result["sources"]["Outlook"]["status"], "no-evidence")
        self.assertEqual(result["sources"]["OneDrive"]["status"], "failed")
        self.assertEqual(result["sources"]["Teams"]["status"], "failed")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(search.call_count, 2)

    def test_teams_index_requires_channel_and_chat_scopes(self):
        for scopes, expected in (
            ("ChannelMessage.Read.All", False),
            ("Chat.Read", False),
            ("ChannelMessage.Read.All Chat.Read", True),
            ("ChannelMessage.Read.All Chat.ReadWrite", True),
        ):
            with self.subTest(scopes=scopes), patch.dict(
                os.environ, {"TRACK2_TEAMS_SCOPE": "channel:demo"}, clear=True
            ), patch.object(live_demo, "_graph_search", return_value=[]) as search:
                token = graph_token({"aud": "https://graph.microsoft.com", "scp": scopes})
                result = live_demo._work_search(live_demo._scenario("Q1"), token=token)
                self.assertEqual(search.called, expected)
                self.assertEqual(result["sources"]["Teams"]["status"], "no-evidence" if expected else "failed")

    def test_integrated_run_blocks_when_both_internal_sources_are_unavailable(self):
        with (
            patch.object(live_demo, "_fabric_query", side_effect=live_demo.LiveServiceError("offline")),
            patch.object(live_demo, "_work_search", side_effect=live_demo.LiveServiceError("offline")),
            patch.object(live_demo, "_web_search", return_value={
                "status": "succeeded", "citations": [{"url": "https://example.com"}]
            }),
            patch.object(live_demo, "_foundry_responses") as synthesis,
        ):
            result = live_demo.run_live("Q1")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["executionMode"], "live")
        self.assertFalse(synthesis.called)

    def test_identity_mismatch_discards_work_results(self):
        with (
            patch.object(live_demo, "_fabric_query", return_value={
                "identity": "fabric@example.com",
                "status": "succeeded",
                "rows": [{"order_count": 1}],
            }),
            patch.object(live_demo, "_work_search", return_value={
                "status": "succeeded",
                "identity": "other@example.com",
                "sources": {"SharePoint": {"items": [{"id": "secret"}]}}
            }),
            patch.object(live_demo, "_web_search", return_value={
                "status": "succeeded", "citations": [{"url": "https://example.com"}]
            }),
        ):
            _, _, work_result, _ = live_demo._scenario_evidence("Q1")
        self.assertEqual(work_result["status"], "failed")
        self.assertNotIn("data", work_result)
        self.assertIn("same user", work_result["error"])

    def test_separate_azure_run_does_not_read_or_synthesize_track2_evidence(self):
        azure = azure_demo_auth.AzureDemoIdentity("azure-tenant", "azure@example.com")
        with (
            patch.object(live_demo, "separate_identity", return_value=azure),
            patch.object(live_demo, "_fabric_query", return_value={
                "identity": "azure@example.com", "status": "succeeded", "rows": [{"orders": 1}],
            }),
            patch.object(live_demo, "_work_search") as work,
            patch.object(live_demo, "_web_search", return_value={"status": "succeeded", "citations": []}),
            patch.object(live_demo, "_foundry_config", return_value=("endpoint", "model", None, None)),
            patch.object(live_demo, "_foundry_responses") as foundry,
            patch.object(live_demo, "_response_text", return_value="result"),
        ):
            result = live_demo.run_live("Q1")
            sent = json.loads(foundry.call_args.args[0]["input"])
        work.assert_not_called()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(sent["sources"]["work"]["status"], "skipped")
        self.assertNotIn("work", sent)

    def test_pinned_profile_accepts_single_tenant_and_shared_operator_without_access(self):
        tenant = "00000000-0000-0000-0000-000000000001"
        with (
            patch.dict(os.environ, {
                "AZURE_CONFIG_DIR": "/tmp/iq-separate-cache",
                "IQ_AZURE_TENANT_ID": tenant, "IQ_M365_TENANT_ID": tenant,
                "IQ_AZURE_ACCOUNT": "operator@example.com", "IQ_M365_ACCOUNT": "operator@example.com",
            }, clear=True),
            patch.object(azure_demo_auth, "TRACK2_CONFIG") as config,
            patch.object(azure_demo_auth, "cli_json") as az,
        ):
            config.is_file.return_value = False
            self.assertEqual(
                azure_demo_auth.separate_identity(),
                azure_demo_auth.AzureDemoIdentity(tenant, "operator@example.com"),
            )
            with patch.dict(os.environ, {"IQ_M365_TENANT_ID": "invalid"}):
                with self.assertRaisesRegex(azure_demo_auth.AzureContextError, "UUID"):
                    azure_demo_auth.separate_identity()
            az.assert_not_called()

    def test_separate_profile_checks_cli_and_token_identity(self):
        azure = azure_demo_auth.AzureDemoIdentity("azure-tenant", "dev@example.com")
        account = {"tenantId": "azure-tenant", "user": {"name": "Dev@example.com"}, "state": "Enabled"}
        good = graph_token({"tid": "azure-tenant", "upn": "dev@example.com"})
        wrong = graph_token({"tid": "azure-tenant", "upn": "other@example.com"})
        with patch.object(azure_demo_auth, "cli_json", side_effect=[account, good, account, wrong]) as az:
            self.assertEqual(azure.get_token("https://database.windows.net/.default").token, good)
            self.assertIn("--tenant", az.call_args_list[1].args)
            with self.assertRaisesRegex(azure_demo_auth.AzureContextError, "does not belong"):
                azure.token(scope="https://ai.azure.com/.default", subscription="one")
            self.assertIn("--subscription", az.call_args.args)

    def test_separate_foundry_will_not_send_evidence_to_an_unverified_endpoint(self):
        azure = azure_demo_auth.AzureDemoIdentity("azure-tenant", "dev@example.com")
        with (
            patch.dict(os.environ, {
                "AZURE_OPENAI_ENDPOINT": "https://wrong.openai.azure.com",
                "AZURE_OPENAI_MODEL": "some-model",
                "AZURE_OPENAI_SUBSCRIPTION": "one",
                "AZURE_RESOURCE_GROUP": "rg",
                "AZURE_AI_ACCOUNT_NAME": "correct",
            }, clear=True),
            patch.object(live_demo, "separate_identity", return_value=azure),
            patch.object(azure_demo_auth, "cli_json", side_effect=[
                {"tenantId": "azure-tenant", "user": {"name": "dev@example.com"}, "state": "Enabled"},
                "correct",
            ]),
            patch.object(live_demo, "_json_request") as post,
        ):
            with self.assertRaisesRegex(azure_demo_auth.AzureContextError, "endpoint does not match"):
                live_demo._foundry_responses({"input": "private data"})
            post.assert_not_called()

    def test_fabric_identity_normalizes_sql_server_prefix(self):
        self.assertEqual(
            live_demo._normalize_identity(r"AzureAD\Demo@Example.com"),
            "demo@example.com",
        )

    def test_fabric_uses_driver_login_timeout_and_verified_token_provider(self):
        connect = MagicMock()
        connection = connect.return_value.__enter__.return_value
        identity_cursor, data_cursor = MagicMock(), MagicMock()
        connection.cursor.side_effect = [identity_cursor, data_cursor]
        identity_cursor.fetchone.return_value = ("demo@example.com",)
        data_cursor.description = [("orders",)]
        data_cursor.fetchall.return_value = [(1,)]
        azure = azure_demo_auth.AzureDemoIdentity("tenant", "demo@example.com")
        with patch.dict(sys.modules, {"mssql_python": SimpleNamespace(connect=connect)}):
            result = live_demo._fabric_query("Q1", azure=azure, target=("demo.example.com", "demo"))
        self.assertEqual(result["rows"], [{"orders": 1}])
        self.assertNotIn("Connection Timeout", connect.call_args.args[0])
        self.assertEqual(connect.call_args.kwargs, {"timeout": 30, "token_provider": azure})

    def test_sql_uses_the_fabric_override_instead_of_the_foundry_operator(self):
        connect = MagicMock()
        connection = connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value
        cursor.fetchone.return_value = ("fabric@example.test",)
        cursor.description = [("orders",)]
        cursor.fetchall.return_value = [(1,)]
        fabric = azure_demo_auth.AzureDemoIdentity("fabric-tenant", "fabric@example.test", "/private/fabric")
        azure = azure_demo_auth.AzureDemoIdentity("azure-tenant", "azure@example.test")
        with (
            patch.dict(sys.modules, {"mssql_python": SimpleNamespace(connect=connect)}),
            patch.object(live_demo, "fabric_identity", return_value=fabric) as select,
        ):
            result = live_demo._fabric_query("Q1", azure=azure, target=("demo.example.com", "demo"))
        select.assert_called_once_with(azure)
        self.assertEqual(connect.call_args.kwargs["token_provider"], fabric)
        self.assertEqual(result["identity"], "fabric@example.test")

    def test_foundry_retries_only_bounded_transient_http_errors(self):
        for status, after, sleeps in ((429, "3", [3, 3]), (503, None, [1, 2]), (503, "31", []), (403, None, [])):
            with (
                self.subTest(status=status, retry_after=after),
                patch.object(live_demo, "_json_request", side_effect=live_demo.LiveHttpError("request failed", status, after)) as post,
                patch.object(live_demo.time, "sleep") as sleep,
            ):
                with self.assertRaises(live_demo.LiveHttpError):
                    live_demo._post_foundry_response("https://example.invalid", {})
                self.assertEqual(post.call_count, 1 + len(sleeps))
                self.assertEqual([call.args[0] for call in sleep.call_args_list], sleeps)

    def test_provisioned_briefing_can_wait_for_rate_limit_to_reset(self):
        for status, after, sleeps in ((429, "75", [75]), (429, "121", []), (429, None, [120]), (503, "75", [])):
            err = live_demo.LiveHttpError("request failed", status, after)
            with (
                self.subTest(status=status, after=after),
                patch.object(live_demo, "_json_request", side_effect=[err, {"status": "completed"}]),
                patch.object(live_demo.time, "sleep") as sleep,
            ):
                if sleeps:
                    result = live_demo._post_foundry_response("https://example.invalid", {}, rate_limit_wait=120)
                    self.assertEqual(result["status"], "completed")
                else:
                    with self.assertRaises(live_demo.LiveHttpError):
                        live_demo._post_foundry_response("https://example.invalid", {}, rate_limit_wait=120)
                self.assertEqual([call.args[0] for call in sleep.call_args_list], sleeps)


if __name__ == "__main__":
    unittest.main()
