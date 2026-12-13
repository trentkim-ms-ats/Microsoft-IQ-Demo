"""Retrieve delegated Work IQ evidence from a dedicated Foundry IQ knowledge base."""

import json
import os
import re
import sys
import time
from dataclasses import dataclass
from uuid import UUID

from tools import auth_session, azure_demo_auth as auth, browser_auth, foundry_ontology, live_demo, webiq

QUESTIONS = {
    "Q1": (
        "Find and summarize existing workshop documents, emails, or Teams messages about "
        "campaign payment approvals, failed payments, and RetrySuccess. Cite the sources. "
        "Only retrieve information; do not create, send, or change anything."
    ),
    "Q2": (
        "Find and summarize existing workshop documents, emails, or Teams messages about "
        "delayed deliveries, returns, and customer complaints. Cite the sources. "
        "Only retrieve information; do not create, send, or change anything."
    ),
    "Q3": (
        "Find and summarize existing workshop documents, emails, or Teams messages about "
        "promotion types, campaign discounts, and repeat customers. Cite the sources. "
        "Only retrieve information; do not create, send, or change anything."
    ),
    "Q4": (
        "Find and summarize existing workshop documents, emails, or Teams messages about "
        "inventory availability, stockouts, cancellations, and customer inquiries. Cite the sources. "
        "Only retrieve information; do not create, send, or change anything."
    ),
    "Q5": (
        "Find and summarize existing workshop documents, emails, or Teams messages about "
        "returns, customer tiers, channels, and repeat purchases. Cite the sources. "
        "Only retrieve information; do not create, send, or change anything."
    ),
}


def _uuid(value, label):
    try:
        return str(UUID(value))
    except (AttributeError, ValueError, TypeError) as error:
        raise auth.AzureContextError(f"{label} must be a UUID.") from error


def _m365_context():
    tenant = os.environ.get("IQ_M365_TENANT_ID", "").strip()
    account = (
        os.environ.get("IQ_WORKIQ_ACCOUNT", "").strip()
        or os.environ.get("IQ_M365_ACCOUNT", "").strip()
    )
    if auth.TRACK2_CONFIG.is_file():
        try:
            config = json.loads(auth.TRACK2_CONFIG.read_text(encoding="utf-8"))
            local_tenant = _uuid(config["tenantId"], "Track 2 tenantId")
            publisher = config["publisherUpn"]
            if not isinstance(publisher, str) or not publisher.strip():
                raise ValueError("Invalid publisher")
        except (OSError, KeyError, TypeError, json.JSONDecodeError, ValueError) as error:
            raise auth.AzureContextError("Could not verify the Track 2 tenant and publisher.") from error
        if tenant and _uuid(tenant, "IQ_M365_TENANT_ID") != local_tenant:
            raise auth.AzureContextError("IQ_M365_TENANT_ID does not match the Track 2 tenant.")
        tenant = local_tenant
        account = account or publisher.strip()
    if not tenant or not account:
        raise auth.AzureContextError("Set IQ_M365_TENANT_ID and IQ_WORKIQ_ACCOUNT for the Work IQ user.")
    if "@" not in account:
        raise auth.AzureContextError("IQ_WORKIQ_ACCOUNT must be the Work IQ user's sign-in name.")
    return _uuid(tenant, "IQ_M365_TENANT_ID"), account.casefold()


