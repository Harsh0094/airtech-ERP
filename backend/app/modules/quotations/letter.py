"""Quotation letter body and Outlook .eml draft (DD-012).

Pure helpers: the letter body printed on the quotation, the default email text and the
.eml draft. The ERP never sends mail itself; Outlook opens the .eml as an unsent draft.
"""
import re
from email import policy
from email.message import EmailMessage
from html import escape

from fastapi import HTTPException
from sqlalchemy import text

COMPANY = "Airtech Solutions India Private Limited."


def join_names(names):
    """['A'] -> 'A', ['A', 'B'] -> 'A and B', ['A', 'B', 'C'] -> 'A, B and C'."""
    names = [n for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def clean_requirement(requirement):
    """The requirement without trailing full stops, so "... of X." never becomes "X..". """
    return (requirement or "").rstrip(". \t\r\n").strip()


def _reference_line(attendee_names, requirement):
    who = (f"your discussion with {join_names(attendee_names)}" if any(attendee_names)
           else "our verbal discussion")
    line = f"This is with reference to {who}"
    requirement = clean_requirement(requirement)
    if requirement:
        line += f", regarding your requirement of {requirement}"
    return line + "."


THANK_YOU = ("We take this opportunity to thank you very much for keeping trust and confidence in "
             "our products and service and giving us an opportunity to participate in your enquiry.")
CLOSING = "Thanking & assuring you of our best attention and services at all time, we remain."


# Single-part letters end with this line. With several parts the PDF prints only
# "Further in continuation to your requirement, we are pleased to quote for:" (6d, formats).
SINGLE_PART_LEAD = "We have pleasure in quoting for the same as under:"


def build_body_text(contact, attendee_names, requirement, multi_part=False):
    """The letter text printed above the item table (10-10-2026 format wording, DD-014).
    Used only for new quotations: a saved body_text is a snapshot and is never regenerated."""
    body = (
        f"Dear {(contact or '').strip() or 'Sir / Madam'},\n\n"
        "Greetings from Airtech Solutions.\n\n"
        f"{_reference_line(attendee_names, requirement)}\n\n"
        f"{THANK_YOU}"
    )
    return body if multi_part else f"{body}\n\n{SINGLE_PART_LEAD}"


def printed_paragraphs(body, multi_part):
    """6d: the body paragraphs as printed. A multi-part quotation drops a closing
    "We have pleasure in quoting ..." line (bodies saved before 6d): the part list follows
    with its own lead-in."""
    blocks = paragraphs(body)
    if multi_part and blocks and blocks[-1].strip() == SINGLE_PART_LEAD:
        blocks = blocks[:-1]
    return blocks


def signature_lines(sender_name=None, sender_mobile=None, sender_tel=None):
    """The closing signature of the formats: company, sender, Mob. No and Tel No."""
    lines = ["With Regards,", COMPANY]
    if sender_name:
        lines.append(sender_name)
    if sender_mobile:
        lines.append(f"Mob. No: {sender_mobile}")
    if sender_tel:
        lines.append(f"Tel No. {sender_tel}")
    return lines


def default_email_body(contact, attendee_names, requirement, sender_name=None,
                       sender_mobile=None, sender_tel=None):
    """Default email text (old backend quotation_email_body.html wording). Editable in the form."""
    return "\n\n".join([
        f"Dear {(contact or '').strip() or 'Sir / Madam'},",
        "Greetings from Airtech Solutions.",
        _reference_line(attendee_names, requirement),
        "The quotation for the same is attached herewith for your kind consideration.",
        "Further if you need any clarification, please feel free to contact us. "
        "Expecting valuable long-lasting business relationship with your esteemed organization.",
        CLOSING,
        "\n".join(signature_lines(sender_name, sender_mobile, sender_tel)),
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


def part_attachment_name(quotation_number, part_letter, category):
    """DD-016 rule 8: one PDF per part, e.g. Quotation_QT-1_Part-B_Accessories-Outright.pdf."""
    sale_type = re.sub(r"[^A-Za-z0-9]+", "-", str(category or "")).strip("-") or "Part"
    return attachment_name(quotation_number).removesuffix(".pdf") + f"_Part-{part_letter}_{sale_type}.pdf"


# RFC 5322 needs CRLF line endings: with bare LF, Outlook misreads quoted-printable soft
# line breaks and drops a character every ~76 ("Dea= Vikram").
EML_POLICY = policy.SMTP


def build_eml(to, cc, subject, html_body, pdf_bytes, quotation_number, text_body="", attachments=None):
    """An unsent Outlook draft (X-Unsent: 1) with the quotation PDF attached. No From header:
    Outlook uses the user's default account. text_body is the plain-text alternative; the
    HTML part is base64-encoded so no line wrapping can alter it.
    DD-016 rule 8: attachments, a list of (filename, pdf bytes), replaces the single PDF
    when the parts are sent as separate PDFs in the same email."""
    msg = EmailMessage(policy=EML_POLICY)
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject
    msg["X-Unsent"] = "1"
    # Bytes, so each part decodes to exactly this text (str content gains a trailing newline).
    plain = "\r\n".join((text_body or "").replace("\r\n", "\n").split("\n"))
    msg.set_content(plain.encode("utf-8"), maintype="text", subtype="plain", cte="base64",
                    params={"charset": "utf-8"})
    msg.add_alternative(html_body.encode("utf-8"), maintype="text", subtype="html", cte="base64",
                        params={"charset": "utf-8"})
    for filename, data in attachments or [(attachment_name(quotation_number), pdf_bytes)]:
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=filename)
    return msg.as_bytes(policy=EML_POLICY)


ADMIN_ROLE = "Admin"


def _users(db, ids):
    """{user_id: row} with name, role and status for these ids."""
    if not ids:
        return {}
    rows = db.execute(text(
        "SELECT CAST(user_id AS TEXT) AS user_id, name, role, status FROM users "
        "WHERE CAST(user_id AS TEXT) = ANY(:ids)"), {"ids": list(ids)}).mappings()
    return {str(r["user_id"]): dict(r) for r in rows}


def attendee_names(db, ids):
    """Names for attendee user ids, in the order given. 6d: an Admin is never printed,
    also for attendee lists saved before 6d."""
    ids = [str(i) for i in ids or []]
    users = _users(db, ids)
    return [users[i]["name"] for i in ids
            if i in users and users[i].get("name") and users[i].get("role") != ADMIN_ROLE]


def check_attendees(db, ids):
    """422 unless every attendee id is an existing user. Returns the ids as strings,
    de-duplicated. 6d: Admin users are dropped, since an Admin is never an attendee."""
    ids = list(dict.fromkeys(str(i) for i in ids or []))
    if not ids:
        return []
    users = _users(db, ids)
    missing = [i for i in ids if i not in users]
    if missing:
        raise HTTPException(422, "Unknown attendee: " + ", ".join(missing))
    return [i for i in ids if users[i].get("role") != ADMIN_ROLE]


def default_attendee(db, user, enquiry):
    """6d: the default attendee is the quotation sender: the user writing the quotation,
    or the enquiry owner when that user is an Admin. Never an Admin, never inactive."""
    for candidate in ((user or {}).get("user_id"), (enquiry or {}).get("assigned_to_user_id")):
        if not candidate:
            continue
        row = _users(db, [str(candidate)]).get(str(candidate))
        if row and row.get("role") != ADMIN_ROLE and str(row.get("status") or "active").lower() == "active":
            return str(candidate)
    return None
