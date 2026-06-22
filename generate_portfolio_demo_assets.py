from pathlib import Path

from business_audit_agent import generate_portfolio_demo_assets


PROJECT_ROOT = Path(__file__).resolve().parent
SAMPLE_INPUT_PATH = PROJECT_ROOT / "sample_input" / "fake_local_business.json"
SAMPLE_MARKDOWN_PATH = PROJECT_ROOT / "sample_output" / "lakeside_family_dental_audit.md"
OUTPUT_DIR = PROJECT_ROOT / "sample_output"


def main() -> int:
    assets = generate_portfolio_demo_assets(SAMPLE_INPUT_PATH, SAMPLE_MARKDOWN_PATH, OUTPUT_DIR)
    print("Portfolio demo assets generated:")
    print(f"- Markdown: {assets['markdown_path']}")
    print(f"- JSON: {assets['json_path']}")
    print(f"- PDF: {assets['pdf_path']}")
    print(f"- Manifest: {assets['manifest_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
