"""Authenticated remote MCP adapter. No CLI caches or user secrets are hosted."""

import asyncio
import json
import logging
import os
import time
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import jwt
import msal
from azure.core.exceptions import AzureError
from azure.identity import ManagedIdentityCredential
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from requests.exceptions import RequestException
from starlette.requests import Request
from starlette.responses import JSONResponse

from tools import azure_demo_auth as auth, foundry_agent, foundry_knowledge, foundry_workiq, live_demo, webiq

LOG = logging.getLogger(__name__)
ASSERTION = ContextVar("track4_user_assertion", default=None)


@dataclass(frozen=True)
class ServerSettings:
    tenant: str
    app_id: str
    oauth_client: str
    managed_client: str
    user_oid: str
    user_account: str
    origin: str

    @classmethod
    def from_environment(cls):
        keys = (
            "IQ_M365_TENANT_ID", "IQ_TRACK4_MCP_APP_ID", "IQ_TRACK4_OAUTH_CLIENT_ID",
            "IQ_TRACK4_MANAGED_IDENTITY_CLIENT_ID", "IQ_WORKIQ_USER_OID",
        )
        try:
            ids = [str(UUID(os.environ.get(key, ""))) for key in keys]
        except ValueError as error:
            raise ValueError("Set the verified Track 4 tenant, app, managed identity and query-user UUIDs.") from error
        endpoint = urlsplit(os.environ.get("FOUNDRY_MCP_ENDPOINT", ""))
        if (
            endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password
            or endpoint.port or endpoint.query or endpoint.fragment or endpoint.path != "/mcp"
            or not endpoint.hostname.endswith(".azurewebsites.net")
        ):
            raise ValueError("Set the verified HTTPS App Service /mcp endpoint.")
        account = os.environ.get("IQ_WORKIQ_ACCOUNT", "").strip()
        if "@" not in account:
            raise ValueError("Set the pinned Work IQ query account.")
        return cls(*ids, account, f"https://{endpoint.hostname}")

    @property
    def issuer(self):
        return f"https://login.microsoftonline.com/{self.tenant}/v2.0"


class Adapter:
    def __init__(self, settings, target):
        self.settings = settings
        if target.workiq.tenant != settings.tenant or target.workiq.user_oid != settings.user_oid:
            raise ValueError("Server and KB must pin the same delegated query tenant and user.")
        self.target = replace(target, workiq=replace(target.workiq, client_id=settings.app_id))
        self.keys = jwt.PyJWKClient(
            f"https://login.microsoftonline.com/{settings.tenant}/discovery/v2.0/keys", timeout=8,
        )
        self.identity = ManagedIdentityCredential(client_id=settings.managed_client)
        self.obo = msal.ConfidentialClientApplication(
            settings.app_id, authority=f"https://login.microsoftonline.com/{settings.tenant}",
            client_credential={"client_assertion": self._client_assertion}, timeout=8,
        )

    def _client_assertion(self):
        return self.identity.get_token("api://AzureADTokenExchange/.default").token

    def validate(self, token):
        key = self.keys.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], audience=self.settings.app_id,
            issuer=self.settings.issuer,
            options={"require": ["exp", "nbf", "iat", "tid", "oid", "azp", "scp", "ver"]},
        )
        if (
            claims["tid"] != self.settings.tenant or claims["oid"] != self.settings.user_oid
            or claims["azp"] != self.settings.oauth_client or claims["ver"] != "2.0"
            or not isinstance(claims["scp"], str) or "access_as_user" not in claims["scp"].split()
            or claims["exp"] <= time.time() + 150
        ):
            raise jwt.InvalidTokenError("Wrong user, delegated client, scope or insufficient token lifetime.")

    def _delegated(self, assertion, scope):
        result = self.obo.acquire_token_on_behalf_of(assertion, scopes=[scope])
        if not isinstance(result, dict) or not isinstance(result.get("access_token"), str):
            # OAuth error descriptions can contain assertions. Never return or log them.
            raise live_demo.LiveServiceError("Server delegated token exchange failed; review OBO consent and federation.")
        return result["access_token"]

    def retrieve(self, scenario, assertion):
        request_id = str(uuid4())
        stage = "delegated-authentication"
        started = time.monotonic()
        try:
            query_token = self._delegated(assertion, "https://search.azure.com/.default")
            work_token = self._delegated(assertion, f"api://{self.target.workiq.app_id}/access_as_user")
            foundry_workiq._validate_assertion(work_token, self.target.workiq)
            operation_token = self.identity.get_token("https://search.azure.com/.default").token
            now = datetime.now(timezone.utc)
            spec = webiq.load_specs("demo", now, 7)[scenario]
            stage = "five-source-kb-retrieve"
            response, status, headers = live_demo._json_request(
                self.target.ontology.url("knowledgebases", self.target.ontology.knowledge_base, "/retrieve"),
                method="POST", token=operation_token, no_redirect=True, expected_status=200,
                timeout=100, with_metadata=True,
                extra_headers={
                    "x-ms-query-source-authorization": query_token,
                    "x-ms-query-work-iq-source-authorization": work_token,
                },
                body=foundry_knowledge.retrieval_request(self.target, scenario, spec, max_runtime=75),
            )
            stage = "source-evidence-validation"
            query_identity = auth.AzureDemoIdentity(self.settings.tenant, self.settings.user_account)
            data = foundry_knowledge.parse_response(response, self.target, scenario, spec, query_identity)
            evidence = foundry_agent.scenario_evidence(scenario, data)
            execution = {
                "requestId": request_id, "transport": "remote-mcp", "knowledgeBase": self.target.ontology.knowledge_base,
                "httpStatus": status, "elapsedSeconds": round(time.monotonic() - started, 3),
                "sourceActivity": "returned-in-source-evidence", "queryProvenance": "data-agent-template-not-execution-trace",
            }
            service_id = headers.get("x-ms-request-id")
            if isinstance(service_id, str) and len(service_id) <= 200 and all(c.isalnum() or c in "-_" for c in service_id):
                execution["serviceRequestId"] = service_id
            LOG.info("Track4 MCP requestId=%s scenario=%s status=succeeded", request_id, scenario)
            return json.dumps({
                "schemaVersion": 1, "scenarioId": scenario, "evidence": data,
                "modelEvidence": foundry_agent.model_evidence(evidence), "execution": execution,
            }, ensure_ascii=False, default=live_demo._json_default)
        except (AzureError, RequestException, live_demo.LiveServiceError, ValueError, OSError) as error:
            LOG.error("Track4 MCP requestId=%s scenario=%s stage=%s errorType=%s",
                      request_id, scenario, stage, type(error).__name__)
            raise ToolError(f"Track4 MCP failed at {stage}; requestId={request_id}; errorType={type(error).__name__}.") from None


