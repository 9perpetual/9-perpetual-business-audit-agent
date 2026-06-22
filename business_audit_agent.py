import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup


OUTPUT_DIR = Path("output")
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_BASE_URL = "https://api.openai.com/v1"


class BusinessAuditError(Exception):
    """Base exception for this project."""


class InputValidationError(BusinessAuditError):
    """Raised when the user input is incomplete or invalid."""


class WebsiteScrapeError(BusinessAuditError):
    """Raised when website content cannot be retrieved or parsed."""


class AuditGenerationError(BusinessAuditError):
    """Raised when the LLM request fails or returns invalid data."""


def load_env_file(env_path: str = ".env") -> None:
    env_file = Path(env_path)
    if not env_file.exists():
        return

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def ask_business_details() -> dict:
    print("\n9 Perpetual Business Audit Agent")
    print("-" * 40)

    business_name = input("Business name: ").strip()
    website_url = input("Website URL: ").strip()
    industry = input("Industry: ").strip()
    location = input("Location: ").strip()

    return {
        "business_name": business_name,
        "website_url": website_url,
        "industry": industry,
        "location": location,
    }


def normalize_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return f"https://{url}"
    return url


def validate_business_info(business_info: dict) -> dict:
    required_fields = {
        "business_name": "Business name is required.",
        "website_url": "Website URL is required.",
        "industry": "Industry is required.",
        "location": "Location is required.",
    }

    for field_name, error_message in required_fields.items():
        if not business_info.get(field_name, "").strip():
            raise InputValidationError(error_message)

    business_info["website_url"] = normalize_url(business_info["website_url"].strip())
    return business_info


def build_request_headers() -> dict:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }


def fetch_page_html(url: str) -> str:
    try:
        response = requests.get(url, headers=build_request_headers(), timeout=20)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise WebsiteScrapeError(
            f"Could not retrieve website content from {url}. Please check the URL and try again."
        ) from exc

    return response.text


def extract_readable_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    text = soup.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


def extract_seo_signals(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("title")
    meta_description_tag = soup.find("meta", attrs={"name": re.compile(r"description", re.IGNORECASE)})
    h1_tag = soup.find("h1")
    h2_tags = [tag.get_text(" ", strip=True) for tag in soup.find_all("h2") if tag.get_text(" ", strip=True)]
    image_tags = soup.find_all("img")
    images_without_alt = sum(1 for tag in image_tags if not tag.get("alt", "").strip())

    return {
        "title": title_tag.get_text(" ", strip=True) if title_tag else "",
        "meta_description": meta_description_tag.get("content", "").strip() if meta_description_tag else "",
        "h1": h1_tag.get_text(" ", strip=True) if h1_tag else "",
        "h2_headings": h2_tags[:5],
        "total_images": len(image_tags),
        "images_without_alt": images_without_alt,
    }


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url)
    normalized_path = parsed.path.rstrip("/") or "/"
    cleaned = parsed._replace(fragment="", query="", path=normalized_path)
    return urlunparse(cleaned)


