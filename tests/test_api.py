import os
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

import api
import business_audit_agent as agent


class BusinessAuditApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_output_dir = agent.OUTPUT_DIR
        self.original_api_key = os.environ.get("BUSINESS_AUDIT_API_KEY")
        self.original_rate_limit_requests = os.environ.get("BUSINESS_AUDIT_RATE_LIMIT_REQUESTS")
        self.original_rate_limit_window = os.environ.get("BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS")
        self.original_proposal_output_dir = os.environ.get("BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR")
        os.environ["BUSINESS_AUDIT_API_KEY"] = "test-api-key"
        os.environ["BUSINESS_AUDIT_RATE_LIMIT_REQUESTS"] = "50"
        os.environ["BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS"] = "60"
        os.environ["BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR"] = str(Path(self.tempdir.name) / "proposal-output")
        agent.OUTPUT_DIR = Path(self.tempdir.name) / "output"
        self.client = TestClient(api.app)
        self.db_path = Path(self.tempdir.name) / "audit_history.db"
        api.RATE_LIMIT_STORAGE.clear()

    def tearDown(self):
        agent.OUTPUT_DIR = self.original_output_dir
        if self.original_api_key is None:
            os.environ.pop("BUSINESS_AUDIT_API_KEY", None)
        else:
            os.environ["BUSINESS_AUDIT_API_KEY"] = self.original_api_key
        if self.original_rate_limit_requests is None:
            os.environ.pop("BUSINESS_AUDIT_RATE_LIMIT_REQUESTS", None)
        else:
            os.environ["BUSINESS_AUDIT_RATE_LIMIT_REQUESTS"] = self.original_rate_limit_requests
        if self.original_rate_limit_window is None:
            os.environ.pop("BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS", None)
        else:
            os.environ["BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS"] = self.original_rate_limit_window
        if self.original_proposal_output_dir is None:
            os.environ.pop("BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR", None)
        else:
            os.environ["BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR"] = self.original_proposal_output_dir
        api.RATE_LIMIT_STORAGE.clear()
        self.tempdir.cleanup()

    def _auth_headers(self, api_key: str = "test-api-key") -> dict:
        return {"X-API-Key": api_key}

    def _sample_business_info(self) -> dict:
        return {
            "business_name": "Bright Smile Dental",
            "website_url": "example.com",
            "industry": "Dental Clinic",
            "location": "Austin, Texas",
        }

    def _sample_website_data(self) -> dict:
        return {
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
        }

    def _sample_service_offerings(self) -> list[dict]:
        return [
            {
                "name": "Conversion Funnel Optimization",
                "description": "Improve calls-to-action, landing-page flow, and lead capture so more website visitors become booked consultations.",
                "outcomes": ["Increase consultation requests", "Reduce drop-off before booking"],
                "deliverables": ["CTA and messaging recommendations", "Lead form optimization plan"],
                "timeline_weeks": 3,
                "recommended": True,
            },
            {
                "name": "Automation Follow-up System",
                "description": "Implement basic AI-assisted follow-up flows for inquiries and missed calls.",
                "outcomes": ["Speed up lead response time"],
                "deliverables": ["Follow-up workflow design"],
                "timeline_weeks": 4,
                "recommended": True,
            },
        ]

    def _sample_pricing_options(self) -> list[dict]:
        return [
            {
                "name": "Starter Engagement",
                "price": 2500,
                "billing_type": "one_time",
                "includes": ["Audit-to-proposal strategy session"],
                "recommended": False,
            },
            {
                "name": "Growth Engagement",
                "price": 1800,
                "billing_type": "monthly",
                "includes": ["Conversion optimization", "Automation setup"],
                "recommended": True,
            },
        ]

    def test_health_endpoint_returns_ok_status(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_create_audit_returns_artifact_files_and_scores(self):
        business_info = self._sample_business_info()
        website_data = self._sample_website_data()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=website_data):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["business_name"], "Bright Smile Dental")
        self.assertIn("audit_id", payload)
        self.assertIn("created_at", payload)
        self.assertEqual(
            payload["scores"],
            agent.calculate_audit_scores(website_data["website_text"], website_data["seo_signals"]),
        )
        self.assertTrue(payload["artifacts"]["markdown_file"].endswith(".md"))
        self.assertTrue(payload["artifacts"]["json_file"].endswith(".json"))
        self.assertTrue(payload["artifacts"]["pdf_file"].endswith(".pdf"))
        self.assertFalse(payload["artifacts"]["markdown_file"].startswith("/"))
        self.assertIn("# Business Audit Report: Bright Smile Dental", payload["report_markdown"])

    def test_create_audit_returns_422_for_input_validation_error(self):
        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch(
                "api.run_audit_workflow",
                side_effect=agent.InputValidationError("Website URL is required."),
            ):
                response = self.client.post(
                    "/audit",
                    json={
                        "business_name": "Test Business",
                        "website_url": "example.com",
                        "industry": "Plumbing",
                        "location": "Dallas, Texas",
                    },
                    headers=self._auth_headers(),
                )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "Website URL is required."})

    def test_create_audit_returns_502_for_upstream_audit_generation_error(self):
        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch(
                "api.run_audit_workflow",
                side_effect=agent.AuditGenerationError("Failed to generate audit report because the AI API request failed."),
            ):
                response = self.client.post("/audit", json=self._sample_business_info(), headers=self._auth_headers())

        self.assertEqual(response.status_code, 502)
        self.assertIn("Failed to generate audit report", response.json()["detail"])

    def test_list_audits_supports_search_limit_and_offset(self):
        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            for business_name in ["Bright Smile Dental", "Alpha Plumbing", "Bright Smile Kids"]:
                business_info = self._sample_business_info() | {"business_name": business_name}
                with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                    with patch(
                        "business_audit_agent.call_llm",
                        return_value="# Executive Summary\n\nStrong local positioning.",
                    ):
                        create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())
                        self.assertEqual(create_response.status_code, 200)

            history_response = self.client.get(
                "/audits",
                params={"search": "Bright", "limit": 1, "offset": 1},
                headers=self._auth_headers(),
            )

        self.assertEqual(history_response.status_code, 200)
        history_payload = history_response.json()
        self.assertEqual(len(history_payload), 1)
        self.assertIn("Bright", history_payload[0]["business_name"])

    def test_get_audit_detail_returns_saved_audit(self):
        business_info = self._sample_business_info()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            detail_response = self.client.get(f"/audits/{audit_id}", headers=self._auth_headers())

        self.assertEqual(detail_response.status_code, 200)
        detail_payload = detail_response.json()
        self.assertEqual(detail_payload["audit_id"], audit_id)
        self.assertEqual(detail_payload["business_name"], "Bright Smile Dental")
        self.assertIn("artifacts", detail_payload)
        self.assertTrue(detail_payload["artifacts"]["json_file"].endswith(".json"))

    def test_download_markdown_artifact_returns_file_contents(self):
        business_info = self._sample_business_info()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            download_response = self.client.get(f"/audits/{audit_id}/markdown", headers=self._auth_headers())

        self.assertEqual(download_response.status_code, 200)
        self.assertIn("attachment;", download_response.headers["content-disposition"])
        self.assertIn(".md", download_response.headers["content-disposition"])
        self.assertIn("# Business Audit Report: Bright Smile Dental", download_response.text)

    def test_download_json_artifact_returns_saved_json_file(self):
        business_info = self._sample_business_info()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            download_response = self.client.get(f"/audits/{audit_id}/json", headers=self._auth_headers())

        self.assertEqual(download_response.status_code, 200)
        self.assertIn("application/json", download_response.headers["content-type"])
        self.assertEqual(download_response.json()["business_info"]["business_name"], "Bright Smile Dental")

    def test_download_pdf_artifact_returns_pdf_file(self):
        business_info = self._sample_business_info()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.",
                ):
                    create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            download_response = self.client.get(f"/audits/{audit_id}/pdf", headers=self._auth_headers())

        self.assertEqual(download_response.status_code, 200)
        self.assertIn("application/pdf", download_response.headers["content-type"])
        self.assertTrue(download_response.content.startswith(b"%PDF"))

    def test_download_artifact_returns_404_when_file_is_missing(self):
        payload = {
            "business_name": "Bright Smile Dental",
            "industry": "Dental Clinic",
            "location": "Austin, Texas",
            "business_info": self._sample_business_info(),
            "overall_score": 72,
            "report_markdown": "# Business Audit Report: Bright Smile Dental",
            "scores": {
                "seo": 70,
                "ux": 74,
                "conversion": 69,
                "automation": 75,
                "overall_score": 72,
            },
            "seo_signals": self._sample_website_data()["seo_signals"],
            "artifacts": {
                "markdown_file": "output/missing.md",
                "json_file": "output/missing.json",
                "pdf_file": "output/missing.pdf",
            },
        }

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            saved_record = api.save_audit_record(self.db_path, payload)
            download_response = self.client.get(f"/audits/{saved_record['audit_id']}/markdown", headers=self._auth_headers())

        self.assertEqual(download_response.status_code, 404)
        self.assertEqual(download_response.json(), {"detail": "Requested artifact file was not found on disk."})

    def test_build_audit_payload_raises_controlled_error_for_malformed_json_artifact(self):
        output_path = Path(self.tempdir.name) / "output" / "broken_audit.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("# Broken audit", encoding="utf-8")
        output_path.with_suffix(".json").write_text('{"unexpected": true}', encoding="utf-8")

        with self.assertRaises(agent.ArtifactExportError) as context:
            api.build_audit_payload(output_path)

        self.assertIn("reloaded safely", str(context.exception))

    def test_get_audit_returns_404_for_unknown_id(self):
        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            response = self.client.get("/audits/9999", headers=self._auth_headers())

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Audit not found."})

    def test_protected_endpoint_rejects_missing_api_key(self):
        response = self.client.get("/audits")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Missing API key."})

    def test_protected_endpoint_rejects_invalid_api_key(self):
        response = self.client.get("/audits", headers=self._auth_headers("wrong-key"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "Invalid API key."})

    def test_protected_endpoint_allows_valid_api_key(self):
        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            response = self.client.get("/audits", headers=self._auth_headers())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_rate_limit_returns_429_when_exceeded(self):
        os.environ["BUSINESS_AUDIT_RATE_LIMIT_REQUESTS"] = "2"
        os.environ["BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS"] = "60"
        api.RATE_LIMIT_STORAGE.clear()

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            first_response = self.client.get("/audits", headers=self._auth_headers())
            second_response = self.client.get("/audits", headers=self._auth_headers())
            third_response = self.client.get("/audits", headers=self._auth_headers())

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(third_response.status_code, 429)
        self.assertEqual(third_response.json(), {"detail": "Rate limit exceeded. Try again later."})

    def test_create_audit_with_proposal_returns_integrated_proposal_output(self):
        request_payload = self._sample_business_info() | {
            "service_offerings": self._sample_service_offerings(),
            "pricing_options": self._sample_pricing_options(),
        }

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.\n\n## Lead Capture Problems\n\nBooking friction is reducing lead conversion.\n\n## AI Automation Opportunities\n\nAutomated follow-up could recover more inquiries.",
                ):
                    response = self.client.post("/audit/proposal", json=request_payload, headers=self._auth_headers())

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("proposal", payload)
        self.assertIn("proposal_markdown", payload)
        self.assertIn("proposal_artifacts", payload)
        self.assertEqual(payload["business_name"], "Bright Smile Dental")
        self.assertIn("executive_summary", payload["proposal"])
        self.assertIn("## Executive Summary", payload["proposal_markdown"])
        self.assertTrue(Path(payload["proposal_artifacts"]["markdown_path"]).exists())
        self.assertTrue(Path(payload["proposal_artifacts"]["pdf_path"]).exists())
        self.assertTrue(Path(payload["proposal_artifacts"]["json_path"]).exists())

    def test_create_proposal_for_existing_audit_returns_proposal(self):
        business_info = self._sample_business_info()
        proposal_request = {
            "service_offerings": self._sample_service_offerings(),
            "pricing_options": self._sample_pricing_options(),
        }

        with patch.object(api, "DATABASE_PATH", self.db_path, create=True):
            with patch("business_audit_agent.scrape_website_data", return_value=self._sample_website_data()):
                with patch(
                    "business_audit_agent.call_llm",
                    return_value="# Executive Summary\n\nStrong local positioning.\n\n## Lead Capture Problems\n\nBooking friction is reducing lead conversion.",
                ):
                    create_response = self.client.post("/audit", json=business_info, headers=self._auth_headers())

            self.assertEqual(create_response.status_code, 200)
            audit_id = create_response.json()["audit_id"]
            proposal_response = self.client.post(
                f"/audits/{audit_id}/proposal",
                json=proposal_request,
                headers=self._auth_headers(),
            )

        self.assertEqual(proposal_response.status_code, 200)
        payload = proposal_response.json()
        self.assertEqual(payload["audit_id"], audit_id)
        self.assertEqual(payload["business_name"], "Bright Smile Dental")
        self.assertIn("proposal", payload)
        self.assertTrue(Path(payload["proposal_artifacts"]["markdown_path"]).exists())

    def test_create_proposal_for_existing_audit_returns_404_for_unknown_id(self):
        response = self.client.post(
            "/audits/9999/proposal",
            json={
                "service_offerings": self._sample_service_offerings(),
                "pricing_options": self._sample_pricing_options(),
            },
            headers=self._auth_headers(),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Audit not found."})


if __name__ == "__main__":
    unittest.main()
