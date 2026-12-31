"""Ask DuSense AI endpoints (local-first, governed semantic layer, transparent SQL)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from dusense.ai.orchestrator import run_ai_query
from dusense.ai.providers import (
    LLMDisabledError,
    LLMProvider,
    LLMProviderError,
    build_llm_provider,
)
from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_current_principal, get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.db.system_db import AiChatLog, get_db_session
from dusense.semantic.validator import SemanticPermissionError, SemanticValidationError

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


def get_llm_provider(settings: Annotated[Settings, Depends(get_settings)]) -> LLMProvider:
    return build_llm_provider(settings)


class AiPromptRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=600)
    reporting_currency: str | None = Field(default=None, min_length=3, max_length=3)


@router.get("/status")
def ai_status(
    _: Annotated[Principal, Depends(get_current_principal)],
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> dict[str, object]:
    """Return LLM provider status & privacy mode (never exposes API keys)."""
    return {
        **provider.status_dict(),
        "privacy_notice": (
            "Local AI: prompts stay inside your infrastructure."
            if provider.privacy_mode == "local"
            else "Approved external gateway: avoid typing sensitive PII/names into prompts."
            if provider.privacy_mode == "approved_external"
            else "AI disabled: core dashboards, DataGrids, and exports work normally."
        ),
    }


@router.post("/query")
def ai_query(
    payload: AiPromptRequest,
    principal: Annotated[Principal, Depends(require_permission("ai:use"))],
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    try:
        out = run_ai_query(
            prompt=payload.prompt,
            principal=principal,
            provider=provider,
            engine=engine,
            reporting_currency_override=payload.reporting_currency,
        )
    except LLMDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except SemanticPermissionError as exc:
        session.add(
            AiChatLog(
                user_id=principal.user_id,
                prompt=payload.prompt,
                provider=provider.provider_name,
                model_name=provider.model_name,
                status="forbidden",
            )
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (ValueError, SemanticValidationError) as exc:
        session.add(
            AiChatLog(
                user_id=principal.user_id,
                prompt=payload.prompt,
                provider=provider.provider_name,
                model_name=provider.model_name,
                status="rejected",
            )
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    session.add(
        AiChatLog(
            user_id=principal.user_id,
            prompt=payload.prompt,
            provider=provider.provider_name,
            model_name=provider.model_name,
            spec_json=out["spec"],
            compiled_sql=out["compiled_sql"],
            snapshot_id=out["snapshot_id"],
            execution_ms=int(out["execution_ms"]),
            row_count=len(out["rows"]),
            status="ok",
        )
    )
    session.commit()
    return out
