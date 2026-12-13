"""Prepare the isolated demo user and optional, narrowly scoped SharePoint access."""

import argparse
import io
import json
import os
import re
import secrets
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile

from tools import demo_tls, env_config, m365_auth, m365_content, provision_m365, publish_m365
from tools import provision_workiq_auth as workiq
from tools.live_demo import LiveServiceError
from tools.provision_workiq_auth import ProvisionError, _id, _upn
from tools.verify_m365 import _drive_target

SAMPLES = {"Q1": "SP10", "Q2": "SP06", "Q3": "SP08", "Q4": "SP07", "Q5": "SP09"}
USER_FIELDS = "id,userPrincipalName,onPremisesSyncEnabled,onPremisesImmutableId"
CREATE_SCOPES = {"User.Create", "User.ReadWrite.All", "Directory.ReadWrite.All"}
LICENSE_SCOPES = {"LicenseAssignment.ReadWrite.All", "User.ReadWrite.All", "Directory.ReadWrite.All"}
PUBLISHER_SCOPES = {"User.Read", "Files.ReadWrite.All"}
SHAREPOINT_PLANS = {"SHAREPOINTSTANDARD", "SHAREPOINTENTERPRISE"}


def administrator_scopes(*, assign_license=False, reuse_user=False):
    scopes = {"User.Read", "Directory.Read.All"}
    if not reuse_user or assign_license:
        scopes.add("User.ReadWrite.All")
    if assign_license:
        scopes.add("LicenseAssignment.ReadWrite.All")
    return scopes


def _required(key):
    value = os.environ.get(key, "").strip()
    if not value:
        raise ProvisionError(f"Set {key} in .env or the process environment.")
    return value


def _demo_upn(graph, tenant):
    org = workiq._one(graph.collection("/organization?$select=id,verifiedDomains"), "Graph organization")
    if _id(org.get("id"), "Graph tenant") != tenant:
        raise ProvisionError("The verified domains belong to a different tenant.")
    domain = workiq._one(
        [d for d in org.get("verifiedDomains", []) if d.get("isInitial") is True],
        "initial M365 tenant domain",
    ).get("name", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.onmicrosoft\.com", domain, re.IGNORECASE):
        raise ProvisionError("The initial M365 tenant domain is not a verified onmicrosoft.com domain.")
    return f"demo@{domain.casefold()}"


def _find_user(graph, upn):
    path = workiq._query("users", "userPrincipalName", upn)
    users = graph.collection(f"{path}&$select={USER_FIELDS}")
    if not users:
        return None
    user = workiq._one(users, "exact query user")
    if (str(user.get("userPrincipalName", "")).casefold() != upn
            or user.get("onPremisesSyncEnabled") not in (False, None)
            or user.get("onPremisesImmutableId")):
        raise ProvisionError("The query UPN did not resolve to a cloud-only user.")
    return user


def _bootstrap_password(tenant, upn):
    """Reserve a private handoff before the non-retriable account creation."""
    directory = Path.home() / ".iq-workshop-workiq"
    if not all(hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "getuid")):
        raise ProvisionError("Secure bootstrap password handoff requires POSIX file permissions.")
    if directory.resolve().is_relative_to(workiq.auth.ROOT.resolve()):
        raise ProvisionError("The bootstrap password directory must be outside the repository.")
    directory.mkdir(mode=0o700, exist_ok=True)
    name = f"demo-{tenant}.txt"
    folder_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        owner = os.fstat(folder_fd)
        if owner.st_uid != os.getuid() or stat.S_IMODE(owner.st_mode) != 0o700:
            raise ProvisionError("The bootstrap password directory must be owned by you and mode 0700.")
        password = "Aa9!" + secrets.token_urlsafe(27)
        try:
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder_fd)
        except FileExistsError:
            raise ProvisionError(
                f"Bootstrap file already exists at {directory / name}. Inspect the tenant before retrying creation."
            ) from None
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(f"UPN: {upn}\nTemporary password: {password}\n")
            file.flush()
            os.fsync(file.fileno())
        os.fsync(folder_fd)
    finally:
        os.close(folder_fd)
    return password, directory / name


