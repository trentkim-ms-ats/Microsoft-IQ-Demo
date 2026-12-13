"""Verify Track 2 publication receipts and Q1-Q5 against Microsoft 365 without writing."""

import argparse
import html
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from tools import env_config, provision_m365 as provision, publish_m365 as publisher
from tools.live_demo import GRAPH_API, LiveServiceError, _graph_search, _read_json
from tools.m365_auth import publisher_profile, publisher_token, query_account, query_token, user_profile

READ_SCOPES = {
    "User.Read", "Team.ReadBasic.All", "Channel.ReadBasic.All", "ChannelMessage.Read.All",
    "Sites.Read.All", "Files.Read.All", "Mail.Read", "Chat.Read",
}
QUERY_SCOPES = {"User.Read", "Sites.Read.All", "Files.Read.All", "ChannelMessage.Read.All", "Chat.Read"}


def _get(path, fields, token):
    resource, _, _ = provision._request(f"{GRAPH_API}/{path}?$select={fields}", token=token)
    return resource


def _drive_target(target, path):
    return f"drives/{quote(target['driveId'], safe='')}/root:/{publisher._encoded_path(path)}"


def _read_documents(config, items, receipts, token, failures):
    roots, ids = {}, defaultdict(set)
    for source in ("SharePoint", "OneDrive"):
        target = config[source.casefold()]
        paths = {Path(folder).parent.as_posix() for folder in target["folders"].values()}
        for path in sorted(paths | set(target["folders"].values())):
            try:
                folder = _get(_drive_target(target, path), "id,folder,webUrl", token)
                if not isinstance(folder.get("folder"), dict) or not folder.get("webUrl"):
                    raise LiveServiceError("Configured path did not resolve to a folder with a URL.")
                if path in paths:
                    roots.setdefault(source, []).append(folder["webUrl"])
            except LiveServiceError as error:
                failures[f"{source}/{path}"] = str(error)

        for item in (entry for entry in items if entry["source"] == source):
            key = item["id"]
            filename = Path(item["location"]).name
            folder = target["folders"][item["collection"]]
            try:
                remote = _get(_drive_target(target, f"{folder}/{filename}"), "id,name,file,webUrl", token)
                receipt_id = receipts.get(key, {}).get("id")
                if (
                    not receipt_id or remote.get("id") != receipt_id
                    or remote.get("name") != filename
                    or not isinstance(remote.get("file"), dict) or not remote.get("webUrl")
                ):
                    raise LiveServiceError("The file at the configured path did not match its receipt.")
                ids[source].add(receipt_id)
            except LiveServiceError as error:
                failures[key] = str(error)
    return roots, ids


def _read_outlook(items, receipts, token, failures):
    query = urlencode({
        "$select": "id,subject,webLink",
        "$filter": "startswith(subject,'[IQ Workshop ')",
        "$top": 50,
    })
    try:
        inbox = provision._collection(f"{GRAPH_API}/me/mailFolders/inbox/messages?{query}", token)
    except LiveServiceError as error:
        failures["Outlook inbox"] = str(error)
        return set()
    inbox_count = defaultdict(int)
    for mail in inbox:
        if mail.get("id") and mail.get("webLink"):
            inbox_count[mail.get("subject")] += 1
    verified = set()
    messages = publisher._messages()
    for item in (entry for entry in items if entry["source"] == "Outlook"):
        key = item["id"]
        subject = publisher.workshop_subject(messages[key])
        if receipts.get(key, {}).get("accepted") and inbox_count[subject] == 1:
            verified.add(subject)
        else:
            failures[key] = f"Expected one matching message in the publisher inbox; found {inbox_count[subject]}."
    return verified


def _message_text(value):
    content = value.get("content") or ""
    if value.get("contentType", "").casefold() == "html":
        content = html.unescape(re.sub(r"<[^>]*>", " ", content))
    return " ".join(content.split())


