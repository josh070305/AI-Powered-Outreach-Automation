"""Database setup and query helpers for the outreach automation tool."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


DB_PATH = Path(__file__).with_name("outreach.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                linkedin_url TEXT,
                email TEXT,
                enriched INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft'
                    CHECK(status IN ('draft', 'approved', 'rejected', 'sent')),
                created_at TEXT NOT NULL,
                sent_at TEXT,
                FOREIGN KEY (lead_id) REFERENCES leads(id)
            )
            """
        )
        ensure_lead_enrichment_columns(conn)
        ensure_email_campaign_columns(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email_id INTEGER NOT NULL,
                event_type TEXT NOT NULL CHECK(event_type IN ('open', 'click', 'reply')),
                timestamp TEXT NOT NULL,
                metadata TEXT,
                FOREIGN KEY (email_id) REFERENCES emails(id)
            )
            """
        )


def ensure_lead_enrichment_columns(conn: sqlite3.Connection) -> None:
    existing_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(leads)").fetchall()
    }
    desired_columns = {
        "enrichment_source": "TEXT",
        "confidence": "INTEGER DEFAULT 0",
        "domain": "TEXT",
        "domain_verified": "INTEGER DEFAULT 0",
        "persona": "TEXT",
        "seniority": "TEXT",
        "outreach_angle": "TEXT",
        "confidence_reason": "TEXT",
        "lead_score": "INTEGER DEFAULT 0",
        "segment": "TEXT",
        "next_action": "TEXT",
        "score_reason": "TEXT",
        "owner": "TEXT DEFAULT 'Default Team'",
        "verification_status": "TEXT DEFAULT 'unchecked'",
        "verification_reason": "TEXT",
    }
    for column, definition in desired_columns.items():
        if column not in existing_columns:
            conn.execute(f"ALTER TABLE leads ADD COLUMN {column} {definition}")


def ensure_email_campaign_columns(conn: sqlite3.Connection) -> None:
    existing_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(emails)").fetchall()
    }
    desired_columns = {
        "sequence_step": "INTEGER DEFAULT 1",
        "send_after_days": "INTEGER DEFAULT 0",
        "ab_variant": "TEXT DEFAULT 'A'",
        "subject_b": "TEXT",
        "owner": "TEXT DEFAULT 'Default Team'",
    }
    for column, definition in desired_columns.items():
        if column not in existing_columns:
            conn.execute(f"ALTER TABLE emails ADD COLUMN {column} {definition}")


def insert_leads_from_df(df: pd.DataFrame, owner: str = "Default Team") -> int:
    required = {"name", "company", "role", "linkedin_url", "email"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")

    records = []
    for _, row in df.fillna("").iterrows():
        records.append(
            (
                str(row["name"]).strip(),
                str(row["company"]).strip(),
                str(row["role"]).strip(),
                str(row["linkedin_url"]).strip(),
                str(row["email"]).strip(),
                1 if str(row["email"]).strip() else 0,
                now_iso(),
                owner,
            )
        )

    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO leads (name, company, role, linkedin_url, email, enriched, created_at, owner)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            records,
        )
    return len(records)


def get_all_leads(owner: str | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if owner:
            rows = conn.execute("SELECT * FROM leads WHERE owner = ? ORDER BY id DESC", (owner,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
    return rows_to_dicts(rows)


def get_unenriched_leads(owner: str | None = None) -> list[dict[str, Any]]:
    owner_clause = "AND owner = ?" if owner else ""
    params: tuple[Any, ...] = (owner,) if owner else ()
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM leads
            WHERE (
                enriched = 0
                OR email IS NULL
                OR TRIM(email) = ''
                OR email = 'not_found'
            )
                {owner_clause}
            ORDER BY id
            """,
            params,
        ).fetchall()
    return rows_to_dicts(rows)


def update_lead_email(lead_id: int, email: str, enriched: bool = True) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE leads SET email = ?, enriched = ? WHERE id = ?",
            (email, int(enriched), lead_id),
        )


def update_lead_enrichment(lead_id: int, result: dict[str, Any]) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE leads
            SET email = ?,
                enriched = 1,
                enrichment_source = ?,
                confidence = ?,
                domain = ?,
                domain_verified = ?,
                persona = ?,
                seniority = ?,
                outreach_angle = ?,
                confidence_reason = ?
            WHERE id = ?
            """,
            (
                str(result.get("email") or "not_found"),
                result.get("source"),
                int(result.get("confidence") or 0),
                result.get("domain"),
                int(bool(result.get("domain_verified"))),
                result.get("persona"),
                result.get("seniority"),
                result.get("outreach_angle"),
                result.get("confidence_reason"),
                lead_id,
            ),
        )


def update_lead_score(lead_id: int, result: dict[str, Any]) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE leads
            SET lead_score = ?,
                segment = ?,
                next_action = ?,
                score_reason = ?
            WHERE id = ?
            """,
            (
                int(result.get("lead_score") or 0),
                result.get("segment"),
                result.get("next_action"),
                result.get("score_reason"),
                lead_id,
            ),
        )