def _ensure_user(graph, tenant, upn, admin_id, state, saved_id, user, result):
    pins = {"IQ_M365_TENANT_ID": tenant, "IQ_WORKIQ_ACCOUNT": upn}
    if user is None:
        if saved_id:
            raise ProvisionError("The pinned query user is missing. Do not automatically create a replacement.")
        if not graph.scopes & CREATE_SCOPES:
            raise ProvisionError("The existing Graph token has no approved scope for creating users.")
        password, path = _bootstrap_password(tenant, upn)
        result["bootstrapFile"] = str(path)
        result["account"] = "creation-not-yet-verified"
        created = graph.request("POST", "/users", {
            "accountEnabled": True, "displayName": "IQ Workshop Demo", "mailNickname": "demo",
            "userPrincipalName": upn, "userType": "Member",
            "passwordProfile": {"forceChangePasswordNextSignIn": True, "password": password},
        }, expected_status=201)
        saved_id = _id(created.get("id"), "Created demo user ID")
        # Verify the exact account by object ID and role membership before saving it.
        profile = graph.request("GET", f"/users/{saved_id}?$select={USER_FIELDS}")
        if (profile.get("id") != saved_id or profile.get("onPremisesSyncEnabled") not in (False, None)
                or profile.get("onPremisesImmutableId")):
            raise ProvisionError("Could not verify the new cloud-only demo user; inspect the tenant before retrying.")
        status = "created"
    else:
        if not saved_id or _id(user.get("id"), "Existing query user ID") != saved_id:
            raise ProvisionError("The query UPN already exists but is not pinned to this object; no account was changed.")
        status = "reused"
    user_id = workiq._query_user(graph, upn, admin_id, saved_id)
    state.save({**pins, "IQ_WORKIQ_USER_OID": user_id})
    result["account"] = status
    return user_id


def _sharepoint_skus(graph):
    path = "/subscribedSkus?$select=skuId,skuPartNumber,capabilityStatus,consumedUnits,prepaidUnits,servicePlans"
    return [sku for sku in graph.collection(path) if sku.get("capabilityStatus") == "Enabled"
            and any(p.get("servicePlanName") in SHAREPOINT_PLANS and p.get("provisioningStatus") == "Success"
                    for p in sku.get("servicePlans", []))]


def _available_seats(sku):
    enabled, consumed = (sku.get("prepaidUnits") or {}).get("enabled"), sku.get("consumedUnits")
    if type(enabled) is not int or type(consumed) is not int or enabled < 0 or consumed < 0:
        raise ProvisionError("Graph did not return verifiable SKU capacity.")
    return max(0, enabled - consumed)


def _sku_license(graph, user_id, sku_id):
    rows = graph.collection(f"/users/{user_id}/licenseDetails")
    matching = [row for row in rows if row.get("skuId") == sku_id]
    return workiq._one(matching, "selected user license") if matching else None


def _assign_license(graph, user_id, sku_id, location, sku):
    profile_path = f"/users/{user_id}?$select=id,usageLocation"
    profile = graph.request("GET", profile_path)
    if profile.get("id") != user_id:
        raise ProvisionError("The license target does not match the pinned demo account.")
    current_location = profile.get("usageLocation")
    if current_location not in (None, location):
        raise ProvisionError("The demo user's existing usage location differs; it will not be overwritten.")
    plans = sku["servicePlans"]
    enabled = {_id(p.get("servicePlanId"), "SharePoint plan ID") for p in plans
               if p.get("servicePlanName") in SHAREPOINT_PLANS and p.get("provisioningStatus") == "Success"}
    disabled = sorted({_id(p.get("servicePlanId"), "Service plan ID") for p in plans} - enabled)
    if (existing := _sku_license(graph, user_id, sku_id)) is not None:
        if not any(p.get("servicePlanId") in enabled and p.get("provisioningStatus") == "Success"
                   for p in existing.get("servicePlans", [])):
            raise ProvisionError("The selected SKU is assigned but SharePoint is not enabled yet; no license was changed.")
        return "verified"
    if _available_seats(sku) < 1:
        raise ProvisionError("No unused seat exists for the selected SharePoint SKU. No seat was purchased or moved.")
    if not graph.scopes & LICENSE_SCOPES:
        raise ProvisionError("The existing Graph token lacks an approved license-assignment scope.")
    if current_location is None:
        if not graph.scopes & {"User.ReadWrite.All", "Directory.ReadWrite.All"}:
            raise ProvisionError("An approved user-write scope is required to set the usage location.")
        graph.request("PATCH", f"/users/{user_id}", {"usageLocation": location}, expected_status=204)
        profile = graph.request("GET", profile_path)
        if profile.get("id") != user_id or profile.get("usageLocation") != location:
            raise ProvisionError("Graph did not confirm the requested usage location; inspect before retrying.")
    graph.request("POST", f"/users/{user_id}/assignLicense", {
        "addLicenses": [{"skuId": sku_id, "disabledPlans": disabled}], "removeLicenses": [],
    }, expected_status=200)
    license_detail = _sku_license(graph, user_id, sku_id)
    if not license_detail or not any(
        p.get("servicePlanId") in enabled and p.get("provisioningStatus") == "Success"
        for p in license_detail.get("servicePlans", [])
    ):
        raise ProvisionError("SharePoint licensing is not yet verified; inspect assignment and propagation before retrying.")
    return "assigned"


