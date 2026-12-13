"""Render CSV-reconciled M365 content without modifying the pinned workshop archive."""

import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from pathlib import Path
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile

from track1 import workshop

ROOT = workshop.ROOT
ARCHIVE = ROOT / "track2/data/workshop"
VERSION = "csv-reconciled-v1"
OUTPUT = ROOT / "outputs/m365-content-v1"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
KOREAN_FONT = "Nanum Gothic"
FACT_KEYS = ("campaign", "payments", "attribution", "returns", "promotions", "products", "tiers", "channelReturns")
EN_PREFIXES = {
    "Track 1 campaign reference:": "campaign",
    "Track 1 has 2,004 payments:": "payments",
    "In the current attribution extract,": "attribution",
    "Of 1,000 returns, LateDelivery,": "returns",
    "The 1,000 promotions are split evenly": "promotions",
    "Named Track 1 products:": "products",
    "The 1,200 customers are split evenly": "tiers",
    "Of 1,000 returns, MobileApp": "channelReturns",
}


def reference():
    """Recompute facts from hash-verified CSVs, not from narrative assertions."""
    data = {}
    for name in workshop.FILES:
        rows = workshop.verify(name, (workshop.DATA / f"{name}.csv").read_bytes())
        data[name] = [dict(zip(rows[0], row)) for row in rows[1:]]
    channels = {row["channel_id"]: row["channel_name"] for row in data["channels"]}
    orders = {row["order_id"]: row for row in data["orders"]}
    customers = {row["customer_id"]: row for row in data["customers"]}
    campaigns = []
    for row in data["campaigns"][:4]:
        attributed = [item for item in data["campaign_attribution"] if item["campaign_id"] == row["campaign_id"]]
        campaigns.append(row | {
            "channel_name": channels[row["channel_id"]],
            "attribution_rows": len(attributed),
            "attributed_revenue": str(sum((Decimal(item["attributed_revenue"]) for item in attributed), Decimal("0"))),
        })
    return {
        "campaigns": campaigns,
        "payments": dict(Counter(row["payment_status"] or "missing" for row in data["payments"])),
        "return_reasons": dict(Counter(row["return_reason"] or "missing" for row in data["returns"])),
        "return_channels": dict(Counter(channels[orders[row["order_id"]]["channel_id"]] for row in data["returns"])),
        "return_tiers": dict(Counter(customers[row["customer_id"]]["customer_tier"] for row in data["returns"])),
        "customer_tiers": dict(Counter(row["customer_tier"] for row in data["customers"])),
        "customer_examples": {key: customers[key] for key in ("C00002", "C00003", "C00004", "C00005", "C00007")},
        "products": [row for row in data["products"] if row["product_id"] in ("P00001", "P00002", "P00003", "P00005", "P00006")],
        "promotion_counts": dict(Counter(row["promotion_type"] for row in data["promotions"])),
        "q3": workshop.analyze()["Q3"],
    }


