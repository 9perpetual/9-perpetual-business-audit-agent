import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import requests

import business_audit_agent as agent


class BusinessAuditAgentTests(unittest.TestCase):
    def test_build_messages_includes_professional_small_business_guidance(self):
        business_info = {
            "business_name": "Bright Smile Dental",
            "website_url": "https://brightsmile.example",
            "industry": "Dental Clinic",
            "location": "Austin, Texas",
        }

        messages = agent.build_messages(business_info, "Welcome to Bright Smile Dental.")
        system_prompt = messages[0]["content"]
        user_prompt = messages[1]["content"]

        self.assertIn("small-business growth strategist", system_prompt)
        self.assertIn("Avoid generic filler", system_prompt)
        self.assertIn("Confidence Level", user_prompt)
        self.assertIn("Prioritize findings by impact and ease of implementation", user_prompt)
        self.assertIn("Include a short assumptions note when website content is limited", user_prompt)
        self.assertIn("homepage and key internal pages", user_prompt)

    def test_extract_internal_links_returns_unique_same_domain_links(self):
        html = """
        <html>
            <body>
                <a href="/about">About</a>
                <a href="https://example.com/services">Services</a>
                <a href="https://other.com/contact">Outside</a>
                <a href="#footer">Footer</a>
                <a href="mailto:test@example.com">Email</a>
                <a href="/about">About Duplicate</a>
            </body>
        </html>
        """

        links = agent.extract_internal_links("https://example.com", html, max_links=5)

        self.assertEqual(
            links,
            ["https://example.com/about", "https://example.com/services"],
        )

    def test_scrape_website_text_combines_homepage_and_internal_pages(self):
        home_response = Mock()
        home_response.raise_for_status = Mock()
        home_response.text = """
        <html>
            <body>
                <h1>Bright Smile Dental</h1>
                <p>Family dental care in Austin.</p>
                <a href="/services">Services</a>
            </body>
        </html>
        """

        services_response = Mock()
        services_response.raise_for_status = Mock()
        services_response.text = """
        <html>
            <body>
                <h2>Our Services</h2>
                <p>Cleanings, implants, and cosmetic dentistry.</p>
            </body>
        </html>
        """

        def fake_get(url, headers=None, timeout=20):
            if url == "https://example.com":
                return home_response
            if url == "https://example.com/services":
                return services_response
            raise AssertionError(f"Unexpected URL fetched: {url}")

        with patch("business_audit_agent.requests.get", side_effect=fake_get):
            website_text = agent.scrape_website_text("https://example.com", max_pages=2, max_chars=500)

        self.assertIn("Bright Smile Dental", website_text)
        self.assertIn("Family dental care in Austin.", website_text)
        self.assertIn("Cleanings, implants, and cosmetic dentistry.", website_text)

    def test_scrape_homepage_text_raises_friendly_error_for_request_failure(self):
        with patch("business_audit_agent.requests.get", side_effect=requests.RequestException("boom")):
            with self.assertRaises(agent.WebsiteScrapeError) as context:
                agent.scrape_homepage_text("https://example.com")

        self.assertIn("Could not retrieve website content", str(context.exception))

    def test_scrape_homepage_text_raises_when_no_readable_text_found(self):
        response = Mock()
        response.text = "<html><body><script>ignore()</script></body></html>"
        response.raise_for_status = Mock()

        with patch("business_audit_agent.requests.get", return_value=response):
            with self.assertRaises(agent.WebsiteScrapeError) as context:
                agent.scrape_homepage_text("https://example.com")

        self.assertIn("No readable website text", str(context.exception))

    def test_call_llm_raises_friendly_error_for_api_failure(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("business_audit_agent.requests.post", side_effect=requests.RequestException("api down")):
                with self.assertRaises(agent.AuditGenerationError) as context:
                    agent.call_llm([{"role": "user", "content": "hello"}])

        self.assertIn("Failed to generate audit report", str(context.exception))

    def test_call_llm_raises_friendly_error_for_missing_content(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {"choices": []}

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("business_audit_agent.requests.post", return_value=response):
                with self.assertRaises(agent.AuditGenerationError) as context:
                    agent.call_llm([{"role": "user", "content": "hello"}])

        self.assertIn("AI response was missing expected content", str(context.exception))

    def test_main_prints_friendly_error_and_returns_1_for_empty_url(self):
        user_inputs = ["Test Business", "", "Plumbing", "Dallas, Texas"]

        with patch("builtins.input", side_effect=user_inputs):
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = agent.main()

        self.assertEqual(exit_code, 1)
        self.assertIn("Website URL is required", output.getvalue())

    def test_run_audit_workflow_saves_report_and_returns_output_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original_output_dir = agent.OUTPUT_DIR
            agent.OUTPUT_DIR = Path(tmpdir)

            business_info = {
                "business_name": "Test Business",
                "website_url": "example.com",
                "industry": "Plumbing",
                "location": "Dallas, Texas",
            }

            with patch(
                "business_audit_agent.scrape_homepage_text",
                side_effect=AssertionError("run_audit_workflow should use scrape_website_text"),
            ):
                with patch(
                    "business_audit_agent.scrape_website_text",
                    return_value="Welcome to Test Business Services and contact info",
                ):
                    with patch("business_audit_agent.call_llm", return_value="# Executive Summary\n\nStrong business."):
                        output_path = agent.run_audit_workflow(business_info)

            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".md")
            self.assertIn("Test Business", output_path.read_text(encoding="utf-8"))

            agent.OUTPUT_DIR = original_output_dir

    def test_main_saves_report_and_returns_0_on_success(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original_output_dir = agent.OUTPUT_DIR
            agent.OUTPUT_DIR = Path(tmpdir)

            user_inputs = [
                "Test Business",
                "example.com",
                "Plumbing",
                "Dallas, Texas",
            ]

            with patch("builtins.input", side_effect=user_inputs):
                with patch(
                    "business_audit_agent.scrape_homepage_text",
                    side_effect=AssertionError("main workflow should use scrape_website_text"),
                ):
                    with patch(
                        "business_audit_agent.scrape_website_text",
                        return_value="Welcome to Test Business Services and contact info",
                    ):
                        with patch("business_audit_agent.call_llm", return_value="# Executive Summary\n\nStrong business."):
                            output = io.StringIO()
                            with redirect_stdout(output):
                                exit_code = agent.main()

            self.assertEqual(exit_code, 0)
            files = list(Path(tmpdir).glob("*.md"))
            self.assertEqual(len(files), 1)
            self.assertIn("Markdown report saved to:", output.getvalue())

            agent.OUTPUT_DIR = original_output_dir


if __name__ == "__main__":
    unittest.main()
