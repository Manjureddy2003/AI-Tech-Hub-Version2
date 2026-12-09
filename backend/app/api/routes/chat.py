from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.config import Settings, get_settings
from backend.app.models.chat import (
    ChatRequest,
    ChatResponse,
    ConsultantInquirySubmitRequest,
    ConsultantInquirySubmitResponse,
    PreviewChatRequest,
    PreviewChatResponse,
    ProductAgentChatRequest,
    ProductAgentChatResponse,
    SolutionConsultantRequest,
    SolutionConsultantResponse,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.chatbot import CareerChatbotService
from backend.app.services.inquiry_store import InquiryStore, get_inquiry_store

router = APIRouter(tags=["chatbot"])
settings = get_settings()
chatbot_service = CareerChatbotService(settings)


@router.post("/chat", response_model=ChatResponse)
def answer_chat(payload: ChatRequest, _: AuthenticatedUser = Depends(get_current_user)) -> ChatResponse:
    answer, used_ai, in_scope = chatbot_service.answer(payload.message, payload.suppress_status_note)
    return ChatResponse(answer=answer, used_ai=used_ai, in_scope=in_scope)


@router.post("/preview-chat", response_model=PreviewChatResponse)
def answer_preview_chat(
    payload: PreviewChatRequest,
    _: AuthenticatedUser = Depends(get_current_user),
) -> PreviewChatResponse:
    answer, used_ai = chatbot_service.answer_preview_question(
        document_name=payload.document_name,
        document_text=payload.document_text,
        question=payload.question,
    )
    return PreviewChatResponse(answer=answer, used_ai=used_ai)


@router.post("/solution-consultant/chat", response_model=SolutionConsultantResponse)
def answer_solution_consultant(
    payload: SolutionConsultantRequest,
    _: AuthenticatedUser = Depends(get_current_user),
) -> SolutionConsultantResponse:
    answer, used_ai = chatbot_service.answer_solution_consultant(payload.messages)
    return SolutionConsultantResponse(answer=answer, used_ai=used_ai)


@router.post("/solution-consultant/submit", response_model=ConsultantInquirySubmitResponse)
def submit_consultant_inquiry(
    payload: ConsultantInquirySubmitRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> ConsultantInquirySubmitResponse:
    try:
        store: InquiryStore = get_inquiry_store(cfg)
        messages_dicts = [{"role": m.role, "content": m.content} for m in payload.messages]
        inquiry_id = store.save(
            user_id=user.id,
            user_name=user.name,
            user_email=user.email,
            contact_name=payload.contact_name or user.name,
            contact_email=payload.contact_email or user.email,
            contact_phone=payload.contact_phone,
            messages=messages_dicts,
        )
        return ConsultantInquirySubmitResponse(
            success=True,
            message="Your request has been submitted! Our team will get back to you within 24 hours.",
            inquiry_id=inquiry_id,
        )
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception("Inquiry submit failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Submission failed: {exc}")


@router.post("/product-agent/chat", response_model=ProductAgentChatResponse)
def answer_product_agent(
    payload: ProductAgentChatRequest,
    _: AuthenticatedUser = Depends(get_current_user),
) -> ProductAgentChatResponse:
    answer, used_ai = chatbot_service.answer_product_agent(
        product_name=payload.product_name,
        product_overview=payload.product_overview,
        product_features=payload.product_features,
        product_pricing=payload.product_pricing,
        messages=payload.messages,
    )
    return ProductAgentChatResponse(answer=answer, used_ai=used_ai)
