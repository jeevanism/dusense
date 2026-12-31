"""Governed AI orchestrator: catalog-only prompt -> WidgetQuerySpec -> RLS SQL -> grounded answer."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from pydantic import ValidationError

from dusense.ai.providers import LLMProvider
from dusense.ai.schemas import WidgetQuerySpec
from dusense.api.v1.serializers import rows_to_dicts
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.semantic.compiler import compile_semantic_query
from dusense.semantic.mrp_compiler import compile_mrp_semantic_query
from dusense.semantic.validator import (
    SemanticQuerySpec,
    list_permitted_catalog,
)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def build_system_prompt(principal: Principal) -> str:
    """Build a strict system prompt containing ONLY the user's permitted semantic catalog."""
    catalogs = []
    for model_name in ("sales_order_lines", "mrp_production"):
        cat = list_permitted_catalog(principal, model_name)
        if cat["permitted"]:
            catalogs.append(cat)

    permitted_models = " | ".join(f'"{c["model"]}"' for c in catalogs) or '"none"'
    return (
        "You are DuSense AI, a governed BI query translator for Odoo 20 Community Edition.\n"
        "You NEVER write SQL, markdown, or prose. Return ONLY a single JSON object matching:\n"
        "{\n"
        f'  "model": {permitted_models},\n'
        '  "title": "<short clear title>",\n'
        '  "chart_type": "bar" | "line" | "area" | "pie" | "table" | "kpi",\n'
        '  "metrics": ["<metric_id>"],\n'
        '  "dimensions": ["<dim_id>"],\n'
        '  "date_from": "YYYY-MM-DD" | null,\n'
        '  "date_to": "YYYY-MM-DD" | null,\n'
        '  "company_id": integer | null,\n'
        '  "team_id": integer | null,\n'
        '  "state": string | null,\n'
        '  "reporting_currency": "GBP"|"EUR"|"USD"|null,\n'
        '  "limit": 1..200\n'
        "}\n"
        "Only use model IDs, metric IDs, and dimension IDs from this permitted catalog:\n"
        f"{json.dumps(catalogs, indent=2)}"
    )


def parse_widget_spec(raw_text: str) -> WidgetQuerySpec:
    """Parse untrusted LLM output strictly into WidgetQuerySpec (rejects extra keys/SQL)."""
    cleaned = raw_text.strip()
    fence = _JSON_FENCE_RE.search(cleaned)
    if fence:
        cleaned = fence.group(1)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object.")
    try:
        return WidgetQuerySpec.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Invalid WidgetQuerySpec from LLM: {exc}") from exc


def execute_widget_spec(
    spec: WidgetQuerySpec,
    principal: Principal,
    engine: DuckDBQueryEngine,
    reporting_currency_override: str | None = None,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    """Compile & execute a WidgetQuerySpec with the requesting user's OWN RBAC/RLS."""
    currency = reporting_currency_override or spec.reporting_currency
    qspec = SemanticQuerySpec(
        model=spec.model,
        metrics=spec.metrics,
        dimensions=spec.dimensions,
        date_from=spec.date_from,
        date_to=spec.date_to,
        company_id=spec.company_id,
        team_id=spec.team_id,
        order_state=spec.state,
        reporting_currency=currency,
        limit=spec.limit,
    )
    compiled = (
        compile_semantic_query(qspec, principal)
        if spec.model == "sales_order_lines"
        else compile_mrp_semantic_query(qspec, principal)
    )
    t0 = time.perf_counter()
    snap_id, cols, rows = engine.execute(compiled.sql, compiled.params, snapshot_id=snapshot_id)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    records = rows_to_dicts(cols, rows)

    return {
        "snapshot_id": snap_id,
        "execution_ms": elapsed_ms,
        "reporting_currency": currency.upper() if currency else "COMPANY_NATIVE",
        "compiled_sql": " ".join(compiled.sql.split()),
        "columns": cols,
        "rows": records,
    }


def build_grounded_summary(spec: WidgetQuerySpec, result: dict[str, Any]) -> str:
    """Deterministic explanation grounded strictly in returned query rows (no LLM hallucination)."""
    rows = result["rows"]
    if not rows:
        return (
            f"No rows matched '{spec.title}' within your permitted company/team scope "
            f"(snapshot {result['snapshot_id']})."
        )
    cur = result["reporting_currency"]
    primary_metric = spec.metrics[0]
    if not spec.dimensions:
        val = rows[0].get(primary_metric)
        return (
            f"{spec.title}: {primary_metric} = {val} "
            f"({cur}, snapshot {result['snapshot_id']}, {result['execution_ms']} ms)."
        )
    dim = spec.dimensions[0]
    top_row = max(rows, key=lambda r: float(r.get(primary_metric) or 0))
    return (
        f"Returned {len(rows)} row(s) for '{spec.title}' grouped by {dim} "
        f"({cur}, {result['execution_ms']} ms). Top {dim}: {top_row.get(dim)} "
        f"({primary_metric} = {top_row.get(primary_metric)})."
    )


def run_ai_query(
    prompt: str,
    principal: Principal,
    provider: LLMProvider,
    engine: DuckDBQueryEngine,
    reporting_currency_override: str | None = None,
) -> dict[str, Any]:
    sys_prompt = build_system_prompt(principal)
    raw_json = provider.generate_json(sys_prompt, prompt)
    spec = parse_widget_spec(raw_json)
    result = execute_widget_spec(
        spec,
        principal,
        engine,
        reporting_currency_override=reporting_currency_override,
    )
    summary = build_grounded_summary(spec, result)
    return {
        "summary": summary,
        "provider": provider.status_dict(),
        "spec": spec.model_dump(mode="json"),
        **result,
    }
