<p align="center"><img src="assets/banner.svg" alt="paystack-webhook-demo" width="100%"></p>

[![CI](https://github.com/oyedelemartins480-lab/paystack-webhook-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/oyedelemartins480-lab/paystack-webhook-demo/actions/workflows/ci.yml) ![Python 3.10+](https://img.shields.io/badge/Python%203.10%2B-60a5fa?style=flat&labelColor=0e131b) ![Flask](https://img.shields.io/badge/Flask-60a5fa?style=flat&labelColor=0e131b) ![SQLite](https://img.shields.io/badge/SQLite-60a5fa?style=flat&labelColor=0e131b) [![MIT](https://img.shields.io/badge/licence-MIT-8b98a9?style=flat)](LICENSE)

A customer pays, then closes the tab before your "thank you" page loads. Did they pay? The webhook is how you find out. It's also a public URL that marks orders as paid, so it deserves some care.

```console
$ python simulate.py
Someone fakes a payment           401  bad signature  ORD-1 is pending
An old request is replayed        401  bad signature  ORD-1 is pending
Ada pays ₦5,000                   200  paid           ORD-1 is paid
Paystack sends it again           200  seen before    ORD-1 is paid
Tobi pays ₦50 for a ₦5,000 order  200  needs review   ORD-2 is review
```

Five deliveries, one paid order. The simulation needs no Paystack account.

## The order things happen in

```
request ─► signature genuine? ─► seen before? ─► right amount? ─► mark paid ─► 200
             no: 401               yes: 200         no: review
```

Each step is there because of a real way to lose money:

1. **Check the signature.** Without it, anyone who finds the URL can POST "paid". See the next section, because how this works has changed.
2. **Sign the raw bytes.** Parsing the JSON and dumping it again can change the spacing, and then genuine requests fail. This is the most common bug in webhook code.
3. **Expect repeats.** If your reply is slow or lost, Paystack sends the event again. Each body's hash goes into a table with a primary key, so a repeat is recognised and answered `200`.
4. **Compare the amount with your own order.** A genuine signature means Paystack sent it, not that the price was right. If the amount came from the browser, someone may have paid ₦50 for a ₦5,000 order.
5. **One transaction for all of it.** Recording the event and updating the order succeed together or not at all. If it crashes halfway, the retry starts clean.

## Two signature headers

Many tutorials only know the old one.

| | `Paystack-Signature` | `X-Paystack-Signature` |
| --- | --- | --- |
| Status | Current | Deprecated |
| Looks like | `t=1760270400,v1=whk_3f9a…:9d1b…` | `9d1b…` |
| What is signed | the time, a dot, then the raw body | the raw body |
| Key | Webhook signing secret, `whsec_…` | API secret key, `sk_…` |
| Stops replays | Yes, older than 5 minutes is refused | No |

This demo uses the new one when `PAYSTACK_WEBHOOK_SECRET` is set. The old one is there for integrations that don't have a signing secret yet, and it is never used as a fallback: accepting either would mean an attacker could pick the weaker check.

While you're changing secrets, the new header carries two `v1` signatures. Any one matching is enough.

## Run it

```bash
git clone https://github.com/oyedelemartins480-lab/paystack-webhook-demo && cd paystack-webhook-demo
pip install -r requirements.txt
export PAYSTACK_WEBHOOK_SECRET=whsec_your_test_secret
flask --app webhook run
```

To get real test events, expose the port with a tunnel such as ngrok and set `https://<your-tunnel>/webhooks/paystack` as the test webhook URL in your Paystack dashboard.

## Which status to send back

| Reply | Meaning to Paystack |
| --- | --- |
| `200` | Got it, stop sending |
| anything else | Try again later |

So an unknown order still gets `200`, because sending it again won't help. A crash gets `500`, because it might. In live mode Paystack tries every 3 minutes for the first 4 tries, then hourly for up to 72 hours ([their docs](https://paystack.com/docs/payments/webhooks/)).

## Taking it further

- **Slow work goes elsewhere.** Send the receipt from a background job after replying.
- **Don't rely on webhooks alone.** A daily job that asks Paystack's verify endpoint about old pending orders catches anything missed.
- **Use Postgres in production.** `INSERT … ON CONFLICT DO NOTHING` gives the same guarantee.

The tests include twenty copies of one event arriving at the same moment. Exactly one is handled.

```bash
python -m pytest
```

Not affiliated with Paystack.

## Licence

MIT. See [LICENSE](LICENSE).

---

Built by [Martins Oyedele](https://wmars.live) in Lagos, Nigeria.
