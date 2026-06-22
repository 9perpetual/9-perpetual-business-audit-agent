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

from fastapi.testclient import TestClient

import business_audit_agent as agent
import api


class BusinessAuditApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)

    def test_health_endpoint_returns_ok_status(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_create_audit_returns_artifact_paths_and_scores(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original_output_dir = agent.OUTPUT_DIR
            agent.OUTPUT_DIR = Path(tmpdir)

            business_info = {
                "business_name": "Bright Smile Dental",
                "website_url": "example.com",
                "industry": "Dental Clinic",
                "location": "Austin, Texas",
            }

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

            agent.OUTPUT_DIR = original_output_dir

    def test_create_audit_returns_400_for_business_audit_error(self):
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


if __name__ == "__main__":
    unittest.main()
