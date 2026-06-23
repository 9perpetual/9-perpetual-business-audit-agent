import json
import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import business_audit_agent as agent
from audit_storage import get_audit, list_audits, save_audit_record
from business_audit_agent import (
    ArtifactExportError,
    AuditGenerationError,
    ConfigurationError,
    InputValidationError,
    WebsiteScrapeError,
    run_audit_workflow,
)
from proposal_integration import generate_proposal_from_audit_payload


DATABASE_PATH = Path("data/audit_history.db")
PROJECT_ROOT = Path.cwd().resolve()
SAMPLE_OUTPUT_DIR = (PROJECT_ROOT / "sample_output").resolve()
DEFAULT_RATE_LIMIT_REQUESTS = 60
DEFAULT_RATE_LIMIT_WINDOW_SECONDS = 60
API_KEY_HEADER_NAME = "X-API-Key"
RATE_LIMIT_STORAGE: dict[str, list[float]] = {}
app = FastAPI(title="9 Perpetual Business Audit Agent API", version="0.5.0")


class AuditRequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=120)
    website_url: str = Field(min_length=1, max_length=300)
    industry: str = Field(min_length=1, max_length=120)
    location: str = Field(min_length=1, max_length=120)


class ProposalServiceOfferingInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=10, max_length=500)
    outcomes: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    timeline_weeks: int | None = Field(default=None, ge=1, le=52)
    recommended: bool = False


class ProposalPricingOptionInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    price: float = Field(gt=0)
    billing_type: str = Field(pattern="^(one_time|monthly)$")
    includes: list[str] = Field(default_factory=list)
    recommended: bool = False


class AuditProposalRequest(AuditRequest):
    service_offerings: list[ProposalServiceOfferingInput] = Field(min_length=1)
    pricing_options: list[ProposalPricingOptionInput] = Field(min_length=1)


class ProposalFromAuditRequest(BaseModel):
    service_offerings: list[ProposalServiceOfferingInput] = Field(min_length=1)
    pricing_options: list[ProposalPricingOptionInput] = Field(min_length=1)


class ScoreSnapshot(BaseModel):
    seo: int
    ux: int
    conversion: int
    automation: int
    overall_score: int


class SeoSignalsSnapshot(BaseModel):
    homepage_title: str = ""
    homepage_meta_description: str = ""
    homepage_h1: str = ""
    sample_h2_headings: list[str] = Field(default_factory=list)
    total_images: int = 0
    images_without_alt: int = 0
    pages_scanned: int = 0


class AuditArtifacts(BaseModel):
    markdown_file: str
    json_file: str
    pdf_file: str


class ProposalArtifactsResponse(BaseModel):
    markdown_path: str
    pdf_path: str
    json_path: str


class AuditResponse(BaseModel):
    audit_id: int
    created_at: str
    business_name: str
    report_markdown: str
    scores: ScoreSnapshot
    seo_signals: SeoSignalsSnapshot
    artifacts: AuditArtifacts


class AuditWithProposalResponse(AuditResponse):
    proposal: dict
    proposal_markdown: str
    proposal_artifacts: ProposalArtifactsResponse


class ProposalForAuditResponse(BaseModel):
    audit_id: int
    business_name: str
    proposal: dict
    proposal_markdown: str
    proposal_artifacts: ProposalArtifactsResponse


class AuditHistoryItem(BaseModel):
    audit_id: int
    created_at: str
    business_name: str
    industry: str
    location: str
    overall_score: int


class AuditDetailResponse(AuditResponse):
    industry: str
    location: str
    overall_score: int
    business_info: dict


def _artifact_reference(path: Path) -> str:
    return str(Path(path.parent.name) / path.name)


def get_configured_api_key() -> str:
    api_key = os.getenv("BUSINESS_AUDIT_API_KEY", "").strip()
    if not api_key:
        raise ConfigurationError("Missing BUSINESS_AUDIT_API_KEY environment variable.")
    return api_key