def _same_document_body(remote, local_path, fetch):
    web, download = (urlsplit(remote.get(key, "")) for key in ("webUrl", "@microsoft.graph.downloadUrl"))
    if (web.scheme != "https" or download.scheme != "https" or web.netloc != download.netloc
            or not re.fullmatch(r"[a-z0-9-]+\.sharepoint\.com", download.netloc, re.IGNORECASE)):
        raise ProvisionError("Unexpected SharePoint download host.")
    # Compare the publisher's corrected body, ignoring SharePoint package metadata.
    try:
        corrected = m365_content.Corrections().document(local_path.read_bytes())
        with ZipFile(io.BytesIO(corrected)) as local, fetch(download.geturl(), timeout=30) as response:
            expected = local.read("word/document.xml")
            limit = 1024 * 1024
            payload = response.read(limit + 1)
            if len(payload) > limit:
                raise ProvisionError("SharePoint sample exceeds the demo document size limit.")
            with ZipFile(io.BytesIO(payload)) as published:
                with published.open("word/document.xml") as body:
                    return body.read(len(expected) + 1) == expected
    except urllib.error.HTTPError as error:
        raise ProvisionError(f"SharePoint sample download returned HTTP {error.code}.") from None
    except TimeoutError:
        raise ProvisionError("SharePoint sample download timed out.") from None
    except (OSError, KeyError, BadZipFile, ExpatError):
        raise ProvisionError("Could not read the SharePoint sample as a Word document.") from None


def _sample_items(graph, config):
    catalog = publish_m365._catalog()
    publish_m365._validate_config(config, catalog)
    state = publish_m365._load_state()
    publish_m365._validate_state_context(config, state)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=demo_tls.create_https_context()), workiq._NoRedirect(),
    )
    targets = {}
    target = config["sharepoint"]
    by_id = {item["id"]: item for item in catalog}
    for sample in SAMPLES.values():
        item = by_id.get(sample, {})
        receipt = state["items"].get(sample, {})
        if (item.get("source") != "SharePoint"
                or not isinstance(receipt, dict) or receipt.get("completed") is not True
                or receipt.get("source") != "SharePoint" or not receipt.get("id") or not receipt.get("webUrl")):
            raise ProvisionError(f"{sample} requires an existing SharePoint publication receipt.")
        local = publish_m365.DATA_ROOT / item["location"]
        folder = target["folders"][item["collection"]]
        remote = graph.request("GET", "/" + _drive_target(target, f"{folder}/{local.name}"))
        if (remote.get("id") != receipt["id"] or remote.get("name") != local.name
                or (remote.get("parentReference") or {}).get("driveId") != target["driveId"]
                or not isinstance(remote.get("file"), dict) or remote.get("webUrl") != receipt["webUrl"]):
            raise ProvisionError(f"{sample} no longer matches its published workshop file; no shares were attempted.")
        try:
            if not _same_document_body(remote, local, opener.open):
                raise ProvisionError("The live file and current corrected workshop document bodies differ.")
        except ProvisionError as error:
            raise ProvisionError(f"{sample}: {error} No shares were attempted.") from None
        targets[sample] = f"/drives/{quote(target['driveId'], safe='')}/items/{quote(receipt['id'], safe='')}"
    if len(set(targets.values())) != len(SAMPLES):
        raise ProvisionError("The approved samples must resolve to five distinct SharePoint files.")
    return targets


