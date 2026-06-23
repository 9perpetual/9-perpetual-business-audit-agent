import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from audit_storage import get_audit, list_audits, save_audit_record
from business_audit_agent import BusinessAuditError, run_audit_workflow


DATABASE_PATH = Path("data/audit_history.db")
app = FastAPI(title="9 Perpetual Business Audit Agent API", version="0.2.0")


class AuditRequest(BaseModel):
    business_name: str
    website_url: str
    industry: str
    location: str


class AuditArtifacts(BaseModel):
    markdown_path: str
    json_path: str
    pdf_path: str


class AuditResponse(BaseModel):
    audit_id: int
    business_name: str
    report_markdown: str
    scores: dict
    seo_signals: dict
    artifacts: AuditArtifacts


def build_audit_payload(output_path: Path) -> dict:
    report_markdown = Path(output_path).read_text(encoding="utf-8")
    json_path = output_path.with_suffix(".json")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return {
        "business_name": payload["business_info"]["business_name"],
        "business_info": payload["business_info"],
        "report_markdown": report_markdown,
        "scores": payload["scores"],
        "seo_signals": payload["seo_signals"],
        "artifacts": {
            "markdown_path": str(output_path.resolve()),
            "json_path": str(json_path.resolve()),
            "pdf_path": str(output_path.with_suffix(".pdf").resolve()),
        },
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/audit", response_model=AuditResponse)
def create_audit(request: AuditRequest) -> dict:
    try:
        output_path = run_audit_workflow(request.model_dump())
    except BusinessAuditError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    payload = build_audit_payload(output_path)
    audit_id = save_audit_record(DATABASE_PATH, payload)
    return {"audit_id": audit_id, **payload}


@app.get("/audits")
def get_audit_history() -> list[dict]:
    return list_audits(DATABASE_PATH)


@app.get("/audits/{audit_id}")
def get_audit_detail(audit_id: int) -> dict:
    payload = get_audit(DATABASE_PATH, audit_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return payload
