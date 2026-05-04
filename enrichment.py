"""Lead enrichment helpers with optional Hunter.io and a free fallback."""

from __future__ import annotations

import os
import re
import socket
import time
from urllib.parse import urlparse

import requests

import db
from env_utils import load_project_env


load_project_env()

HUNTER_EMAIL_FINDER_URL = "https://api.hunter.io/v2/email-finder"
COMPANY_SUFFIXES = {
    "ai",
    "and",
    "co",
    "company",
    "corp",
    "corporation",
    "diagnostics",
    "healthcare",
    "inc",
    "llc",
    "ltd",
    "pvt",
    "systems",
    "technologies",
    "technology",
}
COMMON_TLDS = ["com", "io", "ai", "co", "org", "health"]
EXECUTIVE_KEYWORDS = {"chief", "cto", "ceo", "cfo", "coo", "founder", "president"}
LEADERSHIP_KEYWORDS = {"vp", "vice", "head", "director", "lead", "manager"}
TECH_KEYWORDS = {"technology", "engineering", "data", "ai", "ml", "product"}
CLINICAL_KEYWORDS = {"radiology", "clinical", "medical", "imaging", "diagnostic", "health"}
GROWTH_KEYWORDS = {"partnership", "strategy", "sales", "business", "revenue", "growth"}


def has_real_key(value: str | None) -> bool:
    return bool(value and value.strip() and value.strip() != "your_key_here")


def company_slug(company: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9 ]", "", company).lower()
    tokens = [token for token in cleaned.split() if token not in COMPANY_SUFFIXES]
    if not tokens:
        tokens = cleaned.split()
    return "".join(tokens)


def domain_guesses(company: str) -> list[str]:
    slug = company_slug(company)
    if not slug:
        return []
    guesses = [f"{slug}.{tld}" for tld in COMMON_TLDS]

    compact_company = re.sub(r"[^a-zA-Z0-9]", "", company).lower()
    if compact_company and compact_company != slug:
        guesses.extend(f"{compact_company}.{tld}" for tld in ["com", "io", "ai"])

    return list(dict.fromkeys(guesses))


def guess_domain(company: str) -> str:
    guesses = domain_guesses(company)
    return guesses[0] if guesses else ""


def normalize_domain(domain: str | None, company: str) -> str:
    if domain:
        parsed = urlparse(domain if "://" in domain else f"https://{domain}")
        return (parsed.netloc or parsed.path).removeprefix("www.")
    return guess_domain(company)


def best_domain(company: str, domain: str | None = None) -> tuple[str, bool, list[str]]:
    if domain:
        normalized = normalize_domain(domain, company)
        return normalized, domain_looks_real(normalized), [normalized]

    guesses = domain_guesses(company)
    for guess in guesses:
        if domain_looks_real(guess):
            return guess, True, guesses
    return (guesses[0], False, guesses) if guesses else ("", False, [])


def split_name(name: str) -> tuple[str, str]:
    parts = re.sub(r"[^a-zA-Z ]", "", name).lower().split()
    if not parts:
        return "", ""
    return parts[0], parts[-1] if len(parts) > 1 else ""


def domain_looks_real(domain: str) -> bool:
    if not domain:
        return False
    try:
        socket.getaddrinfo(domain, 80)
        return True
    except socket.gaierror:
        return False


def email_candidates(name: str, domain: str) -> list[str]:
    first, last = split_name(name)
    if not first or not domain:
        return []

    patterns = [first]
    if last:
        patterns.extend(
            [
                f"{first}.{last}",
                f"{first}{last}",
                f"{first[0]}{last}",
                f"{first}.{last[0]}",
                f"{first}_{last}",
                f"{last}.{first}",
                f"{last}{first[0]}",
            ]
        )
    return [f"{local}@{domain}" for local in dict.fromkeys(patterns)]


def classify_seniority(role: str) -> str:
    normalized = role.lower()
    if any(keyword in normalized for keyword in EXECUTIVE_KEYWORDS):
        return "executive"
    if any(keyword in normalized for keyword in LEADERSHIP_KEYWORDS):
        return "leader"
    return "operator"


def classify_persona(role: str) -> str:
    normalized = role.lower()
    if any(keyword in normalized for keyword in CLINICAL_KEYWORDS):
        return "clinical"
    if any(keyword in normalized for keyword in TECH_KEYWORDS):
        return "technical"
    if any(keyword in normalized for keyword in GROWTH_KEYWORDS):
        return "growth"
    return "general"


def outreach_angle(role: str, company: str) -> str:
    persona = classify_persona(role)
    if persona == "clinical":
        return "Radiology capacity, report turnaround time, and imaging workflow quality."
    if persona == "technical":
        return "AI workflow integration, reliability, and scalable medical imaging operations."
    if persona == "growth":
        return "Partnership potential, market expansion, and measurable business outcomes."
    return f"Operational fit between 5C Network and {company}."