@dataclass(frozen=True)
class WorkIQTarget:
    endpoint: str
    knowledge_base: str
    source: str
    tenant: str
    account: str
    user_oid: str
    app_id: str
    client_id: str

    @classmethod
    def from_environment(cls, ontology_target):
        unified = os.environ.get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", "").strip()
        base_key = "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE" if unified else "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE"
        names = (
            base_key, "FOUNDRY_IQ_WORKIQ_SOURCE",
            "IQ_WORKIQ_USER_OID", "IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID",
        )
        values = {name: os.environ.get(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise auth.AzureContextError("Set " + ", ".join(missing) + " for Work IQ retrieval.")
        if os.environ.get("IQ_WORKIQ_PREVIEW_ACK") != "acknowledged":
            raise auth.AzureContextError(
                "Review Work IQ Preview costs, data handling, and action capabilities, then set "
                "IQ_WORKIQ_PREVIEW_ACK=acknowledged."
            )
        for name in (base_key, "FOUNDRY_IQ_WORKIQ_SOURCE"):
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", values[name]):
                raise auth.AzureContextError(f"{name} must be a valid lowercase Search resource name.")
        if unified and unified != ontology_target.knowledge_base:
            raise auth.AzureContextError("Work IQ and Ontology must use the selected unified knowledge base.")
        if not unified and values[base_key] == ontology_target.knowledge_base:
            raise auth.AzureContextError("Work IQ requires a separate, dedicated knowledge base.")
        tenant, account = _m365_context()
        return cls(
            ontology_target.endpoint, values[base_key],
            values["FOUNDRY_IQ_WORKIQ_SOURCE"], tenant, account,
            _uuid(values["IQ_WORKIQ_USER_OID"], "IQ_WORKIQ_USER_OID"),
            _uuid(values["IQ_WORKIQ_APP_ID"], "IQ_WORKIQ_APP_ID"),
            _uuid(values["IQ_WORKIQ_CLIENT_ID"], "IQ_WORKIQ_CLIENT_ID"),
        )

    def url(self, collection, name, suffix=""):
        return (
            f"{self.endpoint}/{collection}('{name}'){suffix}"
            f"?api-version={foundry_ontology.API_VERSION}"
        )


def verify_target(identity, target, *, verify_base=True):
    """Verify the dedicated source and its pinned app/tenant configuration."""
    if target.account == identity.account:
        raise auth.AzureContextError("Work IQ must use a separate query user, not the Azure operator.")
    identity = auth.search_identity(identity)
    if target.account == identity.account:
        raise auth.AzureContextError("Work IQ must use a separate query user, not the Azure operator.")
    token = foundry_ontology._token(identity)
    kb = live_demo._json_request(
        target.url("knowledgebases", target.knowledge_base), token=token,
        no_redirect=True, expected_status=200,
    ) if verify_base else None
    source = live_demo._json_request(
        target.url("knowledgesources", target.source), token=token,
        no_redirect=True, expected_status=200,
    )
    if verify_base and (
        not isinstance(kb, dict) or kb.get("name") != target.knowledge_base
        or not isinstance(kb.get("knowledgeSources"), list)
        or len(kb["knowledgeSources"]) != 1
        or not isinstance(kb["knowledgeSources"][0], dict)
        or kb["knowledgeSources"][0].get("name") != target.source
    ):
        raise auth.AzureContextError("The Work IQ knowledge base must contain only the selected source.")
    params = source.get("workIQParameters") if isinstance(source, dict) else None
    app = params.get("entraAppAuthentication") if isinstance(params, dict) else None
    if (
        not isinstance(source, dict) or source.get("name") != target.source
        or source.get("kind") != "workIQ" or not isinstance(app, dict)
        or str(app.get("applicationId", "")).lower() != target.app_id
        or (
            str(app.get("tenantId", "")).lower() != target.tenant
            and not (app.get("tenantId") is None and target.tenant == identity.tenant)
        )
    ):
        raise auth.AzureContextError("The Work IQ source does not match the selected app and M365 tenant.")
    credential = _uuid(app.get("federatedCredentialId"), "Work IQ federatedCredentialId")
    expected = os.environ.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID", "").strip()
    if expected and credential != _uuid(expected, "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"):
        raise auth.AzureContextError("The Work IQ source does not match the selected federated credential.")
    return target


def _validate_assertion(token, target):
    claims = auth.token_claims(token)
    audience = claims.get("aud")
    scopes = claims.get("scp")
    client = claims.get("azp") or claims.get("appid")
    if (
        not isinstance(audience, str)
        or audience.casefold() not in {target.app_id, f"api://{target.app_id}"}
        or not isinstance(scopes, str) or "access_as_user" not in scopes.split()
        or str(claims.get("tid", "")).lower() != target.tenant
        or str(claims.get("oid", "")).lower() != target.user_oid
        or not isinstance(client, str) or client.lower() != target.client_id
        or not isinstance(claims.get("exp"), (int, float))
        or claims["exp"] <= time.time() + 150
    ):
        raise auth.AzureContextError(
            "Work IQ assertion does not match the configured user, tenant, app, client, scope, or expiration."
        )
    return token


def acquire_assertion(target, *, interactive=False, silent_only=False):
    """Use existing SSO, optionally recovering the preapproved account/MFA once."""
    try:
        from msal import PublicClientApplication
        from msal.exceptions import MsalError
        from msal.oauth2cli.oauth2 import BrowserInteractionTimeoutError
        from requests.exceptions import RequestException
    except ImportError as error:
        raise live_demo.LiveServiceError(
            "Install the Python dependencies with `python3 -m pip install -r requirements.txt`."
        ) from error
    try:
        requested = [f"api://{target.app_id}/access_as_user"]
        client = auth_session.public_client(
            PublicClientApplication, target.client_id, tenant=target.tenant, account=target.account,
        )
        print("Reusing the pinned Work IQ session with silent refresh first.", file=sys.stderr, flush=True)
        result = auth_session.acquire(
            client, requested, account=target.account,
            allow_browser=not silent_only and (
                interactive or os.environ.get(browser_auth.WIZARD_USER_SIGNIN) == "1"
                or not os.environ.get("IQ_MSAL_CACHE_DIR", "").strip()
            ),
        )
        browser_auth.require_existing_consent(result, label="Work IQ")
        if not silent_only:
            result = browser_auth.recover_signin(
                client, result, requested, tenant=target.tenant, account=target.account,
                client_id=target.client_id, label="Work IQ", interactive=interactive,
            )
    except BrowserInteractionTimeoutError:
        raise live_demo.LiveServiceError("Work IQ browser sign-in timed out without a token.") from None
    except (MsalError, RequestException):
        raise live_demo.LiveServiceError("Microsoft sign-in failed for the configured Work IQ application.") from None
    token = result.get("access_token") if isinstance(result, dict) else None
    if not isinstance(token, str) or not token:
        _, _, detail = browser_auth._failure_details(result)
        raise live_demo.LiveServiceError(
            f"Work IQ SSO failed: {detail}. An existing browser session and preapproved "
            "access_as_user are required. For missing SSO, run "
            "`python3 -m tools.run_track4_demo --interactive` or `python3 -m wizard.backup --resume` "
            "in an interactive terminal; neither command grants new consent."
        )
    return _validate_assertion(token, target)


def _safe_link(value):
    return webiq.citation_identity(value, []) is not None


def retrieve(identity, target, assertion, scenario):
    """Retrieve Work IQ passages using the separately authenticated user."""
    if scenario not in QUESTIONS:
        raise ValueError(f"Unknown Work IQ scenario: {scenario}")
    _validate_assertion(assertion, target)
    identity = auth.search_identity(identity)
    token = foundry_ontology._token(identity)
    question = QUESTIONS[scenario]
    response = live_demo._json_request(
        target.url("knowledgebases", target.knowledge_base, "/retrieve"),
        method="POST", token=token, no_redirect=True, expected_status=200, timeout=130,
        extra_headers={"x-ms-query-work-iq-source-authorization": assertion},
        body={
            "messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
            "retrievalReasoningEffort": {"kind": "low"},
            "outputMode": "extractiveData",
            "includeActivity": True,
            "maxRuntimeInSeconds": 120,
            "knowledgeSourceParams": [{
                "kind": "workIQ",
                "knowledgeSourceName": target.source,
                "alwaysQuerySource": True,
                "failOnError": True,
                "includeReferences": True,
                "includeReferenceSourceData": True,
            }],
        },
    )
    return parse_response(response, target, scenario)


def parse_response(response, target, scenario):
    """Validate native passages and report optional structured citation metadata."""
    question = QUESTIONS[scenario]
    if (
        not isinstance(response, dict) or not isinstance(response.get("activity"), list)
        or not isinstance(response.get("references"), list)
    ):
        raise live_demo.LiveServiceError("Foundry IQ returned an invalid Work IQ response.")
    activities = [
        item for item in response["activity"]
        if isinstance(item, dict) and item.get("type") == "workIQ"
        and item.get("knowledgeSourceName") == target.source
    ]
    if not activities or any(
        item.get("error") or (
            item.get("warning") and not foundry_ontology.document_truncation_warning(item)
        )
        for item in response["activity"] if isinstance(item, dict)
    ):
        raise live_demo.LiveServiceError("Foundry IQ did not complete Work IQ without blocking errors or warnings.")
    activity_ids = {item.get("id") for item in activities if type(item.get("id")) is int}
    if len(activity_ids) != len(activities):
        raise live_demo.LiveServiceError("Foundry IQ returned invalid Work IQ activity IDs.")

    references = []
    metadata_presence = set()
    for ref in response["references"]:
        if (
            not isinstance(ref, dict) or ref.get("type") != "workIQ"
            or type(ref.get("activitySource")) is not int or ref.get("activitySource") not in activity_ids
            or not isinstance(ref.get("id"), str) or not ref["id"].strip()
            or not isinstance(ref.get("sourceData"), dict)
            or not isinstance(ref["sourceData"].get("parts"), list)
        ):
            raise live_demo.LiveServiceError("Foundry IQ returned an unverified Work IQ reference.")
        texts, links = [], []
        has_citation_metadata = False
        invalid_cited_source = False
        for part in ref["sourceData"]["parts"]:
            if not isinstance(part, dict):
                raise live_demo.LiveServiceError("Foundry IQ returned invalid Work IQ source data.")
            if isinstance(part.get("text"), str) and part["text"].strip():
                texts.append(part["text"].strip())
            if part.get("mediaType") == "application/vnd.ms-workiq-reference":
                has_citation_metadata = True
                citations = part.get("data")
                if not isinstance(citations, dict):
                    raise live_demo.LiveServiceError("Foundry IQ returned invalid Work IQ citations.")
                for source_id, citation in citations.items():
                    if isinstance(citation, dict) and citation.get("isCitedInResponse") is True:
                        if (
                            isinstance(source_id, str) and source_id
                            and citation.get("isSourceFiltered") is False
                            and _safe_link(citation.get("targetLink"))
                        ):
                            links.append({"id": source_id, "url": citation["targetLink"]})
                        else:
                            invalid_cited_source = True
        metadata_presence.add(has_citation_metadata)
        # Missing metadata is not a failed retrieval; explicit citation restrictions still apply.
        if texts and (links or not has_citation_metadata) and not invalid_cited_source:
            references.append({
                "citationId": f"workiq-{len(references) + 1}",
                "id": ref["id"],
                "activitySource": ref["activitySource"],
                "text": "\n".join(texts),
                "links": links,
                "citationMetadataStatus": "provided" if has_citation_metadata else "not-provided",
            })
    return {
        "status": "succeeded" if references else "no-evidence",
        "citationMetadataStatus": (
            "provided" if metadata_presence == {True}
            else "partial" if True in metadata_presence else "not-provided"
        ),
        "scenarioId": scenario,
        "query": question,
        "knowledgeBase": target.knowledge_base,
        "knowledgeSource": target.source,
        "identity": {"tenantId": target.tenant, "userObjectId": target.user_oid, "loginHint": target.account},
        "activity": activities,
        "references": references,
    }
