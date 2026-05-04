"""Claude-powered cold email generation helpers."""

from __future__ import annotations

import json
import os

import db
from env_utils import load_project_env


load_project_env()

MODEL = "claude-sonnet-4-20250514"
SYSTEM_PROMPT = (
    "You are an expert B2B sales copywriter. Write personalized, concise cold "
    "emails that feel human. Never use generic openers like 'I hope this email "
    "finds you well'. Keep subject lines under 8 words. Keep body under 120 words. "
    "Always end with a single clear CTA. Output JSON only with keys: subject, body"
)


def build_user_prompt(lead: dict) -> str:
    enrichment_context = ""
    if lead.get("persona") or lead.get("outreach_angle"):
        enrichment_context = (
            f"Lead persona: {lead.get('persona', 'general')}\n"
            f"Seniority: {lead.get('seniority', 'unknown')}\n"
            f"Lead score: {lead.get('lead_score', 0)}\n"
            f"Segment: {lead.get('segment', 'unscored')}\n"
            f"Suggested angle: {lead.get('outreach_angle', '')}\n"
        )

    return (
        "Write a cold outreach email for:\n"
        f"Name: {lead['name']}\n"
        f"Role: {lead['role']} at {lead['company']}\n"
        f"{enrichment_context}"
        "Context: We are 5C Network, an AI medical imaging company. We want to "
        "explore if there's a fit for our AI radiology tools or a partnership.\n"
        "Make it specific to their role and company. Be direct and brief."
    )


def fallback_email(lead: dict) -> dict[str, str]:
    role = lead.get("role", "your team")
    company = lead.get("company", "your organization")
    first_name = str(lead.get("name", "there")).split()[0]
    return {
        "subject": "AI radiology fit",
        "body": (
            f"Hi {first_name},\n\n"
            f"I noticed your work as {role} at {company}. 5C Network helps healthcare "
            "teams use AI-assisted radiology workflows to improve reporting speed and "
            "support imaging capacity.\n\n"
            "Would it be worth a quick conversation to see if our AI radiology tools "
            "could support your priorities this quarter?"
        ),
    }


def fallback_sequence(lead: dict) -> list[dict[str, str | int]]:
    first = str(lead.get("name", "there")).split()[0]
    company = lead.get("company", "your organization")
    angle = lead.get("outreach_angle") or "AI radiology workflow improvement"
    return [
        {
            "sequence_step": 1,
            "send_after_days": 0,
            "subject": "AI radiology fit",
            "subject_b": "Radiology workflow idea",
            "body": (
                f"Hi {first},\n\n"
                f"I noticed your work at {company}. 5C Network helps healthcare teams "
                f"with {angle.lower()}\n\n"
                "Would a short conversation next week be useful?"
            ),
        },
        {
            "sequence_step": 2,
            "send_after_days": 3,
            "subject": "Quick follow-up",
            "subject_b": "Worth exploring?",
            "body": (
                f"Hi {first},\n\n"
                "Wanted to follow up in case this is relevant. 5C Network works on "
                "AI-assisted radiology workflows that can support reporting speed and capacity.\n\n"
                "Should I send over a short overview?"
            ),
        },
        {
            "sequence_step": 3,
            "send_after_days": 7,
            "subject": "Close the loop",
            "subject_b": "Last note",
            "body": (
                f"Hi {first},\n\n"
                "I will close the loop here. If improving radiology throughput or AI-enabled "
                "imaging workflows becomes a priority, 5C Network may be relevant.\n\n"
                "Who would be the right person to speak with?"
            ),
        },
    ]


def generate_email(lead: dict) -> dict[str, str]:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key or api_key == "your_key_here":
        return fallback_email(lead)

    try:
        from anthropic import Anthropic

        client = Anthropic(api_key=api_key)
        message = client.messages.create(
            model=MODEL,
            max_tokens=350,
            temperature=0.4,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_prompt(lead)}],
        )
        text = message.content[0].text.strip()
        parsed = json.loads(text)
        return {
            "subject": str(parsed["subject"]).strip(),
            "body": str(parsed["body"]).strip(),
        }
    except Exception:
        return fallback_email(lead)


def generate_sequence(lead: dict) -> list[dict[str, str | int]]:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key or api_key == "your_key_here":
        return fallback_sequence(lead)

    try:
        from anthropic import Anthropic

        client = Anthropic(api_key=api_key)
        prompt = (
            build_user_prompt(lead)
            + "\nCreate a 3-email follow-up sequence. Return JSON only as a list. "
            "Each item must include sequence_step, send_after_days, subject, subject_b, body. "
            "Use send_after_days 0, 3, and 7."
        )
        message = client.messages.create(
            model=MODEL,
            max_tokens=900,
            temperature=0.45,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        parsed = json.loads(message.content[0].text.strip())
        if isinstance(parsed, list) and parsed:
            return parsed
    except Exception:
        pass
    return fallback_sequence(lead)


def generate_emails_for_all_leads() -> int:
    count = 0
    for lead in db.get_leads_without_drafts():
        email = generate_email(lead)
        db.save_email_draft(int(lead["id"]), email["subject"], email["body"])
        count += 1
    return count


def generate_sequences_for_all_leads(owner: str | None = None) -> int:
    count = 0
    for lead in db.get_leads_without_drafts(owner):
        sequence = generate_sequence(lead)
        for item in sequence:
            db.save_email_draft(
                int(lead["id"]),
                str(item["subject"]),
                str(item["body"]),
                sequence_step=int(item.get("sequence_step", 1)),
                send_after_days=int(item.get("send_after_days", 0)),
                ab_variant="A",
                subject_b=str(item.get("subject_b") or ""),
                owner=str(lead.get("owner") or owner or "Default Team"),
            )
            count += 1
    return count
