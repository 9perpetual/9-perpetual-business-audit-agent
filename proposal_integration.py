import sys
from pathlib import Path

from business_audit_agent import ArtifactExportError, ConfigurationError, InputValidationError


PROJECT_ROOT = Path(__file__).resolve().parent
PROPOSAL_PROJECT_DIR = (PROJECT_ROOT.parent / "10-ai-proposal-generator").resolve()
DEFAULT_PROPOSAL_OUTPUT_DIR = (PROJECT_ROOT / "output" / "proposals").resolve()


def get_proposal_output_dir() -> Path:
    import os

    raw_value = os.getenv("BUSINESS_AUDIT_PROPOSAL_OUTPUT_DIR", "").strip()
    if not raw_value:
        return DEFAULT_PROPOSAL_OUTPUT_DIR

    configured_path = Path(raw_value)
    if configured_path.is_absolute():
        return configured_path.resolve()
    return (PROJECT_ROOT / configured_path).resolve()


def _ensure_proposal_project_importable() -> None:
    if not PROPOSAL_PROJECT_DIR.exists():
        raise ConfigurationError(
            f"AI Proposal Generator project not found at expected path: {PROPOSAL_PROJECT_DIR}"
        )
    project_dir_str = str(PROPOSAL_PROJECT_DIR)
    if project_dir_str not in sys.path:
        sys.path.insert(0, project_dir_str)


def generate_proposal_from_audit_payload(
    audit_payload: dict,
    service_offerings: list[dict],
    pricing_options: list[dict],
) -> dict:
    _ensure_proposal_project_importable()

    try:
        from proposal_generator.exceptions import ProposalExportError, ProposalValidationError
        from proposal_generator.markdown_renderer import render_markdown
        from proposal_generator.models import ProposalRequest
        from proposal_generator.proposal_service import ProposalGeneratorService
        from proposal_generator.storage import ProposalArtifactService
    except Exception as exc:  # pragma: no cover - defensive import wrapper
        raise ConfigurationError(f"Could not load the AI Proposal Generator project: {exc}") from exc

    proposal_request_payload = {
        "business_name": audit_payload["business_name"],
        "industry": audit_payload["industry"],
        "audit_report": {
            "business_info": audit_payload["business_info"],
            "seo_signals": audit_payload["seo_signals"],
            "scores": audit_payload["scores"],
            "report_markdown": audit_payload["report_markdown"],
        },
        "service_offerings": service_offerings,
        "pricing_options": pricing_options,
    }

    try:
        request = ProposalRequest.model_validate(proposal_request_payload)
        proposal = ProposalGeneratorService().generate(request)
        markdown = render_markdown(request, proposal)
        artifacts = ProposalArtifactService(
            output_dir=get_proposal_output_dir(),
            pdf_author="Business Audit Agent / AI Proposal Generator",
        ).save(request, proposal, markdown)
    except ProposalValidationError as exc:
        raise InputValidationError(str(exc)) from exc
    except ProposalExportError as exc:
        raise ArtifactExportError(str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive workflow wrapper
        raise ArtifactExportError(f"Failed to generate integrated proposal artifacts: {exc}") from exc

    return {
        "proposal": proposal.model_dump(mode="json"),
        "markdown": markdown,
        "artifacts": artifacts.model_dump(mode="json"),
    }
