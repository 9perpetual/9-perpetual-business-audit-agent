import json
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

warnings.filterwarnings(
    "ignore",
    message=r"'asyncio\.iscoroutinefunction' is deprecated and slated for removal in Python 3\.16; use inspect\.iscoroutinefunction\(\) instead",
    category=DeprecationWarning,
)
warnings.simplefilter("ignore", ResourceWarning)

from fastapi.testclient import TestClient

import business_audit_agent as agent
import api


class BusinessAuditApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_output_dir = agent.OUTPUT_DIR
        agent.OUTPUT_DIR = Path(self.tempdir.name) / "output"
        self.client = TestClient(api.app)

    def tearDown(self):
        agent.OUTPUT_DIR = self.original_output_dir
        self.tempdir.cleanup()

    def test_health_endpoint_returns_ok_status(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_create_audit_returns_artifact_paths_and_scores(self):
        business_info = {
            "business_name": "Bright Smile Dental",
            "website_url": "example.com",
            "industry": "Dental Clinic",
            "location": "Austin, Texas",
        }

        with patch.object(api, "DATABASE_PATH", Path(self.tempdir.name) / "audit_history.db", create=True):
            with patch(
                "business_audit_agent.scrape_website_data",
                return_value={
                    "website_text": "Book online for family dentistry in Austin.",
                    "seo_signals": {
                        "homepage_title": "Bright Smile Dental | Austin Family Dentist",
                        "homepage_meta_description": "Book appointments with a family dentist in Austin.",
                        "homepage_h1": "Bright Smile Dental",
                        "sample_h2_headings": ["Services", "Book Online"],
                        "pages_scanned": 2,
                        "images_without_alt": 0,
                        "total_images": 2,
                    },
                },
            ):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    response = self.client.post("/audit", json=business_info)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["business_name"], "Bright Smile Dental")
        self.assertIn("audit_id", payload)
        self.assertEqual(
            payload["scores"],
            agent.calculate_audit_scores(
                "Book online for family dentistry in Austin.",
                {
                    "homepage_title": "Bright Smile Dental | Austin Family Dentist",
                    "homepage_meta_description": "Book appointments with a family dentist in Austin.",
                    "homepage_h1": "Bright Smile Dental",
                    "sample_h2_headings": ["Services", "Book Online"],
                    "pages_scanned": 2,
                    "images_without_alt": 0,
                    "total_images": 2,
                },
            ),
        )
        self.assertTrue(payload["artifacts"]["markdown_path"].endswith(".md"))
        self.assertTrue(payload["artifacts"]["json_path"].endswith(".json"))
        self.assertTrue(payload["artifacts"]["pdf_path"].endswith(".pdf"))
        self.assertIn("# Business Audit Report: Bright Smile Dental", payload["report_markdown"])

    def test_create_audit_returns_400_for_business_audit_error(self):
        with patch.object(api, "DATABASE_PATH", Path(self.tempdir.name) / "audit_history.db", create=True):
            with patch(
                "api.run_audit_workflow",
                side_effect=agent.InputValidationError("Website URL is required."),
            ):
                response = self.client.post(
                    "/audit",
                    json={
                        "business_name": "Test Business",
                        "website_url": "",
                        "industry": "Plumbing",
                        "location": "Dallas, Texas",
                    },
                )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "Website URL is required."})

    def test_list_audits_returns_saved_audit_history(self):
        business_info = {
            "business_name": "Bright Smile Dental",
            "website_url": "example.com",
            "industry": "Dental Clinic",
            "location": "Austin, Texas",
        }

        with patch.object(api, "DATABASE_PATH", Path(self.tempdir.name) / "audit_history.db", create=True):
            with patch(
                "business_audit_agent.scrape_website_data",
                return_value={
                    "website_text": "Book online for family dentistry in Austin.",
                    "seo_signals": {
                        "homepage_title": "Bright Smile Dental | Austin Family Dentist",
                        "homepage_meta_description": "Book appointments with a family dentist in Austin.",
                        "homepage_h1": "Bright Smile Dental",
                        "sample_h2_headings": ["Services", "Book Online"],
                        "pages_scanned": 2,
                        "images_without_alt": 0,
                        "total_images": 2,
                    },
                },
            ):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    create_response = self.client.post("/audit", json=business_info)

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            history_response = self.client.get("/audits")
            detail_response = self.client.get(f"/audits/{audit_id}")

        self.assertEqual(history_response.status_code, 200)
        history_payload = history_response.json()
        self.assertEqual(len(history_payload), 1)
        self.assertEqual(history_payload[0]["audit_id"], audit_id)
        self.assertEqual(history_payload[0]["business_name"], "Bright Smile Dental")
        self.assertEqual(history_payload[0]["overall_score"], create_response.json()["scores"]["overall_score"])

        self.assertEqual(detail_response.status_code, 200)
        detail_payload = detail_response.json()
        self.assertEqual(detail_payload["audit_id"], audit_id)
        self.assertEqual(detail_payload["business_name"], "Bright Smile Dental")
        self.assertIn("artifacts", detail_payload)
        self.assertTrue(detail_payload["artifacts"]["json_path"].endswith(".json"))

    def test_get_audit_returns_404_for_unknown_id(self):
        with patch.object(api, "DATABASE_PATH", Path(self.tempdir.name) / "audit_history.db", create=True):
            response = self.client.get("/audits/9999")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Audit not found."})


if __name__ == "__main__":
    unittest.main()
