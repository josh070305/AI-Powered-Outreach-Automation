"""Analytics and chart data helpers."""

from __future__ import annotations

import pandas as pd

import db


def get_funnel_data() -> pd.DataFrame:
    with db.get_connection() as conn:
        leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        generated = conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
        approved = conn.execute(
            "SELECT COUNT(*) FROM emails WHERE status IN ('approved', 'sent')"
        ).fetchone()[0]
        sent = conn.execute("SELECT COUNT(*) FROM emails WHERE status = 'sent'").fetchone()[0]
        opened = conn.execute(
            "SELECT COUNT(DISTINCT email_id) FROM events WHERE event_type = 'open'"
        ).fetchone()[0]
        replied = conn.execute(
            "SELECT COUNT(DISTINCT email_id) FROM events WHERE event_type = 'reply'"
        ).fetchone()[0]

    return pd.DataFrame(
        {
            "stage": ["Leads", "Emails Generated", "Approved", "Sent", "Opened", "Replied"],
            "count": [leads, generated, approved, sent, opened, replied],
        }
    )


def get_email_performance_table() -> pd.DataFrame:
    emails = db.get_emails_with_leads("sent")
    if not emails:
        return pd.DataFrame(
            columns=["email_id", "name", "company", "to_email", "subject", "opened", "clicked", "replied"]
        )

    with db.get_connection() as conn:
        events = conn.execute("SELECT email_id, event_type FROM events").fetchall()
    event_map: dict[int, set[str]] = {}
    for event in events:
        event_map.setdefault(int(event["email_id"]), set()).add(str(event["event_type"]))

    rows = []
    for email in emails:
        seen = event_map.get(int(email["email_id"]), set())
        rows.append(
            {
                "email_id": email["email_id"],
                "name": email["name"],
                "company": email["company"],
                "to_email": email["to_email"],
                "subject": email["subject"],
                "opened": "open" in seen,
                "clicked": "click" in seen,
                "replied": "reply" in seen,
            }
        )
    return pd.DataFrame(rows)


def compute_rates() -> dict[str, float]:
    table = get_email_performance_table()
    sent = len(table)
    if sent == 0:
        return {"open_rate": 0.0, "click_rate": 0.0, "reply_rate": 0.0}

    return {
        "open_rate": round(float(table["opened"].sum()) / sent * 100, 2),
        "click_rate": round(float(table["clicked"].sum()) / sent * 100, 2),
        "reply_rate": round(float(table["replied"].sum()) / sent * 100, 2),
    }


def get_segment_distribution() -> pd.DataFrame:
    with db.get_connection() as conn:
        rows = conn.execute(
            """
            SELECT COALESCE(segment, 'Unscored') AS segment, COUNT(*) AS count
            FROM leads
            GROUP BY COALESCE(segment, 'Unscored')
            ORDER BY count DESC
            """
        ).fetchall()
    return pd.DataFrame([dict(row) for row in rows], columns=["segment", "count"])


def get_bottleneck_insights() -> list[str]:
    funnel = get_funnel_data()
    counts = dict(zip(funnel["stage"], funnel["count"]))
    insights = []

    leads = counts.get("Leads", 0)
    generated = counts.get("Emails Generated", 0)
    approved = counts.get("Approved", 0)
    sent = counts.get("Sent", 0)
    opened = counts.get("Opened", 0)
    replied = counts.get("Replied", 0)

    if leads and generated / leads < 0.8:
        insights.append("Draft generation is behind lead import. Generate emails for the remaining leads.")
    if generated and approved / generated < 0.6:
        insights.append("Approval is the current review bottleneck. Prioritize Tier 1 and Tier 2 leads.")
    if approved and sent / approved < 0.8:
        insights.append("Approved emails are waiting to send. Check SendGrid configuration or sender approval.")
    if sent and opened / sent < 0.3:
        insights.append("Open rate is low. Test shorter subject lines or a different sender identity.")
    if opened and replied / opened < 0.1:
        insights.append("Replies are low compared to opens. Tighten the CTA and persona-specific value prop.")

    if not insights:
        insights.append("No major funnel bottleneck detected yet. Keep adding data and compare cohorts.")
    return insights


def get_gmt_summary() -> dict[str, int | float]:
    funnel = get_funnel_data()
    counts = dict(zip(funnel["stage"], funnel["count"]))
    leads = int(counts.get("Leads", 0))
    sent = int(counts.get("Sent", 0))
    replied = int(counts.get("Replied", 0))
    with db.get_connection() as conn:
        tier1 = conn.execute("SELECT COUNT(*) FROM leads WHERE segment = 'Tier 1'").fetchone()[0]
        avg_score = conn.execute("SELECT AVG(lead_score) FROM leads").fetchone()[0] or 0

    return {
        "leads": leads,
        "tier1": tier1,
        "sent": sent,
        "replied": replied,
        "avg_score": round(float(avg_score), 1),
    }
