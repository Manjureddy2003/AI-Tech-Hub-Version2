from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from backend.app.services.legal_terms import build_terms_pdf, terms_payload

router = APIRouter(tags=["legal"])


@router.get("/legal/terms")
def get_terms() -> dict:
    return terms_payload()


@router.get("/legal/terms.pdf")
def download_terms_pdf() -> StreamingResponse:
    return StreamingResponse(
        BytesIO(build_terms_pdf()),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="AI_Tech_Hub_Terms_and_Conditions.pdf"'},
    )
