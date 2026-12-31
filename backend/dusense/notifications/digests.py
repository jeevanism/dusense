"""Digest KPI summary rendering (RLS-scoped) + SMTP email & Slack webhook senders."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from dusense.core.config import Settings
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.semantic.compiler import build_sales_fx_cte
from dusense.semantic.mrp_compiler import build_mrp_fx_cte


def render_digest_summary(
    vertical: str,
    principal: Principal,
    engine: DuckDBQueryEngine,
    reporting_currency: str | None = None,
) -> dict[str, Any]:
    """Compute Sales or MRP KPI summary strictly under the digest owner's RBAC/RLS."""
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise FileNotFoundError("No active analytical snapshot available for digest.")

    if vertical == "sales":
        if not principal.has_permission("sales:read"):
            raise PermissionError("Digest owner lacks sales:read permission.")
        cte, params = build_sales_fx_cte(principal, reporting_currency=reporting_currency)
        _, _, rows = engine.execute(
            f"""
            {cte}
            SELECT
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0),
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END),
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN partner_id END)
            FROM sales_scoped
            """,
            params,
            snapshot_id=snap_id,
        )
        val, orders, custs = rows[0]
        cur = reporting_currency.upper() if reporting_currency else "Company Native"
        text = (
            f"DuSense Sales Digest (Snapshot {snap_id}, {cur})\n"
            f"- Confirmed Order Value: {float(val):,.2f}\n"
            f"- Confirmed Orders: {int(orders):,}\n"
            f"- Active Customers: {int(custs):,}"
        )
        return {"snapshot_id": snap_id, "vertical": "sales", "text": text}

    if vertical == "mrp":
        if not principal.has_permission("mrp:read"):
            raise PermissionError("Digest owner lacks mrp:read permission.")
        cte, params = build_mrp_fx_cte(principal, reporting_currency=reporting_currency)
        _, _, rows = engine.execute(
            f"""
            {cte}
            SELECT
                COUNT(*),
                COALESCE(SUM(qty_produced), 0),
                COALESCE(SUM(scrap_qty), 0),
                COALESCE(SUM(CASE WHEN is_outdated_bom THEN 1 ELSE 0 END), 0)
            FROM mrp_scoped
            """,
            params,
            snapshot_id=snap_id,
        )
        mos, produced, scrap, outdated = rows[0]
        text = (
            f"DuSense Manufacturing Digest (Snapshot {snap_id})\n"
            f"- Manufacturing Orders: {int(mos):,}\n"
            f"- Units Produced: {float(produced):,.2f}\n"
            f"- Scrap Qty: {float(scrap):,.2f}\n"
            f"- Outdated BoM MOs: {int(outdated):,}"
        )
        return {"snapshot_id": snap_id, "vertical": "mrp", "text": text}

    raise ValueError(f"Unsupported digest vertical: {vertical}")


def send_smtp_digest(
    settings: Settings,
    recipient_email: str,
    subject: str,
    body_text: str,
) -> None:
    if not settings.smtp_host:
        raise RuntimeError("DUSENSE_SMTP_HOST is not configured.")
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = recipient_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


def send_slack_digest(webhook_url: str, title: str, body_text: str) -> None:
    if not webhook_url.startswith("https://"):
        raise ValueError("Slack webhook URL must use HTTPS.")
    with httpx.Client(timeout=15.0) as client:
        res = client.post(webhook_url, json={"text": f"*{title}*\n```{body_text}```"})
        res.raise_for_status()


def mask_recipient(channel: str, recipient: str) -> str:
    """Mask Slack webhook URLs in API responses so secrets are never leaked."""
    if channel == "slack" and len(recipient) > 24:
        return f"{recipient[:24]}***"
    return recipient
