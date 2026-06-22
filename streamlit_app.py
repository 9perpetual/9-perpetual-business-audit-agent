from pathlib import Path

import streamlit as st

from business_audit_agent import BusinessAuditError, load_env_file, run_audit_workflow


SAMPLE_OUTPUT_PATH = Path("sample_output/lakeside_family_dental_audit.md")


def read_file_if_exists(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def main() -> None:
    load_env_file()

    st.set_page_config(page_title="9 Perpetual Business Audit Agent", layout="wide")
    st.title("9 Perpetual Business Audit Agent")
    st.caption("Generate structured small-business audit reports from website content.")

    with st.sidebar:
        st.header("About")
        st.write(
            "This Streamlit frontend wraps the Python audit workflow so you can demo the project "
            "without using the command line."
        )
        st.write("Required environment variables:")
        st.code("OPENAI_API_KEY\nOPENAI_MODEL\nOPENAI_BASE_URL", language="bash")

    left_col, right_col = st.columns([1, 1])

    with left_col:
        st.subheader("Business input")
        with st.form("audit_form"):
            business_name = st.text_input("Business name", placeholder="Lakeside Family Dental")
            website_url = st.text_input("Website URL", placeholder="https://example.com")
            industry = st.text_input("Industry", placeholder="Family Dental Practice")
            location = st.text_input("Location", placeholder="Austin, Texas")
            submitted = st.form_submit_button("Generate audit")

        if submitted:
            business_info = {
                "business_name": business_name,
                "website_url": website_url,
                "industry": industry,
                "location": location,
            }

            try:
                with st.spinner("Scraping website and generating audit report..."):
                    output_path = run_audit_workflow(business_info)
                    report_text = read_file_if_exists(output_path)
                    json_text = read_file_if_exists(output_path.with_suffix(".json"))
                    pdf_bytes = output_path.with_suffix(".pdf").read_bytes() if output_path.with_suffix(".pdf").exists() else b""

                st.success(
                    "Audit complete. "
                    f"Markdown saved to: {output_path.resolve()} | "
                    f"JSON saved to: {output_path.with_suffix('.json').resolve()} | "
                    f"PDF saved to: {output_path.with_suffix('.pdf').resolve()}"
                )
                st.download_button(
                    label="Download Markdown report",
                    data=report_text,
                    file_name=output_path.name,
                    mime="text/markdown",
                )
                if json_text:
                    st.download_button(
                        label="Download JSON export",
                        data=json_text,
                        file_name=output_path.with_suffix(".json").name,
                        mime="application/json",
                    )
                if pdf_bytes:
                    st.download_button(
                        label="Download PDF report",
                        data=pdf_bytes,
                        file_name=output_path.with_suffix(".pdf").name,
                        mime="application/pdf",
                    )
                st.session_state["latest_report"] = report_text
            except BusinessAuditError as exc:
                st.error(str(exc))

    with right_col:
        st.subheader("Report preview")
        latest_report = st.session_state.get("latest_report", "")
        if latest_report:
            st.markdown(latest_report)
        else:
            sample_report = read_file_if_exists(SAMPLE_OUTPUT_PATH)
            if sample_report:
                st.info("No live report generated yet. Showing the portfolio sample output.")
                st.markdown(sample_report)
            else:
                st.write("Generate an audit to preview it here.")


if __name__ == "__main__":
    main()