def save_email_draft(
    lead_id: int,
    subject: str,
    body: str,
    sequence_step: int = 1,
    send_after_days: int = 0,
    ab_variant: str = "A",
    subject_b: str | None = None,
    owner: str = "Default Team",
) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO emails (
                lead_id, subject, body, status, created_at,
                sequence_step, send_after_days, ab_variant, subject_b, owner
            )
            VALUES (?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?)
            """,
            (lead_id, subject, body, now_iso(), sequence_step, send_after_days, ab_variant, subject_b, owner),
        )
        return int(cursor.lastrowid)


def update_email_content(email_id: int, subject: str, body: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE emails SET subject = ?, body = ? WHERE id = ?",
            (subject, body, email_id),
        )


def update_email_status(email_id: int, status: str) -> None:
    if status not in {"draft", "approved", "rejected", "sent"}:
        raise ValueError("Invalid email status")

    sent_at = now_iso() if status == "sent" else None
    with get_connection() as conn:
        if sent_at:
            conn.execute(
                "UPDATE emails SET status = ?, sent_at = ? WHERE id = ?",
                (status, sent_at, email_id),
            )
        else:
            conn.execute(
                "UPDATE emails SET status = ? WHERE id = ?",
                (status, email_id),
            )


def log_event(email_id: int, event_type: str, metadata: dict[str, Any] | None = None) -> None:
    if event_type not in {"open", "click", "reply"}:
        raise ValueError("Invalid event type")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO events (email_id, event_type, timestamp, metadata)
            VALUES (?, ?, ?, ?)
            """,
            (email_id, event_type, now_iso(), json.dumps(metadata or {})),
        )


def get_emails_with_leads(status: str | None = None, owner: str | None = None) -> list[dict[str, Any]]:
    query = """
        SELECT
            emails.id AS email_id,
            emails.lead_id,
            emails.subject,
            emails.body,
            emails.status,
            emails.created_at,
            emails.sent_at,
            emails.sequence_step,
            emails.send_after_days,
            emails.ab_variant,
            emails.subject_b,
            leads.name,
            leads.company,
            leads.role,
            leads.linkedin_url,
            leads.email AS to_email
            , leads.lead_score
            , leads.segment
            , leads.persona
            , leads.seniority
            , leads.outreach_angle
        FROM emails
        JOIN leads ON leads.id = emails.lead_id
    """
    clauses = []
    params: list[Any] = []
    if status and status.lower() != "all":
        clauses.append("emails.status = ?")
        params.append(status.lower())
    if owner:
        clauses.append("leads.owner = ?")
        params.append(owner)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY emails.id DESC"

    with get_connection() as conn:
        rows = conn.execute(query, tuple(params)).fetchall()
    return rows_to_dicts(rows)


def get_leads_without_drafts(owner: str | None = None) -> list[dict[str, Any]]:
    owner_clause = "AND leads.owner = ?" if owner else ""
    params: tuple[Any, ...] = (owner,) if owner else ()
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT leads.*
            FROM leads
            LEFT JOIN emails ON emails.lead_id = leads.id
            WHERE emails.id IS NULL
            {owner_clause}
            ORDER BY leads.lead_score DESC, leads.id
            """,
            params,
        ).fetchall()
    return rows_to_dicts(rows)


def get_approved_emails(owner: str | None = None) -> list[dict[str, Any]]:
    return get_emails_with_leads("approved", owner)


def update_lead_verification(lead_id: int, status: str, reason: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE leads SET verification_status = ?, verification_reason = ? WHERE id = ?",
            (status, reason, lead_id),
        )


def get_analytics() -> dict[str, float | int]:
    with get_connection() as conn:
        sent_count = conn.execute(
            "SELECT COUNT(*) FROM emails WHERE status = 'sent'"
        ).fetchone()[0]
        approved_count = conn.execute(
            "SELECT COUNT(*) FROM emails WHERE status = 'approved'"
        ).fetchone()[0]
        rejected_count = conn.execute(
            "SELECT COUNT(*) FROM emails WHERE status = 'rejected'"
        ).fetchone()[0]
        opened_count = conn.execute(
            "SELECT COUNT(DISTINCT email_id) FROM events WHERE event_type = 'open'"
        ).fetchone()[0]
        replied_count = conn.execute(
            "SELECT COUNT(DISTINCT email_id) FROM events WHERE event_type = 'reply'"
        ).fetchone()[0]

    return {
        "sent_count": sent_count,
        "approved_count": approved_count,
        "rejected_count": rejected_count,
        "open_rate": round((opened_count / sent_count) * 100, 2) if sent_count else 0.0,
        "reply_rate": round((replied_count / sent_count) * 100, 2) if sent_count else 0.0,
    }
