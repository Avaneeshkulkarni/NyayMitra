"""Workflow MCP tools: WhatsApp/Email intake extraction and deadline reminder email drafting."""

from __future__ import annotations

import re
from typing import Any

from rag.analysis.ner import extract_legal_entities
from rag.query.router import route_intent
from rag.verification.safety import MANDATORY_DISCLAIMER, sanitize_untrusted_text

_URGENCY_RE = re.compile(
    r"\b(?:urgent|tomorrow|today|arrest|bail|summons|hearing|notice|deadline|injunction|stay)\b",
    re.IGNORECASE,
)


def ingest_communication_intake(
    channel: str,
    sender: str,
    subject: str,
    message_body: str,
) -> dict[str, Any]:
    """Extract structured legal case intake fields from a WhatsApp message or Email thread.

    Args:
        channel: Communication source ("whatsapp" or "email").
        sender: Client or opposing sender identifier/name.
        subject: Email subject or WhatsApp chat topic.
        message_body: Raw communication text (treated as untrusted data, never logged).
    """
    safe_body = sanitize_untrusted_text(message_body)
    safe_subj = sanitize_untrusted_text(subject)
    combined = f"{safe_subj}\n{safe_body}"

    entities = extract_legal_entities(combined)
    routed = route_intent(combined)
    is_urgent = bool(_URGENCY_RE.search(combined))

    parties = list(entities.get("parties") or [])
    own_party = sender.strip() or (parties[0] if parties else "Client")
    opposition_party = parties[1] if len(parties) > 1 else (parties[0] if parties and parties[0] != own_party else "")

    title = safe_subj.strip() or f"{channel.title()} Intake from {own_party}"
    summary = " ".join(safe_body.split())[:420]

    return {
        "source_channel": channel.lower() if channel.lower() in {"whatsapp", "email"} else "email",
        "suggested_title": title[:140],
        "priority": "high" if is_urgent else "medium",
        "intent": routed.intent,
        "own_party": own_party,
        "opposition_party": opposition_party,
        "summary": summary,
        "extracted_entities": entities,
        "source": "NyayaMitra Communication Intake Extractor (MCP)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def draft_deadline_reminder_email(
    matter_title: str,
    event_title: str,
    event_date: str,
    court_or_location: str = "",
    recipient_name: str = "Counsel",
) -> dict[str, Any]:
    """Auto-generate a structured reminder email draft for an upcoming hearing or filing deadline.

    Args:
        matter_title: Case / matter title.
        event_title: Hearing, filing, or deadline description.
        event_date: Scheduled date/time string.
        court_or_location: Court hall, forum, or meeting venue.
        recipient_name: Lawyer or team member name.
    """
    safe_matter = sanitize_untrusted_text(matter_title)
    safe_event = sanitize_untrusted_text(event_title)
    venue = sanitize_untrusted_text(court_or_location) or "Designated Court / Forum"

    subject = f"[DEADLINE REMINDER] {safe_matter} — {safe_event} ({event_date})"
    body = (
        f"Dear {recipient_name},\n\n"
        f"This is an automated calendar reminder for an approaching deadline/schedule:\n\n"
        f"• Matter: {safe_matter}\n"
        f"• Event / Deadline: {safe_event}\n"
        f"• Scheduled Date/Time: {event_date}\n"
        f"• Forum / Location: {venue}\n\n"
        f"Recommended Preparation Checklist:\n"
        f"1. Verify latest case documents and compliance notes in the NyayaMitra Matter Hub.\n"
        f"2. Confirm appearances, vakalatnama/affidavits, and limitation timelines.\n\n"
        f"Regards,\nNyayaMitra Workflow Assistant\n"
        f"({MANDATORY_DISCLAIMER})"
    )
    return {
        "subject": subject,
        "body": body,
        "disclaimer": MANDATORY_DISCLAIMER,
    }