def facts(language="ko"):
    value = reference()
    counts = lambda rows: ", ".join(f"{key} {count}" for key, count in sorted(rows.items()))
    campaign = "; ".join(
        f"{row['campaign_name']} ({row['campaign_id']}, {row['channel_name']}, "
        f"{row['start_date']} ~ {row['end_date']})" for row in value["campaigns"]
    )
    attribution = "; ".join(
        f"{row['campaign_name']} ({row['campaign_id']}): {row['attribution_rows']} / {row['attributed_revenue']} KRW"
        for row in value["campaigns"]
    )
    products = "; ".join(
        f"{row['product_name']} ({row['product_id']}, {row['category']}, {row['unit_price']} {row['currency']})"
        for row in value["products"]
    )
    examples = "; ".join(
        f"{key} {row['customer_segment'] or 'missing'}/{row['customer_tier']}"
        for key, row in value["customer_examples"].items()
    )
    ratios = "; ".join(
        f"{row['promotion_type']} {row['net_to_gross']:.4f}" for row in value["q3"]
    )
    payments = counts(value["payments"])
    reasons = counts(value["return_reasons"])
    channels = counts(value["return_channels"])
    tiers = counts(value["return_tiers"])
    promotions = counts(value["promotion_counts"])
    if language == "en":
        return {
            "campaign": f"CSV campaign reference: {campaign}. These are not the fictional document/event dates.",
            "payments": f"CSV payment records: {payments}. Counts are payment rows, not Q1 order approval rates; RetrySuccess combines outcome and retry information.",
            "attribution": f"CSV attribution row counts / attributed revenue: {attribution}. All extract rows are included; this is not Q1's distinct-order denominator or a payment-status split.",
            "returns": f"CSV return reasons (1000 rows): {reasons}. Order-channel counts: {channels}. These are return records, not customers or Q5 segment rates.",
            "promotions": f"CSV promotion counts: {promotions}. Fixed Q3 sum(net_amount)/sum(gross_amount): {ratios}. This is a discount proxy, not cost-based margin or causal evidence.",
            "products": f"CSV products: {products}. DailyTee Cotton and ComfyChair Home are fictional aliases for P00002 and P00003, not CSV product names. P00050 has anomalous unit_price=0.",
            "tiers": f"CSV customer tiers: {counts(value['customer_tiers'])}. Examples: {examples}. A missing customer_segment does not imply a missing customer_tier.",
            "channelReturns": f"CSV return records by order channel: {channels}; by return-customer tier: {tiers}. All tiers/channels occur. These are row counts, not Q5 distinct-customer or post-return repurchase rates.",
        }
    if language != "ko":
        raise ValueError(f"Unsupported content language: {language}")
    return {
        "campaign": f"CSV 캠페인 기준: {campaign}. 가상 문서·행사 날짜와 구분합니다.",
        "payments": f"CSV 결제 레코드: {payments}. 결제 행 수이며 Q1의 주문 승인율이 아닙니다. RetrySuccess는 결과와 재시도 정보가 섞인 코드입니다.",
        "attribution": f"CSV 귀속 행 수 / 귀속매출: {attribution}. 전체 추출 행 기준이며 Q1의 중복 제거 주문 분모나 결제 상태별 집계가 아닙니다.",
        "returns": f"CSV 반품 사유(1000행): {reasons}. 주문 채널별: {channels}. 반품 레코드 수이며 고객 수나 Q5 세그먼트 비율이 아닙니다.",
        "promotions": f"CSV 프로모션 수: {promotions}. 고정 Q3 sum(net_amount)/sum(gross_amount): {ratios}. 할인 대리 지표이며 원가 기반 마진이나 인과관계 증거가 아닙니다.",
        "products": f"CSV 상품: {products}. DailyTee Cotton과 ComfyChair Home은 P00002와 P00003의 가상 서술용 별칭이며 CSV 상품명이 아닙니다. P00050은 unit_price=0 이상값입니다.",
        "tiers": f"CSV 고객 등급: {counts(value['customer_tiers'])}. 예시: {examples}. customer_segment 결측과 customer_tier 결측은 다릅니다.",
        "channelReturns": f"CSV 반품 레코드의 주문 채널별: {channels}; 반품 고객 등급별: {tiers}. 모든 등급·채널이 존재합니다. Q5의 중복 제거 고객 수나 반품 이후 재구매 비율이 아닙니다.",
    }


def notice(language="ko"):
    if language == "en":
        return (
            f"[{VERSION}] Corrected reading/publication copy; original filenames and search tags are retained. "
            "Numeric facts are recalculated from pinned local CSVs, not live tenant results. "
            "Roles, document/event dates, decisions, trends and causal claims are fictional scenario context, not verified observations. "
            "DailyTee Cotton = P00002/Fashion Item 00002; ComfyChair Home = P00003/Home Item 00003 (scenario aliases only)."
        )
    if language != "ko":
        raise ValueError(f"Unsupported content language: {language}")
    return (
        f"[{VERSION}] 정정 열람·게시본이며 원본 파일명과 검색 태그는 보존합니다. "
        "수치는 고정 로컬 CSV의 재계산 결과이지 실제 테넌트 조회 결과가 아닙니다. "
        "역할·문서/행사 날짜·결정·증감 추세·인과관계 주장은 가상 시나리오이며 검증된 관측이 아닙니다. "
        "DailyTee Cotton = P00002/Fashion Item 00002, ComfyChair Home = P00003/Home Item 00003은 서술용 별칭입니다."
    )


