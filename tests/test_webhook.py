import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from webhook import create_app
from webhook.handlers import HANDLERS
from webhook.signature import is_genuine, sign, sign_legacy

KEY = "whsec_test"


@pytest.fixture
def app(tmp_path):
    app = create_app(KEY, db_path=str(tmp_path / "t.db"))
    app.extensions["store"].add_order("R1", "ada@example.com", 500_000)
    return app


def payload(**data):
    return json.dumps({"event": "charge.success", "data": {"reference": "R1", "amount": 500_000, "currency": "NGN", **data}}).encode()


def post(app, body, signature=None):
    headers = {"Paystack-Signature": sign(body, KEY, int(time.time())) if signature is None else signature}
    return app.test_client().post("/webhooks/paystack", data=body, headers=headers)


def status(app):
    return app.extensions["store"].order("R1")["status"]


def test_matches_openssl():
    """Worked out by a second program, so a mistake here can't hide in our own code."""
    import subprocess
    out = subprocess.run(["openssl", "dgst", "-sha512", "-hmac", "key"], input=b'17.{"a":1}', capture_output=True)
    if out.returncode:
        pytest.skip("openssl not available")
    assert sign(b'{"a":1}', "key", 17).endswith(":" + out.stdout.decode().split()[-1])


def test_header_parsing():
    good = sign(b"x", KEY, 1000)
    old_secret = "v1=whk_old:" + "0" * 128
    check = lambda header, now=1000: is_genuine(b"x", header, KEY, now)
    assert check(good) and check(good, 1300) and check(good, 700)
    assert check(good.replace("v1=", f"{old_secret},v1=")) and check(f"{good},{old_secret}") and check(f"{good},v2=new")
    for bad in (None, "", "t=1000", good[7:], good + ",t=1000", good.replace("t=1000", "t=abc"), good.replace("t=1000", "t=1001")):
        assert not check(bad), bad
    assert not check(good, 1301) and not check(good, 699)


def test_older_integrations_can_use_the_secret_key(tmp_path):
    app = create_app(secret_key="sk_test", db_path=str(tmp_path / "old.db"))
    body = payload(reference="nope")
    send = lambda sig: app.test_client().post("/webhooks/paystack", data=body, headers={"X-Paystack-Signature": sig})
    assert send(sign_legacy(body, "sk_test")).status_code == 200
    assert send("wrong").status_code == 401


def test_the_old_header_is_not_a_way_round_the_new_one(tmp_path):
    app = create_app(KEY, "sk_test", str(tmp_path / "both.db"))
    body = payload()
    r = app.test_client().post("/webhooks/paystack", data=body, headers={"X-Paystack-Signature": sign_legacy(body, "sk_test")})
    assert r.status_code == 401


def test_payment_marks_the_order_paid(app):
    assert post(app, payload()).json == {"result": "paid"}
    assert status(app) == "paid"


@pytest.mark.parametrize("signature", ["", "wrong", "é"])
def test_bad_signature_changes_nothing(app, signature):
    assert post(app, payload(), signature).status_code == 401
    assert status(app) == "pending"


def test_changing_one_byte_breaks_the_signature(app):
    good = sign(payload(), KEY, int(time.time()))
    assert post(app, payload(amount=500_001), good).status_code == 401


def test_repeat_delivery_is_accepted_but_does_nothing(app):
    post(app, payload())
    again = post(app, payload(), sign(payload(), KEY, int(time.time()) + 180))  # retries are signed afresh
    assert (again.status_code, again.json) == (200, {"result": "seen before"})


@pytest.mark.parametrize("change", [{"amount": 5_000}, {"currency": "GHS"}])
def test_wrong_amount_or_currency_goes_to_review(app, change):
    assert post(app, payload(**change)).json == {"result": "needs review"}
    assert status(app) == "review"


def test_unknown_order_and_unknown_event_still_answer_200(app):
    assert post(app, payload(reference="nope")).status_code == 200
    body = json.dumps({"event": "invoice.create", "data": {}}).encode()
    assert post(app, body).json == {"result": "ignored"}


def test_signed_nonsense_is_a_400(app):
    for body in (b"hello", b"[]", b"{}"):
        assert post(app, body).status_code == 400


def test_a_crash_leaves_no_trace_so_the_retry_works(app, monkeypatch):
    def boom(db, data):
        db.execute("UPDATE orders SET status = 'paid'")
        raise RuntimeError("database fell over")

    with monkeypatch.context() as m:
        m.setitem(HANDLERS, "charge.success", boom)
        assert post(app, payload()).status_code == 500
    assert status(app) == "pending"
    assert post(app, payload()).json == {"result": "paid"}


def test_twenty_copies_at_once_are_handled_once(app):
    with ThreadPoolExecutor(20) as pool:
        results = [r.json["result"] for r in pool.map(lambda _: post(app, payload()), range(20))]
    assert results.count("paid") == 1 and results.count("seen before") == 19
