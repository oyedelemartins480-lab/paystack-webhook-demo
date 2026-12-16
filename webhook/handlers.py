"""What each event does. Runs inside the same transaction that records the event."""
from __future__ import annotations

import logging
import sqlite3

log = logging.getLogger("webhook")


def charge_success(db: sqlite3.Connection, data: dict) -> str:
    reference = data["reference"]
    order = db.execute("SELECT * FROM orders WHERE reference = ?", (reference,)).fetchone()
    if order is None:
        log.warning("payment for an order we don't have: %s", reference)
        return "unknown order"
    if order["status"] == "paid":
        return "already paid"

    # A genuine signature proves Paystack sent this. It doesn't prove the customer
    # paid the right price: the amount may have been set in their browser.
    if data["amount"] != order["amount"] or data.get("currency") != order["currency"]:
        note = f"expected {order['amount']} {order['currency']}, got {data['amount']} {data.get('currency')}"
        db.execute("UPDATE orders SET status = 'review', note = ? WHERE reference = ?", (note, reference))
        log.error("amount mismatch on %s: %s", reference, note)
        return "needs review"

    db.execute("UPDATE orders SET status = 'paid', note = NULL WHERE reference = ?", (reference,))
    return "paid"


# Add transfer.success, refund.processed and friends here.
HANDLERS = {"charge.success": charge_success}
