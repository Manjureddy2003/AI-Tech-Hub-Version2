from __future__ import annotations

def normalize_contact_url(value: str) -> str:
    raw = value.strip()
    if not raw:
        return ""
    if "://" not in raw:
        return f"https://{raw}"
    return raw


def contact_link_label(kind: str, value: str) -> str:
    normalized = normalize_contact_url(value)
    if not normalized:
        return ""

    if kind == "linkedin":
        return "LinkedIn"

    if kind == "github":
        return "GitHub"

    return normalized
