import json
import tempfile
import unittest
from pathlib import Path

import audit_storage


class AuditStorageTests(unittest.TestCase):
    def test_save_and_read_audit_history_records(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "audit_history.db"
            payload = {
                "business_name": "Bright Smile Dental",
                "business_info": {
                    "business_name": "Bright Smile Dental",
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
                    "homepage_title": "Bright Smile Dental | Austin Family Dentist",
                    "pages_scanned": 2,
                },
                "report_markdown": "# Business Audit Report: Bright Smile Dental",
                "artifacts": {
                    "markdown_path": "/tmp/report.md",
                    "json_path": "/tmp/report.json",
                    "pdf_path": "/tmp/report.pdf",
                },
            }

            audit_id = audit_storage.save_audit_record(db_path, payload)
            history = audit_storage.list_audits(db_path)
            detail = audit_storage.get_audit(db_path, audit_id)

        self.assertEqual(audit_id, 1)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["audit_id"], 1)
        self.assertEqual(history[0]["business_name"], "Bright Smile Dental")
        self.assertEqual(history[0]["overall_score"], 55)
        self.assertEqual(detail["audit_id"], 1)
        self.assertEqual(detail["business_info"]["website_url"], "https://example.com")
        self.assertEqual(detail["artifacts"]["pdf_path"], "/tmp/report.pdf")


if __name__ == "__main__":
    unittest.main()
