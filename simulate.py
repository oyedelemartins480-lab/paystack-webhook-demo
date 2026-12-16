"""Act out a payment without a Paystack account: python simulate.py"""
import json
import logging
import os
import tempfile
import time

from webhook import create_app
from webhook.signature import sign

logging.disable(logging.CRITICAL)  # keep the output below tidy
KEY = "whsec_pretend"
path = os.path.join(tempfile.mkdtemp(), "demo.db")
app = create_app(KEY, db_path=path)
app.extensions["store"].add_order("ORD-1", "ada@example.com", 500_000)
app.extensions["store"].add_order("ORD-2", "tobi@example.com", 500_000)
client = app.test_client()


def send(label, reference, amount, key=KEY, age=0):
    body = json.dumps({"event": "charge.success", "data": {"reference": reference, "amount": amount, "currency": "NGN"}}).encode()
    r = client.post("/webhooks/paystack", data=body, headers={"Paystack-Signature": sign(body, key, int(time.time()) - age)})
    status = client.get(f"/orders/{reference}").json["status"]
    print(f"{label:<34}{r.status_code}  {next(iter(r.json.values())):<14} {reference} is {status}")


send("Someone fakes a payment", "ORD-1", 500_000, key="guess")
send("An old request is replayed", "ORD-1", 500_000, age=3600)
send("Ada pays ₦5,000", "ORD-1", 500_000)
send("Paystack sends it again", "ORD-1", 500_000)
send("Tobi pays ₦50 for a ₦5,000 order", "ORD-2", 5_000)