def _read_share(graph, path, user_id, upn):
    permissions = graph.collection(path + "/permissions")
    matching = [
        p for p in permissions
        if provision_m365._has_user_permission(p, user_id, upn)
    ]
    if not matching:
        return None
    identity = matching[0].get("grantedToV2") or {}
    directory_id = (identity.get("user") or {}).get("id")
    # SharePoint can return only the site membership claim, without an Entra user facet.
    exact_user = directory_id == user_id or (not directory_id and provision_m365._site_login_matches(identity, upn))
    if (
        len(matching) != 1
        or not exact_user or not matching[0].get("id")
        or matching[0].get("roles") != ["read"]
        or matching[0].get("link") or matching[0].get("inheritedFrom")
        or any(identity.get(key) for key in ("group", "siteGroup", "sharePointGroup", "application"))
    ):
        raise ProvisionError("The existing grant is not the selected user's read-only permission; it was not changed.")
    return matching[0]


def _share_samples(graph, targets, user_id, upn, results):
    existing = {sample: _read_share(graph, path, user_id, upn) for sample, path in targets.items()}
    for sample, path in targets.items():
        if existing[sample] is not None:
            results[sample] = "verified"
            continue
        results[sample] = "grant-not-yet-verified"
        response = graph.request("POST", path + "/invite", {
            "recipients": [{"objectId": user_id}], "roles": ["read"],
            "requireSignIn": True, "sendInvitation": False,
        }, expected_status=200)
        granted = response.get("value")
        if (not isinstance(granted, list) or len(granted) != 1 or not isinstance(granted[0], dict)
                or not granted[0].get("id") or granted[0].get("error")):
            raise ProvisionError(f"{sample} sharing response was incomplete; inspect the grant before retrying.")
        confirmed = _read_share(graph, path, user_id, upn)
        if not confirmed or confirmed.get("id") != granted[0]["id"]:
            raise ProvisionError(f"{sample} read permission could not be verified; inspect before retrying.")
        results[sample] = "granted"