def get_rate_limit_requests() -> int:
    raw_value = os.getenv("BUSINESS_AUDIT_RATE_LIMIT_REQUESTS", str(DEFAULT_RATE_LIMIT_REQUESTS)).strip()
    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError("BUSINESS_AUDIT_RATE_LIMIT_REQUESTS must be an integer.") from exc
    if parsed < 1:
        raise ConfigurationError("BUSINESS_AUDIT_RATE_LIMIT_REQUESTS must be greater than 0.")
    return parsed


def get_rate_limit_window_seconds() -> int:
    raw_value = os.getenv("BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS", str(DEFAULT_RATE_LIMIT_WINDOW_SECONDS)).strip()
    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError("BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS must be an integer.") from exc
    if parsed < 1:
        raise ConfigurationError("BUSINESS_AUDIT_RATE_LIMIT_WINDOW_SECONDS must be greater than 0.")
    return parsed


def verify_api_key(x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER_NAME)) -> str:
    expected_api_key = get_configured_api_key()
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing API key.")
    if x_api_key != expected_api_key:
        raise HTTPException(status_code=403, detail="Invalid API key.")
    return x_api_key


def enforce_rate_limit(request: Request, api_key: str = Depends(verify_api_key)) -> str:
    limit = get_rate_limit_requests()
    window_seconds = get_rate_limit_window_seconds()
    now = time.time()
    client_host = request.client.host if request.client and request.client.host else "unknown"
    identity = api_key or client_host
    recent_requests = RATE_LIMIT_STORAGE.get(identity, [])
    recent_requests = [timestamp for timestamp in recent_requests if now - timestamp < window_seconds]

    if len(recent_requests) >= limit:
        RATE_LIMIT_STORAGE[identity] = recent_requests
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again later.")

    recent_requests.append(now)
    RATE_LIMIT_STORAGE[identity] = recent_requests
    return api_key


