"""CSV export helpers for sales and CRM handoff."""

from __future__ import annotations

import pandas as pd

import analytics
import db
import lead_scoring


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def scored_leads_export(owner: str | None = None) -> pd.DataFrame:
    df = lead_scoring.get_scored_leads_df(owner)
    return df


def approved_emails_export(owner: str | None = None) -> pd.DataFrame:
    emails = db.get_emails_with_leads("approved", owner)
    return pd.DataFrame(emails)


def hubspot_contacts_export(owner: str | None = None) -> pd.DataFrame:
    leads = db.get_all_leads(owner)
    rows = []
    for lead in leads:
        name_parts = str(lead.get("name") or "").split()
        rows.append(
            {
                "Email": lead.get("email"),
                "First Name": name_parts[0] if name_parts else "",
                "Last Name": name_parts[-1] if len(name_parts) > 1 else "",
                "Company Name": lead.get("company"),
                "Job Title": lead.get("role"),
                "Lead Status": lead.get("segment") or "Unscored",
                "Lead Score": lead.get("lead_score") or 0,
                "LinkedIn URL": lead.get("linkedin_url"),
                "Notes": lead.get("next_action") or "",
            }
        )
    return pd.DataFrame(rows)


def analytics_export() -> pd.DataFrame:
    funnel = analytics.get_funnel_data()
    return funnel