def _publisher_graph(tenant, publisher_upn, token):
    config = json.loads(provision_m365.PUBLISH_CONFIG_PATH.read_bytes())
    if (not isinstance(config, dict) or config.get("tenantId") != tenant
            or _upn(config.get("publisherUpn"), "Track 2 publication publisher") != publisher_upn):
        raise ProvisionError("The publication target must match the configured M365 tenant and publisher.")
    if token is None:
        token = m365_auth.publisher_token(config, PUBLISHER_SCOPES, interactive=True, existing_consent=True)
    m365_auth.publisher_profile(config, token, PUBLISHER_SCOPES)
    return workiq._graph_from_token(token, tenant), config


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Create or reuse the verified demo account.")
    parser.add_argument("--confirm-tenant", default="", help="Exact M365 tenant UUID for apply.")
    parser.add_argument("--confirm-user", default="", help="Exact query user UPN printed by the read-only plan.")
    parser.add_argument("--share-samples", action="store_true",
                        help="Check the five Track 4 file permissions, or grant missing read access with --apply.")
    parser.add_argument("--license-sku", help="UUID of an approved, already purchased SKU with a free SharePoint seat.")
    parser.add_argument("--usage-location", help="Approved two-letter usage country for the selected SKU.")
    args = parser.parse_args(argv)
    if not args.apply and (args.confirm_tenant or args.confirm_user or args.license_sku is not None):
        parser.error("Confirmations and license assignment require --apply.")
    if (args.license_sku is None) != (args.usage_location is None):
        parser.error("--license-sku and --usage-location must be provided together.")

    result = {"mode": "apply" if args.apply else "read-only", "samples": SAMPLES.copy(),
              "nativeWorkIQ": "not-verified"}
    try:
        admin_token = os.environ.pop(workiq.ADMIN_TOKEN, None)
        publisher_token = os.environ.pop("GRAPH_ACCESS_TOKEN", None)
        original_env = dict(os.environ)
        env_config.load_env()
        tenant = _id(_required("IQ_M365_TENANT_ID"), "M365 tenant")
        _id(_required("IQ_AZURE_TENANT_ID"), "Azure tenant")
        if args.apply and args.confirm_tenant != tenant:
            raise ProvisionError("Pass the configured M365 tenant's exact UUID to confirm apply.")
        admin = _upn(
            os.environ.get("IQ_WORKIQ_ADMIN_ACCOUNT", "").strip() or _required("IQ_M365_ADMIN_ACCOUNT"),
            "M365 administrator",
        )
        cache = (os.environ.get("IQ_WORKIQ_AZURE_CONFIG_DIR") or os.environ.get("IQ_M365_ADMIN_AZURE_CONFIG_DIR")
                 or str(Path.home() / ".azure-iq-m365-admin"))
        if admin_token is not None:
            graph = workiq._graph_from_token(admin_token, tenant, read_only=not args.apply)
        elif args.apply and (client := os.environ.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID", "").strip()):
            scopes = administrator_scopes(
                assign_license=bool(args.license_sku),
                reuse_user=bool(os.environ.get("IQ_WORKIQ_ACCOUNT") and os.environ.get("IQ_WORKIQ_USER_OID")),
            )
            graph = workiq._approved_admin_graph(tenant, admin, client, scopes)
        else:
            graph = workiq._cached_admin_graph(tenant, admin, cache, read_only=not args.apply)
        admin_id = workiq._verify_admin(graph, tenant, admin)
        default_upn = _demo_upn(graph, tenant)
        upn = _upn(os.environ.get("IQ_WORKIQ_ACCOUNT") or default_upn, "IQ_WORKIQ_ACCOUNT")
        if upn in {admin, os.environ.get("IQ_M365_ADMIN_ACCOUNT", "").strip().casefold(),
                   os.environ.get("IQ_M365_ACCOUNT", "").strip().casefold(),
                   os.environ.get("IQ_AZURE_ACCOUNT", "").strip().casefold()}:
            raise ProvisionError("The query user must differ from the administrator, publisher, and Azure account.")
        result.update(tenant=tenant, queryUpn=upn)
        if args.apply and _upn(args.confirm_user, "--confirm-user") != upn:
            raise ProvisionError("Confirm the exact query user UPN shown by the read-only plan.")
        state = workiq.LocalState(None, original_env)
        state.check({"IQ_M365_TENANT_ID": tenant, "IQ_WORKIQ_ACCOUNT": upn})
        saved_id = state.object_id("IQ_WORKIQ_USER_OID", os.environ.get("IQ_WORKIQ_USER_OID"))
        if upn != default_upn and not saved_id:
            raise ProvisionError(
                "Pin IQ_WORKIQ_USER_OID for the existing query user; only the default demo account may be created."
            )
        user = _find_user(graph, upn)
        if not args.apply:
            if user is None and not saved_id:
                result["account"] = "available"
            elif user is None or not saved_id:
                raise ProvisionError("The query UPN and saved object ID do not match; inspect before applying.")
            else:
                user_id = workiq._query_user(graph, upn, admin_id, saved_id)
                result["account"] = "verified"
            result["sharePointSkus"] = [
                {"skuId": s["skuId"], "name": s["skuPartNumber"], "unusedSeats": _available_seats(s)}
                for s in _sharepoint_skus(graph)
            ]
        else:
            sku = None
            if args.license_sku is not None:
                if not re.fullmatch(r"[A-Z]{2}", args.usage_location):
                    raise ProvisionError("Use an uppercase two-letter usage location, such as KR.")
                sku_id = _id(args.license_sku, "Approved SharePoint SKU ID")
                sku = workiq._one([s for s in _sharepoint_skus(graph) if s.get("skuId") == sku_id],
                                  "enabled SharePoint SKU")
                if user is None and _available_seats(sku) == 0:
                    raise ProvisionError("No unused seat exists for the selected SharePoint SKU.")
            user_id = _ensure_user(graph, tenant, upn, admin_id, state, saved_id, user, result)
            result["sharePointLicense"] = "not-requested"
            if sku is not None:
                result["sharePointLicense"] = "assignment-not-yet-verified"
                result["sharePointLicense"] = _assign_license(graph, user_id, sku_id, args.usage_location, sku)
        if args.share_samples:
            if not args.apply and result["account"] != "verified":
                raise ProvisionError("A verified, pinned demo account is required to check sample permissions.")
            publisher, config = _publisher_graph(tenant, _upn(_required("IQ_M365_ACCOUNT"), "Track 2 publisher"),
                                                 publisher_token)
            targets = _sample_items(publisher, config)
            result["sampleReadGrants"] = {}
            if args.apply:
                _share_samples(publisher, targets, user_id, upn, result["sampleReadGrants"])
            else:
                grants = {
                    sample: "verified" if _read_share(publisher, path, user_id, upn) else "missing"
                    for sample, path in targets.items()
                }
                result["sampleReadGrants"] = grants
                if "missing" in grants.values():
                    raise ProvisionError("Some sample permissions are missing; review the reported grants before applying.")
    except (OSError, ValueError, LiveServiceError, KeyError, TypeError) as error:
        result["status"] = "blocked"
        print(json.dumps(result, indent=2))
        print(f"Work IQ demo user setup blocked: {error}", file=sys.stderr)
        return 2
    result["status"] = "complete"
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
