"""The web layer: check, record, act, answer."""
from __future__ import annotations

import hashlib
import json
import logging
import os

from flask import Flask, jsonify, request

from .handlers import HANDLERS
from .signature import is_genuine, is_genuine_legacy
from .store import Store

log = logging.getLogger("webhook")


def create_app(webhook_secret: str | None = None, secret_key: str | None = None, db_path: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    webhook_secret = webhook_secret or os.environ.get("PAYSTACK_WEBHOOK_SECRET")
    secret_key = secret_key or os.environ.get("PAYSTACK_SECRET_KEY")
    if not (webhook_secret or secret_key):
        raise RuntimeError("Set PAYSTACK_WEBHOOK_SECRET (whsec_...), or PAYSTACK_SECRET_KEY on an older integration")
    store = app.extensions["store"] = Store(db_path or os.environ.get("DATABASE_PATH", "demo.db"))

    @app.post("/webhooks/paystack")
    def paystack():
        # Sign the exact bytes that arrived. Parsing the JSON and dumping it again
        # can change spacing or key order, and then nothing matches.
        body = request.get_data()
        # With a signing secret set, the old header is never accepted. Falling back
        # to it would let an attacker choose the weaker check.
        genuine = (is_genuine(body, request.headers.get("Paystack-Signature"), webhook_secret) if webhook_secret
                   else is_genuine_legacy(body, request.headers.get("X-Paystack-Signature"), secret_key))
        if not genuine:
            return jsonify(error="bad signature"), 401

        try:
            event = json.loads(body)
            kind, data = event["event"], event["data"]
        except (ValueError, KeyError, TypeError):
            return jsonify(error="not an event"), 400

        fingerprint = hashlib.sha256(body).hexdigest()
        with store.transaction() as db:
            added = db.execute("INSERT OR IGNORE INTO events (fingerprint, type, body) VALUES (?, ?, ?)",
                               (fingerprint, kind, body.decode()))
            if added.rowcount == 0:
                return jsonify(result="seen before")
            handler = HANDLERS.get(kind)
            result = handler(db, data) if handler else "ignored"
        log.info("%s -> %s", kind, result)
        return jsonify(result=result)

    @app.get("/orders/<reference>")
    def order(reference):
        found = store.order(reference)
        return (jsonify(found), 200) if found else (jsonify(error="no such order"), 404)

    return app
