"""Semantic model loader and strict allow-list + RBAC validator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from dusense.core.security import Principal

MODELS_DIR = Path(__file__).parent / "models"


class SemanticValidationError(ValueError):
    """Raised when a query spec violates semantic allow-lists or permissions."""


class SemanticPermissionError(PermissionError):
    """Raised when a principal lacks permission for a requested model or metric."""


@dataclass(frozen=True)
class SemanticQuerySpec:
    model: str
    metrics: list[str]
    dimensions: list[str] = field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    team_id: int | None = None
    order_state: str | None = None
    reporting_currency: str | None = None
    limit: int = 500


MODEL_FILES: dict[str, str] = {
    "sales_order_lines": "sales.yaml",
    "mrp_production": "manufacturing.yaml",
}


@lru_cache(maxsize=8)
def load_semantic_model(model_name: str = "sales_order_lines") -> dict[str, Any]:
    filename = MODEL_FILES.get(model_name)
    if not filename:
        raise SemanticValidationError(f"Unknown semantic model: {model_name}")
    path = MODELS_DIR / filename
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data["model"] != model_name:
        raise SemanticValidationError(f"Unknown semantic model: {model_name}")
    return data


def list_permitted_catalog(
    principal: Principal, model_name: str = "sales_order_lines"
) -> dict[str, Any]:
    """Return ONLY metrics and dimensions the requesting principal may access."""
    model = load_semantic_model(model_name)
    if not principal.has_permission(model["required_permission"]):
        return {"model": model_name, "permitted": False, "metrics": {}, "dimensions": {}}

    metrics = {
        mid: {
            "label": m["label"],
            "description": m["description"],
            "format": m["format"],
            "owner": m["owner"],
            "version": m["version"],
            "grain": m["grain"],
            "allowed_dimensions": m["allowed_dimensions"],
        }
        for mid, m in model["metrics"].items()
        if principal.has_permission(m["required_permission"])
    }
    dimensions = {
        did: {"label": d["label"], "type": d["type"]} for did, d in model["dimensions"].items()
    }
    return {
        "model": model["model"],
        "version": model["version"],
        "description": model["description"],
        "permitted": True,
        "metrics": metrics,
        "dimensions": dimensions,
    }


def validate_query_spec(spec: SemanticQuerySpec, principal: Principal) -> dict[str, Any]:
    model = load_semantic_model(spec.model)
    if not principal.has_permission(model["required_permission"]):
        raise SemanticPermissionError(f"Missing permission: {model['required_permission']}")

    if not spec.metrics:
        raise SemanticValidationError("At least one metric is required.")
    if spec.limit < 1 or spec.limit > 5_000:
        raise SemanticValidationError("Limit must be between 1 and 5000.")

    for dim in spec.dimensions:
        if dim not in model["dimensions"]:
            raise SemanticValidationError(f"Unknown dimension: {dim}")

    for mid in spec.metrics:
        if mid not in model["metrics"]:
            raise SemanticValidationError(f"Unknown metric: {mid}")
        mdef = model["metrics"][mid]
        if not principal.has_permission(mdef["required_permission"]):
            raise SemanticPermissionError(
                f"Missing permission '{mdef['required_permission']}' for metric '{mid}'"
            )
        disallowed = [d for d in spec.dimensions if d not in mdef["allowed_dimensions"]]
        if disallowed:
            raise SemanticValidationError(
                f"Dimension(s) {disallowed} not allowed for metric '{mid}'"
            )

    return model