def _read_teams(config, receipts, token, failures):
    teams = config["teams"]
    team_id = quote(teams["teamId"], safe="")
    base = f"teams/{team_id}"
    try:
        team = _get(base, "id,visibility", token)
        if team.get("id") != teams["teamId"] or team.get("visibility", "").casefold() != "private":
            raise LiveServiceError("The configured Team is not private or does not match.")
        channels = provision._collection(
            f"{GRAPH_API}/{base}/channels?$select=id,displayName,membershipType", token,
        )
    except LiveServiceError as error:
        failures["Teams target"] = str(error)
        return set(), {}
    shared = {
        channel["displayName"]: channel["id"]
        for channel in channels if channel.get("membershipType") == "shared"
    }
    verified_channels = {name for name, channel_id in teams["channels"].items() if shared.get(name) == channel_id}
    for name in teams["channels"].keys() - verified_channels:
        failures[f"Teams/{name}"] = "The configured channel was not found as a shared channel."

    verified_threads = {}
    for thread in publisher._threads():
        key = thread["id"]
        receipt = receipts.get(key, {})
        channel = thread["channel"]
        thread_id = receipt.get("threadId")
        ids = receipt.get("messageIds", [])
        if (
            channel not in verified_channels or receipt.get("channel") != channel or not thread_id
            or len(ids) != len(thread["messages"]) or ids[0] != thread_id or len(set(ids)) != len(ids)
        ):
            failures[key] = "Missing or inconsistent thread receipt for the configured channel."
            continue
        path = (
            f"{base}/channels/{quote(teams['channels'][channel], safe='')}"
            f"/messages/{quote(thread_id, safe='')}"
        )
        try:
            parent, _, _ = provision._request(f"{GRAPH_API}/{path}", token=token)
            replies = provision._collection(f"{GRAPH_API}/{path}/replies", token)
            remote = {msg.get("id"): msg for msg in [parent, *replies]}
            texts = []
            for msg_id, (role, timestamp, text) in zip(ids, thread["messages"]):
                msg = remote.get(msg_id, {})
                body = _message_text(msg.get("body") or {})
                expected = f"[Original role: {role} | {timestamp}] {text}"
                if msg_id == thread_id:
                    expected = f"{thread['title']} {expected}"
                if (
                    msg.get("deletedDateTime") or not msg.get("webUrl")
                    or " ".join(expected.split()) not in body
                ):
                    raise LiveServiceError("A recorded Teams message was missing, deleted or did not match the sample.")
                texts.append(body)
            verified_threads[key] = texts
        except LiveServiceError as error:
            failures[key] = str(error)
    return verified_channels, verified_threads


def _teams_message_key(hit):
    if not isinstance(hit, dict):
        return None
    channel = hit.get("channelIdentity")
    if (
        isinstance(channel, dict)
        and all(isinstance(channel.get(key), str) and channel[key] for key in ("teamId", "channelId"))
        and isinstance(hit.get("id"), str) and hit["id"]
    ):
        return channel["teamId"].casefold(), channel["channelId"], hit["id"]
    url = urlsplit(hit.get("url") or "")
    parts = url.path.split("/")
    team = parse_qs(url.query).get("groupId", [])
    if (
        url.scheme == "https" and url.netloc == "teams.microsoft.com"
        and len(parts) == 5 and parts[1:3] == ["l", "message"] and len(team) == 1
        and parts[3] and parts[4] and unquote(parts[4]) == hit.get("id")
    ):
        return team[0].casefold(), unquote(parts[3]), unquote(parts[4])
    return None


def _published_teams_keys(config, receipts, threads):
    result = set()
    for key in threads:
        receipt = receipts[key]
        channel = receipt["channel"]
        result.update(
            (config["teams"]["teamId"].casefold(), config["teams"]["channels"][channel], message)
            for message in receipt["messageIds"]
        )
    return result


