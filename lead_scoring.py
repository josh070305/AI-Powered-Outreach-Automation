"""Lead scoring and GTM action recommendations."""

from __future__ import annotations

import pandas as pd

import db


SENIORITY_POINTS = {"executive": 25, "leader": 18, "operator": 10}
PERSONA_POINTS = {"clinical": 24, "technical": 22, "growth": 20, "general": 12}


def score_lead(lead: dict) -> dict[str, object]:
    score = 0
    reasons = []

    persona = str(lead.get("persona") or "general")
    seniority = str(lead.get("seniority") or "operator")
    confidence = int(lead.get("confidence") or 0)
    email = str(lead.get("email") or "")

    persona_points = PERSONA_POINTS.get(persona, 12)
    seniority_points = SENIORITY_POINTS.get(seniority, 10)
    score += persona_points + seniority_points
    reasons.append(f"{persona} persona (+{persona_points})")
    reasons.append(f"{seniority} seniority (+{seniority_points})")

    if email and email != "not_found":
        score += 18
        reasons.append("reachable email (+18)")
    else:
        reasons.append("missing email (+0)")

    if bool(lead.get("domain_verified")):
        score += 14
        reasons.append("verified domain (+14)")

    if confidence >= 70:
        score += 12
        reasons.append("high enrichment confidence (+12)")
    elif confidence >= 50:
        score += 7
        reasons.append("medium enrichment confidence (+7)")

    role = str(lead.get("role") or "").lower()
    if any(keyword in role for keyword in ["radiology", "imaging", "diagnostic", "clinical"]):
        score += 10
        reasons.append("medical imaging relevance (+10)")
    if any(keyword in role for keyword in ["partnership", "strategy", "growth", "sales"]):
        score += 6
        reasons.append("commercial influence (+6)")

    score = min(score, 100)
    segment = segment_for_score(score)
    return {
        "lead_score": score,
        "segment": segment,
        "next_action": next_action(segment, lead),
        "score_reason": "; ".join(reasons),
    }


def segment_for_score(score: int) -> str:
    if score >= 80:
        return "Tier 1"
    if score >= 60:
        return "Tier 2"
    if score >= 40:
        return "Nurture"
    return "Research"


def next_action(segment: str, lead: dict) -> str:
    if not lead.get("email") or lead.get("email") == "not_found":
        return "Find verified email before outreach"
    if segment == "Tier 1":
        return "Personalize deeply and send first"
    if segment == "Tier 2":
        return "Send standard personalized sequence"
    if segment == "Nurture":
        return "Add to educational nurture sequence"
    return "Research company fit before sending"


def score_all_leads(owner: str | None = None) -> int:
    leads = db.get_all_leads(owner)
    for lead in leads:
        db.update_lead_score(int(lead["id"]), score_lead(lead))
    return len(leads)


def get_scored_leads_df(owner: str | None = None) -> pd.DataFrame:
    leads = db.get_all_leads(owner)
    if not leads:
        return pd.DataFrame(
            columns=[
                "name",
                "company",
                "role",
                "email",
                "lead_score",
                "segment",
                "persona",
                "seniority",
                "next_action",
            ]
        )
    df = pd.DataFrame(leads)
    preferred = [
        "name",
        "company",
        "role",
        "email",
        "lead_score",
        "segment",
        "persona",
        "seniority",
        "confidence",
        "next_action",
        "score_reason",
    ]
    cols = [col for col in preferred if col in df.columns]
    return df[cols].sort_values(by="lead_score", ascending=False, na_position="last")
