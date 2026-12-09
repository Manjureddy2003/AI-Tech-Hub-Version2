from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from backend.app.core.config import get_settings
from backend.app.models.resume import GeneratedResumeResponse, ParsedResumeResponse, ResumeRequest, ResumeTemplatesResponse
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.ats_verifier import verify_ats_pdf
from backend.app.services.file_store import EphemeralFileStore
from backend.app.services.latex_resume_renderer import LatexResumeRenderer, TemplateNotReadyError
from backend.app.services.resume_builder import ResumeGenerationService
from backend.app.services.resume_parser import HybridResumeParser
from backend.app.services.resume_template_registry import ResumeTemplateRegistry

router = APIRouter(tags=["resume-builder"])
public_router = APIRouter(tags=["resume-builder"])
settings = get_settings()
resume_service = ResumeGenerationService(settings)
resume_parser = HybridResumeParser(settings)
file_store = EphemeralFileStore(ttl_seconds=settings.download_ttl_seconds)


@public_router.get("/resumes/templates", response_model=ResumeTemplatesResponse)
def list_resume_templates() -> ResumeTemplatesResponse:
    registry = ResumeTemplateRegistry(settings)
    return ResumeTemplatesResponse(
        templates=registry.get_resume_templates(),
        recommended_template_id=registry.recommend_template(None),
    )


@router.post("/resumes/generate", response_model=GeneratedResumeResponse)
def generate_resume(payload: ResumeRequest, _: AuthenticatedUser = Depends(get_current_user)) -> GeneratedResumeResponse:
    registry = ResumeTemplateRegistry(settings)
    template_meta = registry.get_resume_template(payload.template_id)
    template_id = str(template_meta.get("id") or "classic-ats")
    template_name = str(template_meta.get("name") or "Classic ATS")
    engine = str(template_meta.get("engine") or "docx").casefold()
    output_format = payload.output_format or "docx_pdf"
    request_id = uuid.uuid4().hex
    warnings: list[str] = []
    template_status = "ready"
    used_ai = False
    pdf_generation_mode = ""
    pdf_url = ""
    docx_url = ""
    pptx_url = ""
    tex_url = ""
    ats_report = None

    def store_file(filename: str, media_type: str, content: bytes) -> str:
        token = file_store.put(filename=filename, media_type=media_type, content=content)
        return f"{settings.api_prefix}/download/{token}"

    def maybe_verify(pdf_bytes: bytes) -> None:
        nonlocal ats_report
        if payload.verify_ats and settings.ats_verification_enabled and pdf_bytes:
            ats_report = verify_ats_pdf(pdf_bytes, payload, settings.ats_min_score)

    def generate_docx_with_template() -> None:
        nonlocal used_ai, pdf_generation_mode, pdf_url, docx_url, pptx_url, template_status
        docx_template_path, status, reason = registry.resolve_docx_template_path(template_meta if engine == "docx" else registry.get_resume_template("classic-ats"))
        template_status = status
        if reason:
            warnings.append(reason)
        artifacts = resume_service.generate_docx(payload, docx_template_path)
        used_ai = used_ai or artifacts.used_ai
        pdf_generation_mode = artifacts.pdf_generation_mode
        pdf_url = store_file(f"{artifacts.filename_stem}.pdf", "application/pdf", artifacts.pdf_bytes)
        docx_url = store_file(
            f"{artifacts.filename_stem}.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            artifacts.docx_bytes,
        )
        pptx_url = store_file(
            f"{artifacts.filename_stem}.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            artifacts.pptx_bytes,
        )
        maybe_verify(artifacts.pdf_bytes)

    def generate_latex_with_template(required: bool) -> None:
        nonlocal used_ai, pdf_generation_mode, pdf_url, tex_url, template_status
        readiness = registry.template_is_ready(template_meta)
        if not readiness.get("is_ready"):
            template_status = str(readiness.get("status") or "not_ready")
            message = "This LaTeX template is not ready yet. Paste template code into main.tex.j2."
            if readiness.get("reason"):
                message = str(readiness["reason"])
            if required:
                raise HTTPException(status_code=400, detail=message)
            warnings.append(message)
            return

        try:
            optimized, optimized_with_ai, filename_stem = resume_service.prepare_resume(payload)
            renderer = LatexResumeRenderer(settings, registry.templates_root)
            result = renderer.render(template_meta, payload, optimized)
        except TemplateNotReadyError as exc:
            template_status = "not_ready"
            if required:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            warnings.append(str(exc))
            return

        used_ai = used_ai or optimized_with_ai
        pdf_generation_mode = "latex"
        template_status = "ready"
        pdf_url = store_file(f"{filename_stem}.pdf", "application/pdf", result.pdf_bytes)
        tex_url = store_file(f"{filename_stem}.tex", "text/plain", result.tex_bytes)
        maybe_verify(result.pdf_bytes)

    if output_format == "both":
        generate_docx_with_template()
        if engine == "latex":
            generate_latex_with_template(required=False)
    elif output_format == "latex_pdf" and engine != "latex":
        raise HTTPException(status_code=400, detail="Choose a LaTeX template before requesting LaTeX PDF output.")
    elif engine == "latex" or output_format == "latex_pdf":
        generate_latex_with_template(required=True)
    else:
        generate_docx_with_template()

    return GeneratedResumeResponse(
        request_id=request_id,
        used_ai=used_ai,
        pdf_generation_mode=pdf_generation_mode,
        expires_in_seconds=settings.download_ttl_seconds,
        pdf_url=pdf_url,
        docx_url=docx_url,
        pptx_url=pptx_url,
        tex_url=tex_url,
        ats_report=ats_report,
        selected_template_id=template_id,
        selected_template_name=template_name,
        output_format=output_format,
        warnings=warnings,
        template_status=template_status,
    )


@router.post("/resumes/parse", response_model=ParsedResumeResponse)
async def parse_existing_resume(
    file: UploadFile = File(...),
    _: AuthenticatedUser = Depends(get_current_user),
) -> ParsedResumeResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please choose a resume file to upload.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    try:
        parsed_resume, used_ai, warnings = resume_parser.parse(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive API path
        raise HTTPException(status_code=500, detail="Resume parsing failed. Please try another file.") from exc

    return ParsedResumeResponse(
        used_ai=used_ai,
        source_type=file.content_type or "application/octet-stream",
        filename=file.filename,
        parsed_resume=parsed_resume,
        warnings=warnings,
    )


@public_router.get("/download/{token}")
def download_generated_file(token: str) -> Response:
    item = file_store.pop(token)
    if item is None:
        raise HTTPException(status_code=404, detail="File not found or expired. Generate the resume again.")

    headers = {"Content-Disposition": f'attachment; filename="{item.filename}"'}
    return Response(content=item.content, media_type=item.media_type, headers=headers)
