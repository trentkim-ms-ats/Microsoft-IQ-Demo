"""Verify the shipped demo package without signing in or contacting services."""

import ast
import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from tools import env_config, fabric_graph, live_demo, m365_content, publish_m365, webiq
from tools.run_track4_demo import FIXTURE_COUNTS
from track1 import load_fabric, workshop

ROOT = live_demo.ROOT
TRACK2 = publish_m365.DATA_ROOT.parent
# Adapted package in SOURCES.md: sorted UTF-8 paths, NUL separators and SHA-256 file digests.
TRACK2_DIGEST = "0f35df1090ad29a6dd29bbd2bf91d638308a238389119653326c5f439c20fba7"


def _check_word(path):
    with ZipFile(path) as doc:
        root = ET.fromstring(doc.read("word/document.xml"))
        if doc.testzip() is not None or not root.findall(".//{*}body//{*}t"):
            raise ValueError(f"{path}: corrupt or empty Word document.")


def _check_word_translations(generated, english):
    expected = {
        path.relative_to(generated).with_name(f"{path.stem}.en.docx")
        for source in ("sharepoint", "onedrive")
        for path in (generated / source).rglob("*.docx")
    }
    found = {path.relative_to(english) for path in english.rglob("*.docx")}
    if expected != found:
        missing = sorted(path.as_posix() for path in expected - found)
        unexpected = sorted(path.as_posix() for path in found - expected)
        raise ValueError(f"English Word inventory mismatch: missing={missing}, unexpected={unexpected}")
    for path in sorted(expected):
        _check_word(english / path)
    return len(expected)


def _check_track2():
    files = sorted(
        p for folder in ("content_definitions", "generated") for p in (TRACK2 / folder).rglob("*")
        if p.is_file() and p.name not in (".DS_Store", "README.md")
    )
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(TRACK2).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    if len(files) != 53 or digest.hexdigest() != TRACK2_DIGEST:
        raise ValueError(f"Track 2 files differ from the pinned workshop package ({len(files)}/53 files).")

    catalog = publish_m365._catalog()
    messages = {
        item["id"]: item for item in json.loads((TRACK2 / "generated/outlook/messages.json").read_bytes())
    }
    threads = json.loads((TRACK2 / "generated/teams/threads.json").read_bytes())
    generated = publish_m365.DATA_ROOT
    with (generated / "manifests/content_manifest.csv").open(newline="", encoding="utf-8-sig") as file:
        manifest = list(csv.DictReader(file))
    if manifest != [
        {key: ";".join(value) if isinstance(value, list) else value for key, value in item.items()}
        for item in catalog
    ]:
        raise ValueError("Track 2 CSV and JSON manifests differ.")
    for definition, package in (("outlook_messages", "outlook/messages"), ("teams_threads", "teams/threads")):
        if json.loads((TRACK2 / f"content_definitions/{definition}.json").read_bytes()) != json.loads(
            (generated / f"{package}.json").read_bytes()
        ):
            raise ValueError(f"Track 2 generated package differs from {definition}.json.")

    coverage = defaultdict(set)
    for item in catalog:
        source = item["source"]
        path = generated / item["location"]
        if source in ("SharePoint", "OneDrive"):
            _check_word(path)
        elif source == "Outlook":
            message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            body = message.get_body(preferencelist=("plain",))
            expected = messages[item["id"]]
            if (
                message.defects or message["Subject"] != expected["subject"]
                or body is None or any(text not in body.get_content() for text in expected["body"])
            ):
                raise ValueError(f"{item['location']}: mail does not match the message definition.")
        for keyword in item["keywords"]:
            coverage[keyword.casefold()].add(source)
    counts = dict(publish_m365.EXPECTED_COUNTS)
    counts["TeamsThreads"] = counts.pop("Teams")
    counts["TeamsMessages"] = sum(len(thread["messages"]) for thread in threads)
    readiness = json.loads((generated / "manifests/readiness_expected.json").read_bytes())
    if (
        readiness["primaryContentCount"] != len(catalog) or readiness["sourceCounts"] != counts
        or any(set(sources) - coverage[term.casefold()] for term, sources in readiness["requiredKeywordCoverage"].items())
    ):
        raise ValueError("Track 2 counts or keyword coverage differ from the readiness manifest.")
    return {"files": len(files), "contentItems": len(catalog), "counts": counts}, coverage


def _markdown(text):
    return re.sub(r"(?ms)^(`{3,}|~{3,})[^\n]*\n.*?^\1[ \t]*$", "", text)