def confidence_reason(confidence: int, domain_verified: bool, source: str) -> str:
    if source == "hunter":
        return "Hunter returned a direct match."
    if domain_verified and confidence >= 65:
        return "Domain resolved and the email uses a common B2B pattern."
    if domain_verified:
        return "Domain resolved, but the address is still pattern-based."
    return "Domain was guessed and should be verified before sending."


def free_enrich_lead(name: str, company: str, role: str = "", domain: str | None = None) -> dict[str, object]:
    normalized_domain, domain_verified, domain_options = best_domain(company, domain)
    candidates = email_candidates(name, normalized_domain)
    if not candidates:
        return {
            "email": "not_found",
            "confidence": 0,
            "source": "free_pattern",
            "domain": normalized_domain,
            "domain_verified": False,
            "domain_options": domain_options,
            "candidates": [],
            "seniority": classify_seniority(role),
            "persona": classify_persona(role),
            "outreach_angle": outreach_angle(role, company),
            "error": "Could not build an email pattern from this lead.",
        }

    seniority = classify_seniority(role)
    confidence = 65 if domain_verified else 35
    if seniority in {"executive", "leader"} and domain_verified:
        confidence += 5

    return {
        "email": candidates[0],
        "confidence": min(confidence, 85),
        "source": "free_pattern_verified" if domain_verified else "free_pattern_guess",
        "domain": normalized_domain,
        "domain_verified": domain_verified,
        "domain_options": domain_options,
        "candidates": candidates,
        "seniority": seniority,
        "persona": classify_persona(role),
        "outreach_angle": outreach_angle(role, company),
        "confidence_reason": confidence_reason(confidence, domain_verified, "free_pattern"),
        "error": None if domain_verified else "Domain was guessed but not DNS-verified.",
    }


def hunter_enrich_lead(name: str, company: str, domain: str | None = None) -> dict[str, object]:
    api_key = os.getenv("HUNTER_API_KEY", "").strip()
    normalized_domain = normalize_domain(domain, company)

    if not has_real_key(api_key):
        return {
            "email": "not_found",
            "confidence": 0,
            "source": "hunter_not_configured",
            "domain": normalized_domain,
            "error": "Hunter key missing. Using free fallback.",
        }

    try:
        first_name, last_name = split_name(name)
        response = requests.get(
            HUNTER_EMAIL_FINDER_URL,
            params={
                "domain": normalized_domain,
                "first_name": first_name,
                "last_name": last_name,
                "company": company,
                "api_key": api_key,
            },
            timeout=15,
        )
        if response.status_code == 429:
            return {
                "email": "not_found",
                "confidence": 0,
                "source": "hunter_rate_limited",
                "domain": normalized_domain,
                "error": "Hunter rate limit reached. Using free fallback.",
            }
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data") or {}
        email = data.get("email")
        if not email:
            return {
                "email": "not_found",
                "confidence": 0,
                "source": "hunter_no_result",
                "domain": normalized_domain,
                "error": "Hunter returned no email. Using free fallback.",
            }
        return {
            "email": email,
            "confidence": data.get("score") or 0,
            "source": "hunter",
            "domain": normalized_domain,
            "domain_verified": True,
            "confidence_reason": confidence_reason(int(data.get("score") or 0), True, "hunter"),
            "error": None,
        }
    except requests.RequestException as exc:
        return {
            "email": "not_found",
            "confidence": 0,
            "source": "hunter_error",
            "domain": normalized_domain,
            "error": f"Hunter failed: {exc}. Using free fallback.",
        }


def enrich_lead(name: str, company: str, role: str = "", domain: str | None = None) -> dict[str, object]:
    hunter_result = hunter_enrich_lead(name, company, domain)
    if hunter_result.get("email") != "not_found":
        return {
            **hunter_result,
            "seniority": classify_seniority(role),
            "persona": classify_persona(role),
            "outreach_angle": outreach_angle(role, company),
        }

    free_result = free_enrich_lead(name, company, role, domain)
    return {
        **free_result,
        "hunter_status": hunter_result.get("source"),
        "hunter_error": hunter_result.get("error"),
    }


def enrich_all_unenriched_leads(owner: str | None = None) -> list[dict[str, object]]:
    results = []
    for lead in db.get_unenriched_leads(owner):
        result = enrich_lead(lead["name"], lead["company"], lead.get("role", ""))
        db.update_lead_enrichment(int(lead["id"]), result)
        results.append({**lead, **result})
        time.sleep(1)
    return results


def enrich_all_leads(owner: str | None = None) -> list[dict[str, object]]:
    results = []
    for lead in db.get_all_leads(owner):
        result = enrich_lead(lead["name"], lead["company"], lead.get("role", ""))
        db.update_lead_enrichment(int(lead["id"]), result)
        results.append({**lead, **result})
        time.sleep(1)
    return results