def _teams_search_matches(config, receipts, threads, hits, token, identity_cache):
    known = _published_teams_keys(config, receipts, threads)
    expected = {}
    for key, texts in threads.items():
        receipt = receipts[key]
        channel_id = config["teams"]["channels"][receipt["channel"]]
        for message_id, text in zip(receipt["messageIds"], texts):
            expected[channel_id, message_id] = receipt.get("threadId"), text
    matches, reconciliations = set(), []
    for hit in hits:
        key = _teams_message_key(hit)
        if key is None or key[1:] not in expected:
            continue
        canonical = (config["teams"]["teamId"].casefold(), *key[1:])
        if canonical in matches:
            continue
        if key not in known:
            pair = key[1:]
            if pair not in identity_cache:
                parent_id, text = expected[pair]
                if not parent_id:
                    raise LiveServiceError("Teams search identity reconciliation needs a recorded parent message.")
                path = (
                    f"teams/{quote(config['teams']['teamId'], safe='')}"
                    f"/channels/{quote(pair[0], safe='')}/messages/{quote(parent_id, safe='')}"
                )
                if pair[1] != parent_id:
                    path += f"/replies/{quote(pair[1], safe='')}"
                message = _get(path, "id,channelIdentity,body,deletedDateTime,webUrl", token)
                if (
                    not isinstance(message, dict) or _teams_message_key(message) != canonical
                    or message.get("deletedDateTime") or not message.get("webUrl")
                    or not isinstance(message.get("body"), dict)
                    or not isinstance(message["body"].get("content"), str)
                    or not isinstance(message["body"].get("contentType", ""), str)
                    or _message_text(message["body"]) != text
                ):
                    raise LiveServiceError(
                        "Teams search identity did not reconcile to the exact current published message."
                    )
                identity_cache[pair] = canonical
            if identity_cache[pair] != canonical:
                raise LiveServiceError("Teams search identity reconciliation changed its source binding.")
            reconciliations.append({
                "searchTeamId": key[0], "canonicalTeamId": canonical[0],
                "channelId": pair[0], "messageId": pair[1],
            })
        matches.add(canonical)
    return matches, reconciliations


def _search_scenarios(roots, document_ids, subjects, threads, token, *, config, receipts, mailbox_token=None):
    results, identity_cache = {}, {}
    for scenario_id, scenario in _read_json("track4/scenarios.json").items():
        terms = scenario["workSearchTerms"]
        query = " OR ".join(f'"{term}"' for term in terms)
        sources = {}
        for source in ("SharePoint", "OneDrive", "Outlook"):
            if source == "Outlook":
                restriction = 'subject:"IQ Workshop"'
                entity, field, verified = "message", "title", subjects
            else:
                paths = roots.get(source, [])
                if not paths:
                    sources[source] = {"status": "failed", "error": "No configured demo folder URL."}
                    continue
                restriction = " OR ".join(f'path:"{path}"' for path in paths)
                entity, field, verified = "driveItem", "id", document_ids.get(source, set())
            try:
                hits = _graph_search(
                    entity, f"({query}) AND ({restriction})",
                    mailbox_token if source == "Outlook" and mailbox_token else token, size=50,
                )
                count = len({hit[field] for hit in hits if hit.get(field) in verified})
                sources[source] = {"status": "matched" if count else "no-evidence", "publishedHits": count}
            except LiveServiceError as error:
                sources[source] = {"status": "failed", "error": str(error)}

        pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I)
        matches = [sum(bool(pattern.search(text)) for text in texts) for texts in threads.values()]
        sources["Teams (direct channel read)"] = {
            "status": "matched" if any(matches) else "no-evidence",
            "publishedThreadHits": sum(count > 0 for count in matches),
            "publishedMessageHits": sum(matches),
        }
        try:
            hits = _graph_search("chatMessage", f'({query}) AND "Original role"', token, size=50)
            matches, reconciliations = _teams_search_matches(
                config, receipts, threads, hits, token, identity_cache,
            )
            sources["Teams"] = {
                "status": "matched" if matches else "no-evidence", "publishedMessageHits": len(matches),
                "identityReconciliations": reconciliations,
            }
        except LiveServiceError as error:
            sources["Teams"] = {"status": "failed", "error": str(error)}
        results[scenario_id] = sources
    return results


def receipt_failures(items, receipts):
    return {
        item["id"]: "Missing completed, source-matched publication receipt."
        for item in items if (
            not receipts.get(item["id"], {}).get("completed")
            or receipts[item["id"]].get("source") != item["source"]
        )
    }