class AuthenticatedMCP:
    def __init__(self, app, adapter):
        self.app, self.adapter = app, adapter

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        if request.url.path == "/health":
            return await JSONResponse({"status": "ready", "service": "track4-mcp"})(scope, receive, send)
        origin = request.headers.get("origin")
        if origin and origin != self.adapter.settings.origin:
            return await JSONResponse({"error": "origin_not_allowed"}, status_code=403)(scope, receive, send)
        authorization = request.headers.get("authorization", "")
        if not authorization.startswith("Bearer ") or len(authorization) > 16384:
            return await JSONResponse(
                {"error": "delegated_authentication_required"}, status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
        token = authorization[7:]
        try:
            await asyncio.to_thread(self.adapter.validate, token)
        except jwt.InvalidTokenError:
            return await JSONResponse({"error": "invalid_delegated_token"}, status_code=401)(scope, receive, send)
        except jwt.PyJWKClientError:
            LOG.error("Track4 MCP signing-key retrieval failed.")
            return await JSONResponse({"error": "authentication_key_service_unavailable"}, status_code=503)(scope, receive, send)
        context = ASSERTION.set(token)
        try:
            return await self.app(scope, receive, send)
        finally:
            ASSERTION.reset(context)


def create_app(adapter=None):
    if adapter is None:
        settings = ServerSettings.from_environment()
        adapter = Adapter(settings, foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True))
    host = urlsplit(adapter.settings.origin).hostname
    mcp = FastMCP(
        "Track 4 five-source KB", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[host, f"{host}:443"],
            allowed_origins=[adapter.settings.origin],
        ),
    )

    @mcp.tool(name=foundry_agent.TOOL_NAME, description="Retrieve current checked evidence from the five-source KB for the exact Q1-Q5 scenario.")
    async def knowledge_base_retrieve(scenarioId: Literal["Q1", "Q2", "Q3", "Q4", "Q5"]) -> str:
        assertion = ASSERTION.get()
        if not assertion:
            raise ToolError("A validated delegated user token is required.")
        return await asyncio.to_thread(adapter.retrieve, scenarioId, assertion)

    return AuthenticatedMCP(mcp.streamable_http_app(), adapter)
