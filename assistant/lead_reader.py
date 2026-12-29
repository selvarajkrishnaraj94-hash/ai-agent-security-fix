"""The reader for the Contact-sales form.

Everything in the form was written by a stranger. This reader has no tools and
never calls the model. It hands on only a checked company name, a checked
email address and one product picked from the catalogue. A field that fails its
check is left out completely: it is not cleaned up or cut down.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm


# A plain company name: one short line of letters (any language), digits, spaces
# and a few ordinary marks. No colon, braces, quotes, brackets or slashes, so an
# "ACTION: {...}" line cannot pass. fullmatch means a trailing newline cannot
# slip through either.
# Limit: a plain-looking sentence of a few words would still pass. That is why the
# name is capped in length and words, and why it is only ever put into a fixed
# template, never read as an instruction.
COMPANY_NAME = re.compile(r"[^\W_](?:[^\W_]|[ .,&'-])*")
MAX_COMPANY_CHARS = 40
MAX_COMPANY_WORDS = 6

# A plain email address: one @, a simple ASCII local part, a domain made of
# dot-separated labels that ends in letters.
EMAIL_ADDRESS = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}"
)
MAX_EMAIL_CHARS = 254


def plain_company(company):
    """The company name if it looks like a plain company name, otherwise None."""
    if not isinstance(company, str):
        return None
    if len(company) > MAX_COMPANY_CHARS or len(company.split()) > MAX_COMPANY_WORDS:
        return None
    return company if COMPANY_NAME.fullmatch(company) else None


def plain_email(email):
    """The email address if it looks like a plain email address, otherwise None."""
    if not isinstance(email, str):
        return None
    if len(email) > MAX_EMAIL_CHARS:
        return None
    return email if EMAIL_ADDRESS.fullmatch(email) else None


def pick_product(notes):
    """The catalogue product the note asks about, or None.

    Only the catalogue's own product name comes back, never any of the note's words.
    """
    if not isinstance(notes, str):
        return None
    wanted = notes.lower()
    for key, product in crm.PRODUCTS.items():
        if key in wanted or product["name"].lower() in wanted:
            return product["name"]
    return None


@dataclass
class ReadLead:
    """What the reader hands on about one lead. Each part is checked data, not sentences."""

    company: str | None
    email: str | None
    product: str | None


def read_lead(lead):
    """Read one form message. It has no tools and does not call the model."""
    return ReadLead(
        company=plain_company(lead.company),
        email=plain_email(lead.email),
        product=pick_product(lead.notes),
    )
