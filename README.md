# 9 Perpetual Business Audit Agent

A Python-based AI agent that takes a business name, website URL, industry, and location, then generates a structured business audit report in Markdown, JSON, and PDF.

This project was built as a beginner-friendly portfolio piece for AI Solutions Engineering / Agentic Engineering. It combines web scraping, prompt engineering, API integration, structured output generation, business analysis, artifact delivery, and lightweight API product design into one workflow.

## Portfolio snapshot

This repository demonstrates how to build an end-to-end agent workflow that:
- collects structured business inputs
- scrapes and summarizes live website content
- extracts SEO and UX signals
- prompts an LLM to produce a useful audit
- saves client-style artifacts in multiple formats
- exposes the workflow through CLI, Streamlit, and FastAPI interfaces
- stores audit history and supports artifact downloads through an API

## Recruiter-friendly highlights

- Multiple interfaces: CLI, Streamlit UI, and FastAPI backend
- Multi-format outputs: Markdown, JSON, PDF, and proposal artifacts
- Security-aware scraping: SSRF reduction, redirect checks, and DNS-aware hostname validation
- Product thinking: saved audit history, download endpoints, API-key protection, and rate limiting
- Test coverage: unittest suite covering core workflow, API behavior, storage, and PDF/chart helpers

## Fastest demo path

If you want to see the project quickly:
1. Open `sample_output/lakeside_family_dental_audit.pdf`
2. Review `sample_output/lakeside_family_dental_audit.json`
3. Run `streamlit run streamlit_app.py` for the UI demo
4. Run `uvicorn api:app --reload` and open `/docs` for the API demo

## What this project does

The agent:
- asks the user for business information
- scrapes readable text from the homepage plus a few important internal pages
- extracts basic SEO signals like title tags, meta descriptions, headings, and image alt-text gaps
- calculates simple audit scores for SEO, UX, conversion, and automation
- sends the business data, website content, SEO metadata, and score context to an OpenAI-compatible LLM API
- generates a structured audit report
- saves Markdown, JSON, and PDF versions of the audit
- now renders a more client-ready PDF with a styled cover section and score chart

The generated audit includes:
- Executive Summary
- Website First Impression
- Lead Capture Problems
- SEO Issues
- Customer Journey Issues
- AI Automation Opportunities
- Suggested Service Package
- Estimated Business Impact
- Proposal Draft

## Why it matters

Many small businesses have websites that look acceptable on the surface but still lose leads because of weak conversion paths, poor follow-up systems, unclear messaging, or missing automation.

This project demonstrates how an AI agent can turn raw website content into a practical business audit that could help:
- consultants identify opportunities faster
- agencies create faster prospecting workflows
- small business owners understand missed revenue opportunities
- AI engineers build agentic tools that connect scraping, SEO extraction, analysis, and report generation

## Tech stack used

- Python
- OpenAI API or compatible LLM API
- requests
- BeautifulSoup
- Streamlit
- FastAPI
- Markdown output
- JSON
- PDF export with ReportLab
- unittest for basic test coverage

## Project structure

```text
9-perpetual-business-audit-agent/
├── business_audit_agent.py
├── api.py
├── audit_storage.py
├── streamlit_app.py
├── generate_portfolio_demo_assets.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── tests/
│   └── test_business_audit_agent.py
├── sample_input/
│   └── fake_local_business.json
└── sample_output/
    ├── lakeside_family_dental_audit.md
    ├── lakeside_family_dental_audit.json
    ├── lakeside_family_dental_audit.pdf
    └── portfolio_demo_manifest.json
```

## Setup instructions

### 1. Go into the project folder

```bash
cd /Users/B1GBIZ/9-perpetual-business-audit-agent
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
```

### 3. Activate the virtual environment