def _anchors(text):
    text = _markdown(text)
    used = set()
    for heading in re.findall(r"(?m)^#{1,6}\s+(.+)$", text):
        base = re.sub(r"[^\w -]", "", heading.strip().casefold()).replace(" ", "-")
        anchor, n = base, 0
        while anchor in used:
            n += 1
            anchor = f"{base}-{n}"
        used.add(anchor)
    return used | set(re.findall(r'<a name="([^"]+)"></a>', text))


def _check_docs(root):
    root = root.resolve()
    files = sorted(root.glob("*.md")) + sorted(
        file for folder in ("docs", "track1", "track2", "track3", "track4")
        for file in (root / folder).rglob("*.md")
        if "outputs" not in file.relative_to(root).parts
    ) + sorted((root / "wizard").glob("*.md"))
    for file in files:
        text = _markdown(file.read_text(encoding="utf-8"))
        for link in re.findall(r"\[[^\]\n]*\]\(([^)\s]+)\)", text):
            url = urlsplit(link.strip("<>"))
            if url.scheme or url.netloc:
                continue
            target = (file.parent / unquote(url.path)).resolve() if url.path else file
            if not target.is_relative_to(root) or not target.exists():
                raise ValueError(f"{file.relative_to(root)}: broken local link: {link}")
            if url.fragment and target.suffix == ".md" and unquote(url.fragment) not in _anchors(
                target.read_text(encoding="utf-8")
            ):
                raise ValueError(f"{file.relative_to(root)}: missing section in local link: {link}")
    return len(files)


def check():
    counts = {name: count for name, (_, count) in workshop.FILES.items()}
    if (
        set(workshop.DATA.glob("*.csv")) != {workshop.DATA / f"{name}.csv" for name in counts}
        or counts != load_fabric.ROWS
        or {name: digest for name, (digest, _) in workshop.FILES.items()} != load_fabric.SHA256
    ):
        raise ValueError("Track 1 CSV inventory differs from the Notebook loader manifest.")
    metric_counts = {key: len(rows) for key, rows in workshop.analyze().items()}
    if metric_counts != FIXTURE_COUNTS:
        raise ValueError(f"Track 1 Q1-Q5 results have unexpected counts: {metric_counts}")
    notebooks = [
        f"{stem}{suffix}.ipynb"
        for stem in ("IQ_Workshop_Track1_KO", "IQ_Workshop_Ontology_AutoCreate")
        for suffix in ("", ".en")
    ]
    for name in notebooks:
        notebook = live_demo._read_json(f"track1/{name}")
        if notebook["nbformat"] != 4 or not notebook["cells"]:
            raise ValueError(f"{name}: expected a nonempty version 4 Notebook.")
        for cell in notebook["cells"]:
            if cell["cell_type"] == "code":
                ast.parse("".join(cell["source"]), filename=name)

    track2, coverage = _check_track2()
    track2["englishWordDocuments"] = _check_word_translations(
        publish_m365.DATA_ROOT, ROOT / "track2/data/documents/en",
    )
    track2["correctedContent"] = m365_content.validate()
    now = datetime.now(timezone.utc)
    profiles = {profile: list(webiq.load_specs(profile, now, 7)) for profile in webiq.PROFILES}
    scenarios = live_demo._read_json("track4/scenarios.json")
    if not set(scenarios) == set(profiles["demo"]) == set(fabric_graph.QUERIES) == set(live_demo._fabric_statements()):
        raise ValueError("Track 4 scenario IDs do not match the SQL, GraphModel and public-query catalogs.")
    for key, scenario in scenarios.items():
        terms = scenario.get("workSearchTerms")
        if (
            any(not isinstance(scenario.get(field), str) or not scenario[field].strip()
                for field in ("question", "ontologyQuery", "limitations"))
            or not isinstance(terms, list) or not terms
            or any(not isinstance(term, str) or not term.strip() for term in terms)
            or set().union(*(coverage[term.casefold()] for term in terms)) != set(publish_m365.EXPECTED_COUNTS)
        ):
            raise ValueError(f"{key}: incomplete scenario or Work IQ search coverage in the original corpus.")
    example = {}
    env_config.load_env(ROOT / ".env.example", environ=example)
    if example.keys() != env_config.CONFIG_KEYS or any(example.values()):
        raise ValueError(".env.example must contain every supported setting with no deployment values.")
    return {
        "mode": "offline", "status": "succeeded",
        "track1": {"csvFiles": len(counts), "rows": sum(counts.values()), "metricRows": metric_counts, "notebooks": len(notebooks)},
        "track2": track2, "track3": profiles, "track4": list(scenarios),
        "markdownFiles": _check_docs(ROOT),
    }
