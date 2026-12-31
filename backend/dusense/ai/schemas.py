"""Strict typed WidgetQuerySpec contract (LLM output is always treated as untrusted input)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ChartType = Literal["bar", "line", "area", "pie", "table", "kpi"]
ModelName = Literal["sales_order_lines", "mrp_production"]


class WidgetQuerySpec(BaseModel):
    """Declarative chart/table query specification validated against semantic allow-lists."""

    model_config = ConfigDict(extra="forbid")

    model: ModelName
    title: str = Field(min_length=2, max_length=160)
    chart_type: ChartType = "bar"
    metrics: list[str] = Field(min_length=1, max_length=5)
    dimensions: list[str] = Field(default_factory=list, max_length=3)
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    team_id: int | None = None
    state: str | None = Field(default=None, max_length=32)
    reporting_currency: str | None = Field(default=None, min_length=3, max_length=3)
    limit: int = Field(default=50, ge=1, le=200)