def extract_internal_links(base_url: str, html: str, max_links: int = 4) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    base_domain = urlparse(base_url).netloc
    links = []
    seen = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        absolute_url = canonicalize_url(urljoin(base_url, href))
        parsed = urlparse(absolute_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        if parsed.netloc != base_domain:
            continue
        if absolute_url == canonicalize_url(base_url):
            continue
        if absolute_url in seen:
            continue

        seen.add(absolute_url)
        links.append(absolute_url)
        if len(links) >= max_links:
            break

    return links


def scrape_website_text(url: str, max_pages: int = 3, max_chars: int = 12000) -> str:
    website_data = scrape_website_data(url, max_pages=max_pages, max_chars=max_chars)
    return website_data["website_text"]


def scrape_website_data(url: str, max_pages: int = 3, max_chars: int = 12000) -> dict:
    homepage_html = fetch_page_html(url)
    homepage_seo = extract_seo_signals(homepage_html)
    collected_chunks = [extract_readable_text(homepage_html)]
    pages_scanned = 1

    for link in extract_internal_links(url, homepage_html, max_links=max_pages - 1):
        try:
            page_html = fetch_page_html(link)
            page_text = extract_readable_text(page_html)
        except WebsiteScrapeError:
            continue

        pages_scanned += 1
        if page_text:
            collected_chunks.append(page_text)

    combined_text = "\n\n".join(chunk for chunk in collected_chunks if chunk).strip()
    if not combined_text:
        raise WebsiteScrapeError(
            "No readable website text was found on the homepage. Try a different page or website."
        )

    seo_summary = {
        "homepage_title": homepage_seo["title"],
        "homepage_meta_description": homepage_seo["meta_description"],
        "homepage_h1": homepage_seo["h1"],
        "sample_h2_headings": homepage_seo["h2_headings"],
        "total_images": homepage_seo["total_images"],
        "images_without_alt": homepage_seo["images_without_alt"],
        "pages_scanned": pages_scanned,
    }
    return {
        "website_text": combined_text[:max_chars],
        "seo_signals": seo_summary,
    }


def scrape_homepage_text(url: str, max_chars: int = 12000) -> str:
    html = fetch_page_html(url)
    cleaned_text = extract_readable_text(html)

    if not cleaned_text:
        raise WebsiteScrapeError(
            "No readable website text was found on the homepage. Try a different page or website."
        )

    return cleaned_text[:max_chars]


def build_messages(business_info: dict, website_text: str, seo_signals: dict | None = None) -> list[dict]:
    system_prompt = (
        "You are a senior AI business consultant and small-business growth strategist. "
        "Your job is to audit a local or small business website and produce a professional, practical, client-ready report. "
        "Be specific, commercially aware, and honest about what is visible versus what is assumed. "
        "Avoid generic filler, vague praise, and buzzword-heavy writing. "
        "Return polished Markdown with strong section headings, concise paragraphs, and actionable bullet points."
    )

    seo_snapshot = json.dumps(seo_signals or {}, indent=2)

    user_prompt = f"""
Create a business audit report for this company.

Business details:
{json.dumps(business_info, indent=2)}

Website text collected from the homepage and key internal pages:
\"\"\"
{website_text}
\"\"\"

SEO metadata snapshot:
{seo_snapshot}

Write the report in Markdown.
Audience: a real small business owner who wants clear improvement opportunities, not technical jargon.

Include these sections exactly:
1. Executive Summary
2. Website First Impression
3. Lead Capture Problems
4. SEO Issues
5. Customer Journey Issues
6. AI Automation Opportunities
7. Suggested Service Package
8. Estimated Business Impact
9. Proposal Draft

Quality requirements:
- Prioritize findings by impact and ease of implementation.
- Focus on revenue, trust, conversion, speed-to-lead, search visibility, and customer experience.
- Use specific observations from the website text whenever possible.
- Use the SEO metadata snapshot to comment on titles, meta descriptions, headings, and missing alt text when relevant.
- When evidence is limited, make cautious assumptions instead of pretending certainty.
- Include a short assumptions note when website content is limited.
- For recommendations, explain both the problem and the likely business consequence.
- Keep the proposal persuasive but realistic, as if it could be sent to a paying client.
- For Estimated Business Impact, include a Confidence Level of High, Medium, or Low with a short reason.

Tone requirements:
- Professional
- Helpful
- Strategic
- Plain-English
- No hype
""".strip()

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def call_llm(messages: list[dict]) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise AuditGenerationError("Missing OPENAI_API_KEY environment variable.")

    model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
    base_url = os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL)

    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"].strip()
    except requests.RequestException as exc:
        raise AuditGenerationError(
            "Failed to generate audit report because the AI API request failed."
        ) from exc
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise AuditGenerationError(
            "AI response was missing expected content. Try again or switch models."
        ) from exc

    if not content:
        raise AuditGenerationError("AI response was empty. Try again.")

    return content


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return cleaned or "business-audit"


def build_output_path(business_name: str) -> Path:
    OUTPUT_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{slugify(business_name)}_{timestamp}.md"
    return OUTPUT_DIR / filename


def add_report_title(report_markdown: str, business_info: dict) -> str:
    title = f"# Business Audit Report: {business_info['business_name']}"
    metadata = (
        f"\n\n- Website: {business_info['website_url']}"
        f"\n- Industry: {business_info['industry']}"
        f"\n- Location: {business_info['location']}"
    )
    return f"{title}{metadata}\n\n{report_markdown}"


def run_audit_workflow(business_info: dict) -> Path:
    validated_info = validate_business_info(dict(business_info))
    website_data = scrape_website_data(validated_info["website_url"])
    messages = build_messages(
        validated_info,
        website_data["website_text"],
        website_data["seo_signals"],
    )
    report_markdown = call_llm(messages)

    final_report = add_report_title(report_markdown, validated_info)
    output_path = build_output_path(validated_info["business_name"])
    output_path.write_text(final_report, encoding="utf-8")
    return output_path


def main() -> int:
    load_env_file()

    try:
        business_info = validate_business_info(ask_business_details())

        print("\nScraping website pages...")
        output_path = run_audit_workflow(business_info)

        print("\nAudit complete.")
        print(f"Markdown report saved to: {output_path.resolve()}")
        return 0
    except BusinessAuditError as exc:
        print(f"\nError: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
