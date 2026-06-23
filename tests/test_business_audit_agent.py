import io
import json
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

        seo_signals = {
            "homepage_title": "Bright Smile Dental | Family Dentist in Austin",
            "homepage_meta_description": "Friendly family dentistry and implants in Austin.",
            "homepage_h1": "Bright Smile Dental",
            "sample_h2_headings": ["Dental Services", "Meet the Team"],
            "pages_scanned": 2,
            "images_without_alt": 1,
            "total_images": 4,
        }

        messages = agent.build_messages(
            business_info,
            "Welcome to Bright Smile Dental.",
            seo_signals,
        )
        system_prompt = messages[0]["content"]
        user_prompt = messages[1]["content"]

        self.assertIn("small-business growth strategist", system_prompt)
        self.assertIn("Avoid generic filler", system_prompt)
        self.assertIn("Confidence Level", user_prompt)
        self.assertIn("Prioritize findings by impact and ease of implementation", user_prompt)
        self.assertIn("Include a short assumptions note when website content is limited", user_prompt)
        self.assertIn("homepage and key internal pages", user_prompt)
        self.assertIn("SEO metadata snapshot", user_prompt)
        self.assertIn("images_without_alt", user_prompt)
        self.assertIn("Audit score snapshot", user_prompt)
        self.assertIn("overall_score", user_prompt)

    def test_validate_business_info_rejects_localhost_urls(self):
        with self.assertRaises(agent.InputValidationError) as context:
            agent.validate_business_info(
                {
                    "business_name": "Test Business",
                    "website_url": "http://127.0.0.1:8000",
                    "industry": "Plumbing",
                    "location": "Dallas, Texas",
                }
            )

        self.assertIn("public website URL", str(context.exception))

    def test_validate_business_info_rejects_hostname_resolving_to_private_ip(self):
        fake_dns_result = [
            (2, 1, 6, "", ("10.0.0.8", 443)),
        ]

        with patch("business_audit_agent.socket.getaddrinfo", return_value=fake_dns_result):
            with self.assertRaises(agent.InputValidationError) as context:
                agent.validate_business_info(
                    {
                        "business_name": "Test Business",
                        "website_url": "https://public-looking-example.com",
                        "industry": "Plumbing",
                        "location": "Dallas, Texas",
                    }
                )

        self.assertIn("public website URL", str(context.exception))

    def test_fetch_page_html_rejects_non_html_content(self):
        response = Mock()
        response.status_code = 200
        response.headers = {"Content-Type": "application/pdf"}
        response.raise_for_status = Mock()
        response.text = "%PDF-sample"

        with patch("business_audit_agent.requests.get", return_value=response):
            with self.assertRaises(agent.WebsiteScrapeError) as context:
                agent.fetch_page_html("https://example.com/brochure.pdf")

        self.assertIn("HTML content", str(context.exception))

    def test_fetch_page_html_rejects_redirect_to_localhost(self):
        redirect_response = Mock()
        redirect_response.status_code = 302
        redirect_response.headers = {"Location": "http://127.0.0.1:8000/admin"}
        redirect_response.raise_for_status = Mock()
        redirect_response.text = ""
        redirect_response.url = "https://example.com"

        with patch("business_audit_agent.requests.get", return_value=redirect_response) as mock_get:
            with self.assertRaises(agent.InputValidationError) as context:
                agent.fetch_page_html("https://example.com")

        self.assertIn("public website URL", str(context.exception))
        mock_get.assert_called_once()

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

    def test_extract_seo_signals_returns_title_meta_headings_and_alt_counts(self):
        html = """
        <html>
            <head>
                <title>Bright Smile Dental | Austin Family Dentist</title>
                <meta name="description" content="Family dentistry, cleanings, and implants in Austin." />
            </head>
            <body>
                <h1>Bright Smile Dental</h1>
                <h2>Dental Services</h2>
                <h2>Meet the Team</h2>
                <img src="hero.jpg" alt="Dentist smiling with patient" />
                <img src="office.jpg" alt="" />
                <img src="team.jpg" />
            </body>
        </html>
        """

        seo_signals = agent.extract_seo_signals(html)

        self.assertEqual(seo_signals["title"], "Bright Smile Dental | Austin Family Dentist")
        self.assertEqual(
            seo_signals["meta_description"],
            "Family dentistry, cleanings, and implants in Austin.",
        )
        self.assertEqual(seo_signals["h1"], "Bright Smile Dental")
        self.assertEqual(seo_signals["h2_headings"], ["Dental Services", "Meet the Team"])
        self.assertEqual(seo_signals["total_images"], 3)
        self.assertEqual(seo_signals["images_without_alt"], 2)

    def test_calculate_audit_scores_returns_category_scores_and_overall_score(self):
        website_text = (
            "Bright Smile Dental offers family dentistry, implants, emergency visits, online booking, "
            "insurance information, testimonials, and contact details for Austin families."
        )
        seo_signals = {
            "homepage_title": "Bright Smile Dental | Austin Family Dentist",
            "homepage_meta_description": "Friendly family dentistry and implants in Austin.",
            "homepage_h1": "Bright Smile Dental",
            "sample_h2_headings": ["Dental Services", "Meet the Team", "Book Online"],
            "pages_scanned": 3,
            "images_without_alt": 1,
            "total_images": 6,
        }

        scores = agent.calculate_audit_scores(website_text, seo_signals)

        self.assertEqual(set(scores), {"seo", "ux", "conversion", "automation", "overall_score"})
        self.assertTrue(all(isinstance(value, int) for value in scores.values()))
        self.assertGreaterEqual(scores["overall_score"], 0)
        self.assertLessEqual(scores["overall_score"], 100)

    def test_scrape_website_data_collects_text_and_homepage_seo_snapshot(self):
        home_response = Mock()
        home_response.raise_for_status = Mock()
        home_response.text = """
        <html>
            <head>
                <title>Bright Smile Dental | Austin Family Dentist</title>
                <meta name="description" content="Family dental care in Austin." />
            </head>
            <body>
                <h1>Bright Smile Dental</h1>
                <h2>Dental Services</h2>
                <p>Family dental care in Austin.</p>
                <img src="hero.jpg" alt="Dentist helping patient" />
                <img src="office.jpg" />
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

        def fake_get(url, headers=None, timeout=20, allow_redirects=False):
            if url == "https://example.com":
                return home_response
            if url == "https://example.com/services":
                return services_response
            raise AssertionError(f"Unexpected URL fetched: {url}")

        with patch("business_audit_agent.requests.get", side_effect=fake_get):
            website_data = agent.scrape_website_data("https://example.com", max_pages=2, max_chars=500)

        self.assertIn("Bright Smile Dental", website_data["website_text"])
        self.assertIn("Cleanings, implants, and cosmetic dentistry.", website_data["website_text"])
        self.assertEqual(
            website_data["seo_signals"]["homepage_title"],
            "Bright Smile Dental | Austin Family Dentist",
        )
        self.assertEqual(website_data["seo_signals"]["homepage_h1"], "Bright Smile Dental")
        self.assertEqual(website_data["seo_signals"]["pages_scanned"], 2)
        self.assertEqual(website_data["seo_signals"]["images_without_alt"], 1)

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

        def fake_get(url, headers=None, timeout=20, allow_redirects=False):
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

    def test_export_audit_pdf_creates_file_with_pdf_header(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "audit.pdf"
            business_info = {
                "business_name": "Bright Smile Dental",
                "website_url": "https://brightsmile.example",
                "industry": "Dental Clinic",
                "location": "Austin, Texas",
            }
            scores = {
                "seo": 82,
                "ux": 78,
                "conversion": 74,
                "automation": 68,
                "overall_score": 76,
            }

            agent.export_audit_pdf(
                pdf_path,
                business_info,
                scores,
                "# Executive Summary\n\nStrong local positioning with conversion gaps.",
            )

            self.assertTrue(pdf_path.exists())
            self.assertEqual(pdf_path.read_bytes()[:4], b"%PDF")

    def test_build_score_chart_entries_scales_values_for_pdf_chart(self):
        scores = {
            "seo": 80,
            "ux": 60,
            "conversion": 40,
            "automation": 20,
            "overall_score": 50,
        }

        chart_entries = agent.build_score_chart_entries(scores, max_bar_width=200)

        self.assertEqual([entry["label"] for entry in chart_entries], ["SEO", "UX", "Conversion", "Automation", "Overall"])
        self.assertEqual([entry["value"] for entry in chart_entries], [80, 60, 40, 20, 50])
        self.assertEqual([entry["bar_width"] for entry in chart_entries], [160.0, 120.0, 80.0, 40.0, 100.0])

    def test_export_audit_pdf_creates_larger_client_style_pdf_with_chart(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "styled_audit.pdf"
            business_info = {
                "business_name": "Bright Smile Dental",
                "website_url": "https://example.com",
                "industry": "Dental Clinic",
                "location": "Austin, Texas",
            }
            scores = {
                "seo": 82,
                "ux": 77,
                "conversion": 68,
                "automation": 74,
                "overall_score": 75,
            }
            report_markdown = "# Executive Summary\n\nThis is a polished sample audit.\n\n## SEO Issues\n\n- Missing local landing pages"

            agent.export_audit_pdf(pdf_path, business_info, scores, report_markdown)

            self.assertTrue(pdf_path.exists())
            self.assertEqual(pdf_path.read_bytes()[:4], b"%PDF")
            self.assertGreater(pdf_path.stat().st_size, 2000)

    def test_generate_portfolio_demo_assets_creates_pdf_json_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_input_path = Path(tmpdir) / "fake_local_business.json"
            sample_markdown_path = Path(tmpdir) / "lakeside_family_dental_audit.md"
            sample_input_path.write_text(
                json.dumps(
                    {
                        "business_name": "Lakeside Family Dental",
                        "website_url": "https://www.lakesidefamilydental-example.com",
                        "industry": "Family Dental Practice",
                        "location": "Austin, Texas",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            sample_markdown_path.write_text(
                "# Business Audit Report: Lakeside Family Dental\n\n## Executive Summary\n\nDemo sample.",
                encoding="utf-8",
            )

            assets = agent.generate_portfolio_demo_assets(
                sample_input_path,
                sample_markdown_path,
                Path(tmpdir),
            )

            self.assertTrue(Path(assets["pdf_path"]).exists())
            self.assertTrue(Path(assets["json_path"]).exists())
            self.assertTrue(Path(assets["manifest_path"]).exists())

            manifest = json.loads(Path(assets["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["business_name"], "Lakeside Family Dental")
            self.assertEqual(manifest["pdf_path"], assets["pdf_path"])

        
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
                "business_audit_agent.scrape_website_text",
                side_effect=AssertionError("run_audit_workflow should use scrape_website_data"),
            ):
                with patch(
                    "business_audit_agent.scrape_website_data",
                    return_value={
                        "website_text": "Welcome to Test Business Services and contact info",
                        "seo_signals": {
                            "homepage_title": "Test Business | Home",
                            "homepage_meta_description": "Trusted plumbing in Dallas.",
                            "homepage_h1": "Test Business",
                            "sample_h2_headings": ["Services"],
                            "pages_scanned": 2,
                            "images_without_alt": 0,
                            "total_images": 1,
                        },
                    },
                ):
                    with patch("business_audit_agent.call_llm", return_value="# Executive Summary\n\nStrong business."):
                        output_path = agent.run_audit_workflow(business_info)

            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".md")
            self.assertIn("Test Business", output_path.read_text(encoding="utf-8"))

            json_path = output_path.with_suffix(".json")
            self.assertTrue(json_path.exists())
            exported_data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(exported_data["business_info"]["business_name"], "Test Business")
            self.assertIn("scores", exported_data)
            self.assertEqual(exported_data["report_markdown_path"], str(output_path))

            pdf_path = output_path.with_suffix(".pdf")
            self.assertTrue(pdf_path.exists())
            self.assertEqual(pdf_path.read_bytes()[:4], b"%PDF")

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
                    "business_audit_agent.scrape_website_text",
                    side_effect=AssertionError("main workflow should use scrape_website_data"),
                ):
                    with patch(
                        "business_audit_agent.scrape_website_data",
                        return_value={
                            "website_text": "Welcome to Test Business Services and contact info",
                            "seo_signals": {
                                "homepage_title": "Test Business | Home",
                                "homepage_meta_description": "Trusted plumbing in Dallas.",
                                "homepage_h1": "Test Business",
                                "sample_h2_headings": ["Services"],
                                "pages_scanned": 2,
                                "images_without_alt": 0,
                                "total_images": 1,
                            },
                        },
                    ):
                        with patch("business_audit_agent.call_llm", return_value="# Executive Summary\n\nStrong business."):
                            output = io.StringIO()
                            with redirect_stdout(output):
                                exit_code = agent.main()

            self.assertEqual(exit_code, 0)
            files = list(Path(tmpdir).glob("*.md"))
            self.assertEqual(len(files), 1)
            self.assertIn("Markdown report saved to:", output.getvalue())
            self.assertIn("JSON export saved to:", output.getvalue())
            self.assertIn("PDF report saved to:", output.getvalue())

            agent.OUTPUT_DIR = original_output_dir


if __name__ == "__main__":
    unittest.main()