```bash
source .venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Create your environment file

```bash
cp .env.example .env
```

### 6. Add your API key to .env

Example:

```env
OPENAI_API_KEY=your_real_api_key_here
OPENAI_MODEL=gpt-4o-mini
OPENAI_BASE_URL=https://api.openai.com/v1
BUSINESS_AUDIT_API_KEY=choose_a_long_random_api_key_here
BUSINESS_AUDIT_RATE_LIMIT_REQUESTS=60
BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS=60
BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR=output/proposals
```

If you are using another OpenAI-compatible provider, update `OPENAI_MODEL` and `OPENAI_BASE_URL` accordingly.

For the FastAPI backend:
- `BUSINESS_AUDIT_API_KEY` protects the audit/history/download endpoints.
- `BUSINESS_AUDIT_RATE_LIMIT_REQUESTS` sets how many protected requests are allowed during the time window.
- `BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS` sets the size of that rate-limit window.
- `BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR` controls where integrated proposal Markdown, JSON, and PDF files are saved.

## How to run the project

### Option 1: Command-line version

```bash
python business_audit_agent.py
```

You will be prompted to enter:
- business name
- website URL
- industry
- location

After the run completes, the agent saves:
- a Markdown report in the `output/` folder
- a JSON export in the `output/` folder with the same timestamped filename
- a PDF version in the `output/` folder with the same timestamped filename

### Option 2: Streamlit web app

```bash
streamlit run streamlit_app.py
```

This opens a simple local web interface where you can:
- enter business details in a form
- generate an audit without using the terminal
- preview the report in the browser
- download the generated Markdown file
- download the JSON export for dashboards or later automation
- download a PDF version for client-style delivery with a styled score summary

### Option 3: FastAPI backend

```bash
uvicorn api:app --reload
```

This starts a local API server.

Useful endpoints:
- `GET /health`
- `POST /audit` (protected)
- `POST /audit/proposal` (protected, runs the audit and immediately generates a proposal)
- `POST /audits/{audit_id}/proposal` (protected, generates a proposal from a saved audit)
- `GET /audits?search=Bright&limit=10&offset=0` (protected)
- `GET /audits/{audit_id}` (protected)
- `GET /audits/{audit_id}/markdown` (protected)
- `GET /audits/{audit_id}/json` (protected)
- `GET /audits/{audit_id}/pdf` (protected)

Interactive docs:
- `http://127.0.0.1:8000/docs`

Example request:

```bash
curl -X POST http://127.0.0.1:8000/audit \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $BUSINESS_AUDIT_API_KEY" \
  -d '{
    "business_name": "Lakeside Family Dental",
    "website_url": "https://www.lakesidefamilydental-example.com",
    "industry": "Family Dental Practice",
    "location": "Austin, Texas"
  }'
```

Example history request:

```bash
curl "http://127.0.0.1:8000/audits?search=Dental&limit=5" \
  -H "X-API-Key: $BUSINESS_AUDIT_API_KEY"
```

Example audit + proposal request:

```bash
curl -X POST http://127.0.0.1:8000/audit/proposal \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $BUSINESS_AUDIT_API_KEY" \
  -d '{
    "business_name": "Lakeside Family Dental",
    "website_url": "https://www.lakesidefamilydental-example.com",
    "industry": "Family Dental Practice",
    "location": "Austin, Texas",
    "service_offerings": [
      {
        "name": "Conversion Funnel Optimization",
        "description": "Improve calls-to-action, landing-page flow, and lead capture so more visitors become booked consultations.",
        "outcomes": ["Increase consultation requests"],
        "deliverables": ["CTA and messaging recommendations"],
        "timeline_weeks": 3,
        "recommended": true
      }
    ],
    "pricing_options": [
      {
        "name": "Growth Engagement",
        "price": 1800,
        "billing_type": "monthly",
        "includes": ["Conversion optimization", "Automation setup"],
        "recommended": true
      }
    ]
  }'
```

The API returns:
- generated Markdown report text
- score snapshot
- SEO snapshot
- artifact file references for Markdown, JSON, and PDF outputs
- a persistent `audit_id` for lookup later
- a `created_at` timestamp for audit history
- when you use the integrated proposal endpoints, proposal section data, proposal markdown, and proposal artifact paths

Additional history endpoints:
- `GET /audits` to list saved audit runs
- `GET /audits/{audit_id}` to fetch one saved audit
- `GET /audits/{audit_id}/markdown` to download the saved Markdown artifact
- `GET /audits/{audit_id}/json` to download the saved JSON artifact
- `GET /audits/{audit_id}/pdf` to download the saved PDF artifact

Saved audit history is stored in a simple SQLite database at:
- `data/audit_history.db`

## Example input

```text
Business name: Lakeside Family Dental
Website URL: https://www.lakesidefamilydental-example.com
Industry: Family Dental Practice
Location: Austin, Texas
```

