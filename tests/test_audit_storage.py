import json
import tempfile
import unittest
from pathlib import Path

import audit_storage


class AuditStorageTests(unittest.TestCase):
    def _sample_payload(self, business_name: str = "Bright Smile Dental") -> dict:
        return {
            "business_name": business_name,
            "business_info": {
                "business_name": business_name,
                "website_url": "https://example.com",
                "industry": "Dental Clinic",
                "location": "Austin, Texas",
            },
            "scores": {
                "seo": 95,
                "ux": 51,
                "conversion": 44,
                "automation": 30,
                "overall_score": 55,
            },
            "seo_signals": {
                "homepage_title": f"{business_name} | Austin Family Dentist",
                "pages_scanned": 2,
            },
            "report_markdown": f"# Business Audit Report: {business_name}",
            "artifacts": {
                "markdown_file": f"output/{business_name.lower().replace(' ', '-')}.md",
                "json_file": f"output/{business_name.lower().replace(' ', '-')}.json",
                "pdf_file": f"output/{business_name.lower().replace(' ', '-')}.pdf",
            },
        }

    def test_save_and_read_audit_history_records(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "audit_history.db"
            payload = self._sample_payload()

            saved_record = audit_storage.save_audit_record(db_path, payload)
            history = audit_storage.list_audits(db_path)
            detail = audit_storage.get_audit(db_path, saved_record["audit_id"])

        self.assertEqual(saved_record["audit_id"], 1)
        self.assertIn("created_at", saved_record)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["audit_id"], 1)
        self.assertEqual(history[0]["business_name"], "Bright Smile Dental")
        self.assertEqual(history[0]["overall_score"], 55)
        self.assertEqual(detail["audit_id"], 1)
        self.assertEqual(detail["business_info"]["website_url"], "https://example.com")
        self.assertEqual(detail["artifacts"]["pdf_file"], "output/bright-smile-dental.pdf")

    def test_list_audits_supports_search_limit_and_offset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "audit_history.db"
            audit_storage.save_audit_record(db_path, self._sample_payload("Bright Smile Dental"))
            audit_storage.save_audit_record(db_path, self._sample_payload("Alpha Plumbing"))
            audit_storage.save_audit_record(db_path, self._sample_payload("Bright Smile Kids"))

            filtered = audit_storage.list_audits(db_path, search="Bright", limit=1, offset=1)

        self.assertEqual(len(filtered), 1)
        self.assertIn("Bright", filtered[0]["business_name"])


if __name__ == "__main__":
    unittest.main()