def _search_passed(scenarios):
    return bool(scenarios) and all(
        all(sources[name]["status"] != "failed" for name in ("SharePoint", "OneDrive", "Outlook", "Teams"))
        and any(sources[name]["status"] == "matched" for name in ("SharePoint", "OneDrive", "Outlook"))
        and sources["Teams"]["status"] == "matched"
        for sources in scenarios.values()
    )


def verify(config, items, state, token, *, wait_for_index=False, interactive=False):
    publisher_profile(config, token, READ_SCOPES)
    account = query_account(config)
    search_token = query_token(config, QUERY_SCOPES, interactive=interactive)
    user_profile(config["tenantId"], account, search_token, QUERY_SCOPES, label="demo query user")
    receipts = state["items"]
    failures = receipt_failures(items, receipts)
    content_current = state.get("contentVersion") == publisher.m365_content.VERSION
    if not content_current:
        failures["contentVersion"] = (
            "These are historical publication receipts, not proof of the corrected corpus. "
            "Reconcile and approve a separate corrected publication; never clear receipts to resend automatically."
        )
    roots, document_ids = _read_documents(config, items, receipts, token, failures)
    subjects = _read_outlook(items, receipts, token, failures)
    channels, threads = _read_teams(config, receipts, token, failures)
    scenarios = _search_scenarios(
        roots, document_ids, subjects, threads, search_token, config=config, receipts=receipts, mailbox_token=token,
    )
    if wait_for_index and not failures:
        for _ in range(3):
            if _search_passed(scenarios) or any(
                source["status"] == "failed" for sources in scenarios.values() for source in sources.values()
            ):
                break
            time.sleep(30)
            scenarios = _search_scenarios(
                roots, document_ids, subjects, threads, search_token, config=config, receipts=receipts, mailbox_token=token,
            )
    return {
        "executionMode": "live-read-only",
        "queryUpn": account,
        "mailboxUpn": config["publisherUpn"],
        "publicationVerified": not failures,
        "contentVersion": state.get("contentVersion", "original-archive"),
        "contentVersionVerified": content_current,
        "readBack": {
            "SharePoint": len(document_ids["SharePoint"]),
            "OneDrive": len(document_ids["OneDrive"]),
            "Outlook": len(subjects),
            "TeamsChannels": len(channels),
            "TeamsThreads": len(threads),
            "TeamsMessages": sum(map(len, threads.values())),
        },
        "failures": failures,
        "graphSearchSmokePassed": _search_passed(scenarios),
        "scenarios": scenarios,
        "teamsMicrosoftSearch": {
            "status": "succeeded" if scenarios and all(row["Teams"]["status"] == "matched" for row in scenarios.values())
            else "incomplete",
        },
        "verificationPassed": not failures and _search_passed(scenarios),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=provision.PUBLISH_CONFIG_PATH)
    parser.add_argument(
        "--interactive", action="store_true",
        help="Allow one same-scope publisher/demo-user account-selection or MFA recovery; never grant consent.",
    )
    parser.add_argument("--wait-for-index", action="store_true", help="Briefly poll search evidence after a new publication.")
    args = parser.parse_args()
    try:
        env_config.load_env()
        config = json.loads(args.config.read_text(encoding="utf-8"))
        items = publisher._catalog()
        publisher._validate_config(config, items)
        state = publisher._load_state()
        if not state["items"]:
            raise LiveServiceError("No publication receipts were found; verify after publishing.")
        publisher._validate_state_context(config, state, allow_legacy=True)
        token = publisher_token(
            config, READ_SCOPES, interactive=args.interactive and not os.environ.get("GRAPH_ACCESS_TOKEN"),
            existing_consent=True,
        )
        result = verify(config, items, state, token, wait_for_index=args.wait_for_index, interactive=args.interactive)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result["verificationPassed"] else 1
    except (OSError, json.JSONDecodeError, KeyError, LiveServiceError) as error:
        print(f"M365 verification failed: {error}", file=sys.stderr)
        print(json.dumps({"status": "blocked", "error": str(error)}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