def build_audit_payload(output_path: Path) -> dict:
    try:
        report_markdown = output_path.read_text(encoding="utf-8")
        json_path = output_path.with_suffix(".json")
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        business_info = payload["business_info"]
        business_name = business_info["business_name"]
        industry = business_info["industry"]
        location = business_info["location"]
        scores = payload["scores"]
        overall_score = scores["overall_score"]
        seo_signals = payload["seo_signals"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ArtifactExportError("Generated audit artifacts could not be reloaded safely.") from exc

    return {
        "business_name": business_name,
        "industry": industry,
        "location": location,
        "business_info": business_info,
        "overall_score": overall_score,
        "report_markdown": report_markdown,
        "scores": scores,
        "seo_signals": seo_signals,
        "artifacts": {
            "markdown_file": _artifact_reference(output_path),
            "json_file": _artifact_reference(json_path),
            "pdf_file": _artifact_reference(output_path.with_suffix(".pdf")),
        },
    }


def resolve_artifact_path(artifact_reference: str) -> Path:
    artifact_path = Path(artifact_reference)
    if artifact_path.is_absolute():
        raise HTTPException(status_code=404, detail="Requested artifact file was not found on disk.")

    allowed_artifact_dirs = {agent.OUTPUT_DIR.resolve(), SAMPLE_OUTPUT_DIR}
    candidate_paths = [(PROJECT_ROOT / artifact_path).resolve()]
    if artifact_path.parts:
        candidate_paths.append((agent.OUTPUT_DIR.resolve() / artifact_path.name).resolve())

    for resolved_path in candidate_paths:
        if not any(resolved_path == allowed_dir or allowed_dir in resolved_path.parents for allowed_dir in allowed_artifact_dirs):
            continue
        if resolved_path.is_file():
            return resolved_path

    raise HTTPException(status_code=404, detail="Requested artifact file was not found on disk.")


def build_artifact_download_response(audit_id: int, artifact_key: str, media_type: str) -> FileResponse:
    payload = get_audit(DATABASE_PATH, audit_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Audit not found.")

    artifact_reference = payload.get("artifacts", {}).get(artifact_key, "")
    if not artifact_reference:
        raise HTTPException(status_code=404, detail="Requested artifact file was not found on disk.")

    artifact_path = resolve_artifact_path(artifact_reference)
    return FileResponse(path=artifact_path, media_type=media_type, filename=artifact_path.name)


def run_and_save_audit(request_payload: dict) -> tuple[dict, dict]:
    output_path = run_audit_workflow(request_payload)
    audit_payload = build_audit_payload(output_path)
    saved_record = save_audit_record(DATABASE_PATH, audit_payload)
    return saved_record, audit_payload


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/audit", response_model=AuditResponse, dependencies=[Depends(enforce_rate_limit)])
def create_audit(request: AuditRequest) -> dict:
    try:
        saved_record, payload = run_and_save_audit(request.model_dump())
    except InputValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (WebsiteScrapeError, AuditGenerationError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ConfigurationError, ArtifactExportError, OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {**saved_record, **payload}


@app.post("/audit/proposal", response_model=AuditWithProposalResponse, dependencies=[Depends(enforce_rate_limit)])
def create_audit_with_proposal(request: AuditProposalRequest) -> dict:
    try:
        audit_request_payload = request.model_dump(exclude={"service_offerings", "pricing_options"})
        saved_record, audit_payload = run_and_save_audit(audit_request_payload)
        proposal_payload = generate_proposal_from_audit_payload(
            audit_payload,
            service_offerings=request.model_dump()["service_offerings"],
            pricing_options=request.model_dump()["pricing_options"],
        )
    except InputValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (WebsiteScrapeError, AuditGenerationError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ConfigurationError, ArtifactExportError, OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        **saved_record,
        **audit_payload,
        "proposal": proposal_payload["proposal"],
        "proposal_markdown": proposal_payload["markdown"],
        "proposal_artifacts": proposal_payload["artifacts"],
    }


@app.post("/audits/{audit_id}/proposal", response_model=ProposalForAuditResponse, dependencies=[Depends(enforce_rate_limit)])
def create_proposal_for_existing_audit(audit_id: int, request: ProposalFromAuditRequest) -> dict:
    audit_payload = get_audit(DATABASE_PATH, audit_id)
    if audit_payload is None:
        raise HTTPException(status_code=404, detail="Audit not found.")

    try:
        proposal_payload = generate_proposal_from_audit_payload(
            audit_payload,
            service_offerings=request.model_dump()["service_offerings"],
            pricing_options=request.model_dump()["pricing_options"],
        )
    except InputValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ConfigurationError, ArtifactExportError, OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "audit_id": audit_id,
        "business_name": audit_payload["business_name"],
        "proposal": proposal_payload["proposal"],
        "proposal_markdown": proposal_payload["markdown"],
        "proposal_artifacts": proposal_payload["artifacts"],
    }


@app.get("/audits", response_model=list[AuditHistoryItem], dependencies=[Depends(enforce_rate_limit)])
def get_audit_history(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    return list_audits(DATABASE_PATH, search=search, limit=limit, offset=offset)


@app.get("/audits/{audit_id}", response_model=AuditDetailResponse, dependencies=[Depends(enforce_rate_limit)])
def get_audit_detail(audit_id: int) -> dict:
    payload = get_audit(DATABASE_PATH, audit_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return payload


@app.get("/audits/{audit_id}/markdown", dependencies=[Depends(enforce_rate_limit)])
def download_audit_markdown(audit_id: int) -> FileResponse:
    return build_artifact_download_response(audit_id, "markdown_file", "text/markdown; charset=utf-8")


@app.get("/audits/{audit_id}/json", dependencies=[Depends(enforce_rate_limit)])
def download_audit_json(audit_id: int) -> FileResponse:
    return build_artifact_download_response(audit_id, "json_file", "application/json")


@app.get("/audits/{audit_id}/pdf", dependencies=[Depends(enforce_rate_limit)])
def download_audit_pdf(audit_id: int) -> FileResponse:
    return build_artifact_download_response(audit_id, "pdf_file", "application/pdf")
