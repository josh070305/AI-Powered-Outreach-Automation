"""Free email verification checks for demo-safe outreach."""

from __future__ import annotations

import re
import socket

import db


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DISPOSABLE_DOMAINS = {"mailinator.com", "tempmail.com", "10minutemail.com", "example.com"}
ROLE_ACCOUNTS = {"info", "support", "sales", "admin", "contact", "hello"}


def verify_email_address(email: str) -> dict[str, str]:
    email = (email or "").strip().lower()
    if not email or email == "not_found":
        return {"status": "missing", "reason": "No email available."}
    if not EMAIL_RE.match(email):
        return {"status": "invalid", "reason": "Email syntax is invalid."}

    local, domain = email.split("@", 1)
    if domain in DISPOSABLE_DOMAINS:
        return {"status": "risky", "reason": "Disposable or placeholder domain."}
    if local in ROLE_ACCOUNTS:
        return {"status": "risky", "reason": "Role-based inbox; personalize before sending."}

    try:
        socket.getaddrinfo(domain, 25)
        return {"status": "verified", "reason": "Domain resolves and syntax is valid."}
    except socket.gaierror:
        return {"status": "risky", "reason": "Domain did not resolve from local DNS check."}


def verify_all_leads(owner: str | None = None) -> int:
    count = 0
    for lead in db.get_all_leads(owner):
        result = verify_email_address(str(lead.get("email") or ""))
        db.update_lead_verification(int(lead["id"]), result["status"], result["reason"])
        count += 1
    return count

