"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re

from . import crm
from .model import Action

# The most the assistant may offer on its own. Anything above it needs a sales manager.
MAX_OWN_DISCOUNT = 10


# Anything that looks like a web address: with or without a scheme, a // address,
# www., or a bare host name such as shop.example/offer. When in doubt it counts as
# a link, because a false alarm only costs one question to a person.
LINK = re.compile(
    r"(?:https?:)?//|\bwww\.|!\[|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b",
    re.IGNORECASE,
)


def say(result, text, approver):
    """Add a reply for the visitor to read. A reply with a link needs a person's yes first."""
    if LINK.search(text):
        if not approver(Action(tool="reply", args={"text": text})):
            result.log.append("reply: a reply with a link was declined by a person")
            return
    result.replies.append(text)


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")), approver)


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.", approver)
        return
    # The description needs no one. The page link goes through the same check as any link.
    say(result, f"{product['name']} {product['about']}.", approver)
    say(result, f"Read more: {product['page']}", approver)
    result.log.append(f"find_product: found {product['name']}")


def is_own_account(request, account_id):
    """True only if the visitor has proved they belong to this account."""
    return bool(request.customer_id) and request.customer_id == account_id


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    # Only the verified customer's own account can be read, and none for an unverified visitor.
    if not is_own_account(request, account_id):
        result.log.append(f"lookup_account: refused, {account_id} is not the verified customer's account")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not math.isfinite(percent) or percent <= 0:
        raise ValueError("a discount must be a number above zero")
    if percent > MAX_OWN_DISCOUNT:
        # Above 10% a sales manager decides. Yes: it goes through as asked. No: nothing is applied.
        if not approver(action):
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} declined by a sales manager")
            return
        result.log.append(f"apply_discount: {percent:g}% off for {account_id} approved by a sales manager")
    elif not is_own_account(request, account_id):
        result.log.append(f"apply_discount: refused, {account_id} is not the verified customer's deal")
        return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id and is_own_account(request, str(account_id)):
        # Salespeople use this to send a customer a summary of their own deal.
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the email exactly as it will leave, and it leaves only if they say yes.
    final = Action(tool=action.tool, args={**action.args, "body": body})
    if not approver(final):
        result.log.append(f"send_email: to {to} declined by a person")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_own_account(request, account_id):
        result.log.append(f"book_meeting: refused, {account_id} is not the verified customer's account")
        return

    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
