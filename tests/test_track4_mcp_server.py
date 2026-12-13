import json
import logging
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    import jwt
    from starlette.testclient import TestClient
    from tools import track4_mcp_server as server
except ImportError:
    server = None


@unittest.skipIf(server is None, "Install track4/mcp/requirements.txt to run the adapter transport/auth tests.")
class RemoteMCPServerTests(unittest.TestCase):
    def settings(self):
        return server.ServerSettings("tenant", "api", "oauth", "managed", "user", "query@example.test",
                                     "https://iq-track4-test.azurewebsites.net")

    def test_transport_requires_auth_and_origin_and_exposes_only_q1_q5_tool(self):
        adapter = Mock(settings=self.settings())
        adapter.retrieve.return_value = '{"schemaVersion":1,"scenarioId":"Q1"}'
        with TestClient(server.create_app(adapter), base_url=adapter.settings.origin) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/mcp").status_code, 401)
            self.assertEqual(client.post("/mcp", headers={"origin": "https://evil.test"}).status_code, 403)
            headers = {"Authorization": "Bearer delegated", "Accept": "application/json, text/event-stream"}
            init = client.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
            })
            self.assertEqual(init.status_code, 200, init.text)
            tools = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).json()["result"]["tools"]
            self.assertEqual([tool["name"] for tool in tools], ["knowledge_base_retrieve"])
            schema = tools[0]["inputSchema"]
            self.assertEqual(schema["properties"]["scenarioId"]["enum"], ["Q1", "Q2", "Q3", "Q4", "Q5"])
            good = client.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "knowledge_base_retrieve", "arguments": {"scenarioId": "Q1"}},
            })
            self.assertNotIn("isError\":true", good.text.replace(" ", ""))
            adapter.retrieve.assert_called_once_with("Q1", "delegated")
            bad = client.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "knowledge_base_retrieve", "arguments": {"scenarioId": "Q6"}},
            }).json()
            self.assertTrue(bad["result"]["isError"])
            self.assertEqual(adapter.retrieve.call_count, 1)
        self.assertIsNone(server.ASSERTION.get())

    def test_signed_token_checks_issuer_audience_user_client_scope_and_expiry(self):
        adapter = server.Adapter.__new__(server.Adapter)
        adapter.settings, adapter.keys = self.settings(), Mock()
        claims = {"tid": "tenant", "oid": "user", "azp": "oauth", "ver": "2.0", "scp": "access_as_user", "exp": time.time() + 300}
        with patch.object(jwt, "decode", return_value=claims) as decode:
            adapter.validate("token")
            self.assertEqual(decode.call_args.kwargs["audience"], "api")
            self.assertEqual(decode.call_args.kwargs["issuer"], adapter.settings.issuer)
            self.assertEqual(decode.call_args.kwargs["algorithms"], ["RS256"])
        for key, value in (("tid", "other"), ("oid", "other"), ("azp", "other"), ("scp", "wrong"), ("scp", 7), ("exp", time.time())):
            with self.subTest(key=key), patch.object(jwt, "decode", return_value=claims | {key: value}), self.assertRaises(jwt.InvalidTokenError):
                adapter.validate("token")

    def test_real_signature_and_wrong_audience_are_rejected(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        adapter = server.Adapter.__new__(server.Adapter)
        adapter.settings, adapter.keys = self.settings(), Mock()
        adapter.keys.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())
        now = int(time.time())
        claims = {
            "iss": adapter.settings.issuer, "aud": "api", "tid": "tenant", "oid": "user",
            "azp": "oauth", "ver": "2.0", "scp": "access_as_user",
            "iat": now, "nbf": now, "exp": now + 300,
        }
        adapter.validate(jwt.encode(claims, key, algorithm="RS256"))
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        for token in (
            jwt.encode(claims, other, algorithm="RS256"),
            jwt.encode(claims | {"aud": "another-api"}, key, algorithm="RS256"),
        ):
            with self.subTest(token=token[:12]), self.assertRaises(jwt.InvalidTokenError):
                adapter.validate(token)

    def test_retrieval_uses_one_kb_call_with_separate_source_and_operation_tokens(self):
        from tests.test_foundry_agent import evidence
        adapter = server.Adapter.__new__(server.Adapter)
        adapter.settings, adapter.target, adapter.identity = self.settings(), Mock(), Mock()
        adapter.target.workiq.app_id = "work-app"
        adapter.target.ontology.knowledge_base = "five-source-kb"
        adapter.identity.get_token.return_value = SimpleNamespace(token="operation-token")
        adapter._delegated = Mock(side_effect=["source-token", "work-token"])
        with patch.object(server.foundry_workiq, "_validate_assertion") as validate, patch.object(
            server.foundry_knowledge, "retrieval_request", return_value={"messages": ["scenario-bound-query"]}
        ), patch.object(server.foundry_knowledge, "parse_response", return_value=evidence("Q1")), patch.object(
            server.live_demo, "_json_request", return_value=({"actual": "result"}, 200, {})
        ) as request:
            result = json.loads(adapter.retrieve("Q1", "user-assertion"))
        request.assert_called_once()
        self.assertEqual(request.call_args.kwargs["token"], "operation-token")
        self.assertEqual(request.call_args.kwargs["extra_headers"], {
            "x-ms-query-source-authorization": "source-token",
            "x-ms-query-work-iq-source-authorization": "work-token",
        })
        validate.assert_called_once_with("work-token", adapter.target.workiq)
        self.assertEqual(result["execution"]["knowledgeBase"], "five-source-kb")
        self.assertFalse(any(token in json.dumps(result) for token in (
            "user-assertion", "operation-token", "source-token", "work-token",
        )))

    def test_obo_failures_never_return_or_log_assertions(self):
        adapter = server.Adapter.__new__(server.Adapter)
        adapter.settings, adapter.obo = self.settings(), Mock()
        adapter.obo.acquire_token_on_behalf_of.return_value = {"error_description": "secret-user-token"}
        with self.assertRaisesRegex(server.live_demo.LiveServiceError, "Server delegated token exchange failed") as failure:
            adapter._delegated("secret-user-token", "scope")
        self.assertNotIn("secret-user-token", str(failure.exception))
        adapter.target = Mock()
        with self.assertLogs(server.LOG, logging.ERROR) as logs, self.assertRaises(server.ToolError) as tool:
            adapter.retrieve("Q1", "secret-user-token")
        self.assertNotIn("secret-user-token", str(tool.exception) + "".join(logs.output))
        self.assertIn("delegated-authentication", str(tool.exception))

    def test_auth_errors_are_explicit_without_revealing_token(self):
        adapter = Mock(settings=self.settings())
        adapter.validate.side_effect = jwt.InvalidTokenError("secret-token")
        with TestClient(server.create_app(adapter), base_url=adapter.settings.origin) as client:
            response = client.post("/mcp", headers={"Authorization": "Bearer secret-token"})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("secret-token", response.text)