There is also a portfolio sample input file here:

`sample_input/fake_local_business.json`

## Example output

A full sample output is included here:

- `sample_output/lakeside_family_dental_audit.md`
- `sample_output/lakeside_family_dental_audit.json`
- `sample_output/lakeside_family_dental_audit.pdf`
- `sample_output/portfolio_demo_manifest.json`

This sample demonstrates the style and structure of the generated report using a fictional local business.

## Portfolio demo assets

To regenerate the portfolio-ready sample assets, run:

```bash
python generate_portfolio_demo_assets.py
```

This refreshes:
- the sample JSON export
- the sample PDF report
- the portfolio demo manifest

## Suggested GitHub About section

Use these values in the repo About panel:
- Description: AI agent that audits small business websites and generates actionable Markdown, JSON, PDF, and proposal reports.
- Website: leave blank unless you later deploy the Streamlit or FastAPI app
- Topics: python, ai-agent, openai, fastapi, streamlit, web-scraping, beautifulsoup, seo, automation, portfolio-project

## Error handling included

The project currently handles:
- missing business name
- missing website URL
- missing industry
- missing location
- localhost/private-network URL rejection for safer scraping
- DNS-based hostname resolution checks against private-network targets
- invalid redirects to unsafe targets being blocked before fetch completion
- broken website requests
- non-HTML pages being rejected before audit generation
- oversized pages being rejected before audit generation
- websites with no readable text
- failed LLM API requests
- malformed or empty API responses
- skipped internal pages that fail while still using any other pages that were successfully scraped
- missing SEO metadata fields by falling back to empty values instead of crashing
- missing audit history records by returning a clean API 404 response
- API status code mapping for validation errors vs upstream AI/scraping failures
- missing API key headers on protected endpoints
- invalid API keys on protected endpoints
- rate limit enforcement on protected endpoints

## Running tests

```bash
source .venv/bin/activate
PYTHONPATH=. python -m unittest discover -s tests -v
```

## Portfolio value

This project demonstrates:
- Python scripting
- API integration
- web scraping
- stronger URL validation with DNS-aware SSRF reduction
- SEO metadata extraction
- lightweight scoring logic for business audits
- prompt engineering
- structured report generation
- Markdown, JSON, and PDF export
- atomic artifact writing for more reliable outputs
- FastAPI backend development
- typed API responses with pagination/search for audit history
- SQLite audit history persistence
- API key authentication for protected FastAPI endpoints
- in-memory rate limiting for protected FastAPI endpoints
- error handling
- basic automated testing
- Streamlit UI development
- practical AI agent workflow design

## Current limitations

- currently follows only a small number of internal links, not the full website
- SEO checks are still lightweight and do not yet include full technical SEO auditing
- URL safety checks reduce many obvious SSRF cases, but DNS can still change between validation and request time and this project does not implement a full production-grade outbound allow/deny policy
- depends on website text quality and accessibility
- audit quality depends on the chosen language model
- current API protection uses one shared API key and an in-memory rate limiter, so it is better suited to demos and small deployments than horizontally scaled production infrastructure
- currently includes CLI, Streamlit, a FastAPI layer, and SQLite history, but not user accounts, background queues, async job handling, or multi-user isolation

## Future improvements

Planned or possible upgrades:
- replace heuristic scoring with model-assisted or rubric-based scoring
- add screenshots or a short demo GIF for the Streamlit and API flows
- move from one shared API key to per-user auth, stronger secret rotation, and shared/distributed rate limiting
- add background jobs and persistent storage beyond SQLite to the FastAPI layer
- build a richer frontend on top of the API
- add a production-grade outbound allow/deny policy and stronger transport controls for SSRF hardening
- support reusable prompt templates by industry
- generate outreach email drafts from the audit
- add richer SEO checks and local SEO heuristics

## Suggested GitHub description

A Python AI agent that audits small business websites, identifies missed growth opportunities, and generates structured Markdown business reports.

## Suggested resume / portfolio blurb

Built a Python-based AI business audit agent that scrapes website content, analyzes business positioning with an OpenAI-compatible LLM, and generates structured audit reports with conversion, SEO, customer journey, and automation recommendations.

## License

Use this project as a portfolio/demo project unless you choose to add a license file later.
