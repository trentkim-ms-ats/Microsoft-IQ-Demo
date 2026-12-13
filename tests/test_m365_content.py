import hashlib
import io
import json
import tempfile
import unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch
from xml.dom import minidom
from zipfile import ZipFile

from tools import m365_content as content, publish_m365


class M365ContentTests(unittest.TestCase):
    def test_reference_reconciles_row_counts_joins_products_campaigns_and_q3(self):
        reference = content.reference()
        self.assertEqual(reference["payments"], {"Success": 814, "Failed": 745, "RetrySuccess": 444, "missing": 1})
        self.assertEqual(reference["return_channels"], {
            "OnlineMall": 238, "MobileApp": 252, "Social": 269, "OfflineStore": 241,
        })
        self.assertEqual(reference["return_tiers"], {"Gold": 256, "Bronze": 219, "Silver": 249, "Platinum": 276})
        self.assertEqual(reference["return_reasons"]["missing"], 1)
        self.assertEqual(reference["campaigns"][0]["attribution_rows"], 36)
        self.assertEqual(reference["campaigns"][1]["attributed_revenue"], "47415.35")
        self.assertEqual(reference["campaigns"][0]["channel_name"], "OnlineMall")
        self.assertEqual(reference["campaigns"][1]["start_date"], "2026-04-03")
        self.assertEqual(reference["customer_examples"]["C00003"]["customer_tier"], "Gold")
        self.assertEqual(reference["products"][1]["unit_price"], "856.05")
        self.assertEqual(next(row["net_to_gross"] for row in reference["q3"] if row["promotion_type"] == "Percent"), 0.7516)

    def test_derived_word_preserves_package_namespaces_and_original_bytes(self):
        path = content.ARCHIVE / "generated/sharepoint/Operations/10_Payment_Failure_and_Retry_Postmortem.docx"
        original = path.read_bytes()
        corrected = content.Corrections().document(original)
        text = "\n".join(content.paragraphs(corrected))
        self.assertIn("Success 814", text)
        self.assertIn("RetrySuccess 444", text)
        self.assertNotIn("Success 670", text)
        self.assertIn(content.VERSION, text)
        self.assertEqual(path.read_bytes(), original)
        with ZipFile(io.BytesIO(original)) as before, ZipFile(io.BytesIO(corrected)) as after:
            self.assertEqual(before.namelist(), after.namelist())
            for name in before.namelist():
                if name not in ("word/document.xml", "word/styles.xml"):
                    self.assertEqual(before.read(name), after.read(name))
            root = minidom.parseString(after.read("word/document.xml")).documentElement
            for prefix in root.getAttribute("mc:Ignorable").split():
                self.assertTrue(root.getAttribute(f"xmlns:{prefix}"))
            self.assertTrue(all(
                node.getAttributeNS(content.W, "eastAsia") == content.KOREAN_FONT
                for node in root.getElementsByTagNameNS(content.W, "rFonts")
            ))

    def test_all_corrected_exports_match_publication_content_without_changing_archive(self):
        originals = {path: hashlib.sha256(path.read_bytes()).digest()
                     for path in content.ARCHIVE.rglob("*") if path.is_file()}
        with tempfile.TemporaryDirectory() as directory:
            output = content.build(Path(directory) / "corrected")
            self.assertEqual(len(list(output.rglob("*.docx"))), 54)
            self.assertEqual(
                json.loads((output / "outlook/messages.json").read_bytes()),
                list(publish_m365._messages().values()),
            )
            self.assertEqual(json.loads((output / "teams/threads.json").read_bytes()), publish_m365._threads())
            for path in (output / "outlook").glob("*.eml"):
                message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
                body = message.get_body(preferencelist=("plain",)).get_content()
                self.assertIn(content.VERSION, body)
                self.assertNotIn("Success 670", body)
            facts = json.loads((output / "content_definitions/facts.json").read_bytes())
            self.assertIn("Success 814", facts["payments"])
            self.assertIn("Fashion Item 00002", facts["products"])
            self.assertNotIn("0.6521", facts["promotions"])
        self.assertEqual(originals, {path: hashlib.sha256(path.read_bytes()).digest() for path in originals})

    def test_semantic_check_rejects_an_uncorrected_renderer(self):
        with patch.object(content.Corrections, "text", side_effect=lambda text: text):
            with self.assertRaisesRegex(ValueError, "unreconciled factual assertion"):
                content.validate()

    def test_output_cannot_replace_the_archive_or_follow_nested_symlinks(self):
        with self.assertRaisesRegex(ValueError, "separate from"):
            content.build(content.ARCHIVE / "generated")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sharepoint").symlink_to(content.ARCHIVE / "generated/sharepoint", target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlinks"):
                content.build(root)

    def test_publication_payloads_use_corrected_documents_mail_and_teams(self):
        catalog = publish_m365._catalog()
        document = next(item for item in catalog if item["id"] == "SP10")
        with patch.object(publish_m365, "_request", side_effect=[
            {"uploadUrl": "https://example.test/upload"}, {"id": "remote", "webUrl": "https://example.test/doc"},
        ]) as request:
            publish_m365._upload_document(document, {
                "sharepoint": {"driveId": "drive", "folders": {document["collection"]: "corrected"}},
            }, "token")
        self.assertIn("Success 814", "\n".join(content.paragraphs(request.call_args.kwargs["raw"])))
        mail = next(item for item in catalog if item["source"] == "Outlook")
        with patch.object(publish_m365, "_request", return_value={}) as request:
            publish_m365._send_mail(mail, publish_m365._messages(), "publisher@example.test", "token")
        payload = request.call_args.kwargs["body"]["message"]
        self.assertIn(content.VERSION, payload["subject"])
        self.assertIn("Success 814", payload["body"]["content"])
        threads = publish_m365._threads()
        self.assertTrue(all(content.VERSION in text for item in threads for _, _, text in item["messages"]))

    def test_old_receipts_block_writes_before_any_remote_operation(self):
        config = {"tenantId": "tenant", "publisherUpn": "publisher",
                  "sharepoint": {}, "onedrive": {}, "teams": {}}
        state = {"items": {"EM01": {"completed": True}}, "context": publish_m365._state_context(config)}
        with patch.object(publish_m365, "_request") as request, patch.object(
            publish_m365, "_save_state"
        ) as save, self.assertRaisesRegex(publish_m365.LiveServiceError, "predate the corrected"):
            publish_m365.publish(config, [], "token", "publisher", state)
        request.assert_not_called()
        save.assert_not_called()
        self.assertNotIn("contentVersion", state)


if __name__ == "__main__":
    unittest.main()
