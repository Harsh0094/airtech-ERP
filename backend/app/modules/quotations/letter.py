"""Quotation letter body and Outlook .eml draft (DD-012).

Pure helpers: the letter body printed on the quotation, the default email text and the
.eml draft. The ERP never sends mail itself; Outlook opens the .eml as an unsent draft.
"""
from email.message import EmailMessage
from html import escape

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.auth.names import user_names

COMPANY = "Airtech Solutions India Private Limited."


def join_names(names):
    """['A'] -> 'A', ['A', 'B'] -> 'A and B', ['A', 'B', 'C'] -> 'A, B and C'."""
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _reference_line(attendee_names, requirement):
    who = (f"your discussion with {join_names(attendee_names)}" if any(attendee_names)
           else "our verbal discussion")
    line = f"This is with reference to {who}"
    requirement = (requirement or "").strip()
    if requirement:
        line += f", regarding your requirement of {requirement}"
    return line + "."


def build_body_text(contact, attendee_names, requirement):
    """The letter text printed above the item table (old backend quotation.html wording)."""
    return (
        f"Dear {(contact or '').strip() or 'Sir / Madam'},\n\n"
        "Greetings from Airtech Solutions.\n\n"
        f"{_reference_line(attendee_names, requirement)} We have pleasure in quoting for the same as under:"
    )


def default_email_body(contact, attendee_names, requirement, sender_name=None):
    """Default email text (old backend quotation_email_body.html wording). Editable in the form."""
    signature = "With Regards,\n" + COMPANY
    if sender_name:
        signature += "\n" + sender_name
    return "\n\n".join([
        f"Dear {(contact or '').strip() or 'Sir / Madam'},",
        "Greetings from Airtech Solutions.",
        _reference_line(attendee_names, requirement),
        "The quotation for the same is attached herewith for your kind consideration.",
        "Further if you need any clarification, please feel free to contact us. "
        "Expecting valuable long-lasting business relationship with your esteemed organization.",
        "Thanking & assuring you of our best attention and services at all time, we remain.",
        signature,
    ])


def paragraphs(body):
    """Split text into paragraphs on blank lines, dropping empty ones."""
    blocks = (body or "").replace("\r\n", "\n").split("\n\n")
    return [b.strip() for b in blocks if b.strip()]


def text_to_html(body):
    """Escaped HTML email body: one <p> per paragraph, single line breaks become <br>."""
    parts = "".join(
        '<p style="margin: 0 0 14px 0;">' + escape(p).replace("\n", "<br>") + "</p>"
        for p in paragraphs(body)
    )
    return ('<div style="font-family: Calibri, Arial, Helvetica, sans-serif; font-size: 14px; '
            'line-height: 1.6; color: #222222;">' + parts + "</div>")


def attachment_name(quotation_number, ext="pdf"):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(quotation_number or "quotation"))
    return f"Quotation_{safe}.{ext}"


def build_eml(to, cc, subject, html_body, pdf_bytes, quotation_number):
    """An unsent Outlook draft (X-Unsent: 1) with the quotation PDF attached. No From header:
    Outlook uses the user's default account."""
    msg = EmailMessage()
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject
    msg["X-Unsent"] = "1"
    msg.set_content("Please view this message in an HTML-capable mail client.")
    msg.add_alternative(html_body, subtype="html")
    msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf",
                       filename=attachment_name(quotation_number))
    return msg.as_bytes()


def attendee_names(db, ids):
    """Names for attendee user ids, in the order given."""
    ids = [str(i) for i in ids or []]
    names = user_names(db, ids) if ids else {}
    return [names[i] for i in ids if i in names]


def check_attendees(db, ids):
    """422 unless every attendee id is an existing user. Returns the ids as strings, de-duplicated."""
    ids = list(dict.fromkeys(str(i) for i in ids or []))
    if not ids:
        return []
    found = {str(r) for r in db.execute(
        text("SELECT CAST(user_id AS TEXT) FROM users WHERE CAST(user_id AS TEXT) = ANY(:ids)"),
        {"ids": ids}).scalars()}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(422, "Unknown attendee: " + ", ".join(missing))
    return ids