class Corrections:
    def __init__(self, language="ko"):
        self.language = language
        self.facts = facts(language)
        originals = json.loads((ARCHIVE / "content_definitions/facts.json").read_text(encoding="utf-8"))
        self.replacements = {originals[key]: self.facts[key] for key in FACT_KEYS}

    def text(self, text):
        if self.language == "ko":
            for old, new in self.replacements.items():
                text = text.replace(old, new)
        else:
            for prefix, key in EN_PREFIXES.items():
                if text.startswith(prefix):
                    return self.facts[key]
        if any(term in text for term in (
            "SummerPush 직접 귀속행", "SummerPush와 VIPRetention 직접 귀속행",
            "no visible direct SummerPush rows", "missing direct attribution rows for SummerPush",
        )):
            return self.facts["attribution"]
        if "Gold와 Bronze가 각각 500" in text or "Gold and Bronze each account for 500 observed" in text:
            return self.facts["channelReturns"]
        if "C00003" in text and "C00007" in text:
            return self.facts["tiers"]
        if "BackToSchool(CA00002)은 2026-07-15" in text:
            return self.facts["campaign"]
        text = text.replace("Social 채널 SummerPush", "OnlineMall 채널 SummerPush")
        return text.replace("SummerPush on the Social channel", "SummerPush on the OnlineMall channel")

    def document(self, content):
        """Retain the archive's package and formatting; correct paragraph text in a derived copy."""
        with ZipFile(io.BytesIO(content)) as original:
            root = minidom.parseString(original.read("word/document.xml"))
            bodies = root.getElementsByTagNameNS(W, "body")
            if len(bodies) != 1:
                raise ValueError("Word document has no body.")
            body = bodies[0]
            for paragraph in body.getElementsByTagNameNS(W, "p"):
                nodes = paragraph.getElementsByTagNameNS(W, "t")
                old = "".join(child.data for node in nodes for child in node.childNodes if child.nodeType == child.TEXT_NODE)
                corrected = self.text(old)
                if nodes and corrected != old:
                    for index, node in enumerate(nodes):
                        for child in list(node.childNodes):
                            node.removeChild(child)
                        if index == 0:
                            node.appendChild(root.createTextNode(corrected))
            paragraph = root.createElementNS(W, "w:p")
            run = root.createElementNS(W, "w:r")
            text = root.createElementNS(W, "w:t")
            text.appendChild(root.createTextNode(notice(self.language)))
            properties = root.createElementNS(W, "w:rPr")
            fonts = root.createElementNS(W, "w:rFonts")
            fonts.setAttributeNS(W, "w:ascii", "Arial")
            fonts.setAttributeNS(W, "w:hAnsi", "Arial")
            fonts.setAttributeNS(W, "w:eastAsia", KOREAN_FONT if self.language == "ko" else "Arial")
            properties.appendChild(fonts)
            run.appendChild(properties)
            run.appendChild(text)
            paragraph.appendChild(run)
            body.insertBefore(paragraph, body.firstChild)
            if self.language == "ko":
                for fonts in root.getElementsByTagNameNS(W, "rFonts"):
                    fonts.setAttributeNS(W, "w:eastAsia", KOREAN_FONT)
            output = io.BytesIO()
            with ZipFile(output, "w") as derived:
                for entry in original.infolist():
                    payload = original.read(entry.filename)
                    if entry.filename == "word/document.xml":
                        payload = root.toxml(encoding="utf-8")
                    elif self.language == "ko" and entry.filename == "word/styles.xml":
                        styles = minidom.parseString(payload)
                        for fonts in styles.getElementsByTagNameNS(W, "rFonts"):
                            fonts.setAttributeNS(W, "w:eastAsia", KOREAN_FONT)
                        payload = styles.toxml(encoding="utf-8")
                    derived.writestr(entry, payload)
        return output.getvalue()

    def messages(self, messages):
        return [item | {"body": [notice(self.language), *(self.text(text) for text in item["body"])]} for item in messages]

    def threads(self, threads):
        return [item | {"messages": [
            [role, date, notice(self.language) + "\n" + self.text(text)]
            for role, date, text in item["messages"]
        ]} for item in threads]


def paragraphs(content):
    with ZipFile(io.BytesIO(content)) as package:
        root = ET.fromstring(package.read("word/document.xml"))
        return ["".join(node.itertext()) for node in root.findall(f".//{{{W}}}body/{{{W}}}p")]


