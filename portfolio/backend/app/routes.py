from fastapi import APIRouter
from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .ai import ai_service
from .database import get_db, engine
from .config import settings
from .rag.loader import KNOWLEDGE_DIR
from .rag.service import RAGUnavailable
from .models import ContactMessage
from .schemas import ChatRequest
from .schemas import ChatResponse
from .schemas import ContactCreate
from .schemas import ContactResponse


router = APIRouter(
    prefix="/api"
)


@router.get("/health")
def health():

    return {
        "status": "ok",
        "service": "framework-freefe-api",
        "version": "0.2.0",
    }

@router.get("/ready")
def ready():
    # Local readiness only: no billable provider call from a health probe.
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    if not settings.ai_api_key.strip() or not any(KNOWLEDGE_DIR.glob("*.md")):
        raise HTTPException(status_code=503, detail="AI configuration unavailable")
    return {"status": "ready", "scope": "local_dependencies"}


@router.post(
    "/contact",
    response_model=ContactResponse,
)
def create_contact(
    payload: ContactCreate,
    db: Session = Depends(get_db),
):

    message = ContactMessage(
        name=payload.name,
        email=payload.email,
        message=payload.message,
    )

    db.add(message)

    db.commit()

    db.refresh(message)

    return message


@router.post(
    "/chat",
    response_model=ChatResponse,
)
def chat(
    payload: ChatRequest,
):

    try:
        return ai_service.chat(payload.message)
    except RAGUnavailable as exc:
        raise HTTPException(status_code=503, detail="AI service unavailable") from exc
