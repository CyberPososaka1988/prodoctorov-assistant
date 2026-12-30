# Security and readiness report

## Implemented
- Public search, profile inspection and availability checks are read-only.
- Personal-account actions require TINYFISH_PROFILE_ID and reuse the user's Browser Context Profile.
- Booking, cancellation and payment have separate prepare/confirm stages.
- Preparation validates nonempty details locally. Booking checks the requested slot and patient name and masks the phone locally. Cancellation requires one exact match and preserves a visible appointment ID. Payment checks the amount and purpose and requires recipient, currency and method.
- Confirmation tokens are random, action-bound, single-use and expire after 10 minutes.
- Token expiry uses a monotonic clock; expired entries are pruned on subsequent staging or consumption. Pending storage is limited to 128 entries; restart clears it.
- Payment requires a separate approval.
- Final runs re-check critical details; discrepancies must stop the operation.
- Final tools return an explicit outcome. `confirmed` requires site confirmation text and, for booking/payment, a reference. Missing or contradictory evidence yields `unconfirmed`.
- Doctor URLs are restricted to HTTPS prodoctorov.ru subdomains; payment URLs require HTTPS.
- Remote error bodies are not returned to callers.
- TinyFish responses require a successful HTTP status, a `COMPLETED` envelope, no non-null error, and a structured result. The HTTP timeout includes 30 seconds of headroom above the configured timeout or agent budget, whichever is larger. Uncertain requests are not retried automatically.
- Search validates collection and Boolean types, filters invalid doctor names/URLs, and enforces MAX_DOCTORS locally.

## Local tests
- Verified on 2026-12-30 with Python 3.12.16, mcp 1.29.0 and httpx 0.28.1.
- `python -m compileall -q server.py tests` — passed.
- `python -m unittest discover -s tests -v` — 46 tests passed.

Tests use the real FastMCP SDK, without a FastMCP stub. The stdio test starts a real subprocess and checks initialization, tool discovery, schemas, tool dispatch and shutdown. External browser/API responses are fake; workflow and transport tests do not call TinyFish. They cover incomplete/mismatched preparations, final evidence, token lifecycle and malformed transport/search results.

The result above is a local run. GitHub Actions tests this branch on Python 3.11 and 3.12; the current commit's CI result is recorded in the pull request checks.

## Not live-verified
- No TinyFish API key or authenticated profile was configured for this verification.
- Real TinyFish API calls with an account key.
- Browser Context Profile authorization/expiry.
- Live booking, cancellation or payment on ProDoctorov.
- Current website UI and payment-provider handoff.
- End-to-end installation in a desktop MCP client.
- A configured cloud ChatGPT connection, via a private [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) to stdio/HTTP or a separately deployed HTTPS MCP endpoint. Neither path was tested. Public plugin distribution requires a public HTTPS endpoint.

## Residual risks
TinyFish is a third-party browser processor. Personal data, session state, page contents and form data may be processed outside the local machine. Review provider retention and contractual terms before sending personal data. Confirmation tokens live in process memory and disappear on server restart. Preparation and finalization are separate runs, so site state may change. Local validation cannot prove that the external browser agent obeyed every instruction or that its reported site evidence is genuine. No real booking, cancellation or payment was performed in this verification. This MVP is not security-certified.