def validate():
    ko, en = Corrections(), Corrections("en")
    originals = json.loads((ARCHIVE / "content_definitions/facts.json").read_text(encoding="utf-8"))
    forbidden = (
        *(originals[key] for key in FACT_KEYS), *EN_PREFIXES,
        "각 500건", "each account for 500", "0.6521", "3,987.76", "2,450.26",
        "DailyTee Cotton(P00002, Fashion, 17.40)", "ComfyChair Home(P00003, Home, 21.10)",
        "SummerPush 직접 귀속행", "SummerPush와 VIPRetention 직접 귀속행",
        "no visible direct SummerPush rows", "missing direct attribution rows for SummerPush",
    )

    def checked(text):
        if any(term in text for term in forbidden):
            raise ValueError("Corrected M365 content still contains an unreconciled factual assertion.")

    documents = 0
    for source in ("sharepoint", "onedrive"):
        for path in sorted((ARCHIVE / "generated" / source).rglob("*.docx")):
            relative = path.relative_to(ARCHIVE / "generated")
            english = ROOT / "track2/data/documents/en" / relative.with_name(f"{path.stem}.en.docx")
            corrected = [paragraphs(ko.document(path.read_bytes())), paragraphs(en.document(english.read_bytes()))]
            for content in corrected:
                checked("\n".join(content))
            if len(corrected[0]) != len(corrected[1]) or any(
                Counter(re.findall(r"[0-9]+(?:[.,][0-9]+)*", left))
                != Counter(re.findall(r"[0-9]+(?:[.,][0-9]+)*", right))
                for left, right in zip(*corrected)
            ):
                raise ValueError(f"{path.name}: corrected bilingual paragraph/numeric parity mismatch.")
            documents += 2
    messages = json.loads((ARCHIVE / "generated/outlook/messages.json").read_bytes())
    threads = json.loads((ARCHIVE / "generated/teams/threads.json").read_bytes())
    checked(json.dumps(ko.messages(messages), ensure_ascii=False))
    checked(json.dumps(ko.threads(threads), ensure_ascii=False))
    for name in ("sharepoint_docs", "onedrive_docs"):
        for item in json.loads((ARCHIVE / f"content_definitions/{name}.json").read_bytes()):
            for _, texts in item["sections"]:
                for text in texts:
                    checked(ko.text(text))
    return {"contentVersion": VERSION, "bilingualWordDocuments": documents, "mail": len(messages), "threads": len(threads)}


def build(output=OUTPUT):
    """Produce separate local copies; never mutate source assets or publication receipts."""
    output = Path(output).resolve()
    archive_roots = (ARCHIVE.resolve(), (ROOT / "track2/data/documents").resolve())
    if any(output.is_relative_to(path) or path.is_relative_to(output) for path in archive_roots):
        raise ValueError("Corrected output must be separate from the archived content.")
    if output.is_dir() and any(path.is_symlink() for path in output.rglob("*")):
        raise ValueError("Corrected output must not contain symlinks.")
    validate()
    ko, en = Corrections(), Corrections("en")
    generated = ARCHIVE / "generated"
    for path in sorted(generated.rglob("*")):
        if not path.is_file():
            continue
        target = output / path.relative_to(generated)
        target.parent.mkdir(parents=True, exist_ok=True)
        content = path.read_bytes()
        if path.suffix == ".docx":
            content = ko.document(content)
        elif path.suffix == ".eml":
            mail = BytesParser(policy=policy.default).parsebytes(content)
            body = mail.get_body(preferencelist=("plain",))
            if body is None or mail.is_multipart():
                raise ValueError(f"Expected a single-part plain email: {path.name}")
            mail.set_content(notice() + "\n\n" + "\n".join(ko.text(text) for text in body.get_content().splitlines()))
            content = mail.as_bytes()
        elif path.name == "messages.json":
            content = (json.dumps(ko.messages(json.loads(content)), ensure_ascii=False, indent=2) + "\n").encode()
        elif path.name == "threads.json":
            content = (json.dumps(ko.threads(json.loads(content)), ensure_ascii=False, indent=2) + "\n").encode()
        target.write_bytes(content)
    for path in sorted((ROOT / "track2/data/documents/en").rglob("*.docx")):
        target = output / "en" / path.relative_to(ROOT / "track2/data/documents/en")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(en.document(path.read_bytes()))
    definitions = output / "content_definitions"
    definitions.mkdir(exist_ok=True)
    for path in sorted((ARCHIVE / "content_definitions").glob("*.json")):
        value = json.loads(path.read_bytes())
        if path.stem == "outlook_messages":
            value = ko.messages(value)
        elif path.stem == "teams_threads":
            value = ko.threads(value)
        elif path.stem == "facts":
            value = {key: ko.text(text) for key, text in value.items()}
        elif path.stem in ("sharepoint_docs", "onedrive_docs"):
            value = [item | {
                "summary": ko.text(item["summary"]),
                "sections": [["정정본 안내", [notice()]], *[
                    [heading, [ko.text(text) for text in texts]] for heading, texts in item["sections"]
                ]],
            } for item in value]
        (definitions / path.name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
    (output / "corrections.json").write_text(json.dumps({
        "contentVersion": VERSION, "reference": reference(), "ko": ko.facts, "en": en.facts,
        "notice": {"ko": notice(), "en": notice("en")},
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    try:
        print(build(args.output_dir))
    except (OSError, ValueError, KeyError, BadZipFile, ExpatError, ET.ParseError) as error:
        print(f"M365 content correction failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
