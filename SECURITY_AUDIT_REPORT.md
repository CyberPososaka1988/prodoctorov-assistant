# Security and readiness report

## Implemented
- Public search, profile inspection and availability checks are read-only.
- Personal-account actions require TINYFISH_PROFILE_ID and reuse the user's Browser Context Profile.
- Booking, cancellation and payment have separate prepare/confirm stages.
- Confirmation tokens are random, action-bound, single-use and expire after 10 minutes.
- Payment requires a separate approval.
- Final runs re-check critical details; discrepancies must stop the operation.
- Doctor URLs are restricted to HTTPS prodoctorov.ru subdomains; payment URLs require HTTPS.
- Remote error bodies are not returned to callers.

## Local tests
- python -m py_compile server.py tests/test_server.py — passed.
- python -m unittest discover -s tests -v — 8 tests passed.

Tests use a FastMCP stub if the real runtime is unavailable. They do not prove the real MCP runtime starts or that live ProDoctorov workflows complete.

## Not live-verified
- Real TinyFish API calls with an account key.
- Browser Context Profile authorization/expiry.
- Live booking, cancellation or payment on ProDoctorov.
- Current website UI and payment-provider handoff.
- End-to-end installation in a desktop MCP client.

## Residual risks
TinyFish is a third-party browser processor. Personal data, session state, page contents and form data may be processed outside the local machine. Review provider retention and contractual terms before sending personal data. Confirmation tokens live in process memory and disappear on server restart. Preparation and finalization are separate runs, so site state may change. This MVP is not security-certified.
