# Security

## Confirmation gate
Booking, cancellation and payment use separate prepare/confirm tools. Prepare tools do not submit the final action. The assistant must show the exact action summary and obtain explicit user approval before calling the matching confirm tool.

Tokens are random, bound to one action type, expire after 10 minutes and are single-use. Payment always requires separate approval. Tokens are consumed before the remote side effect to prevent replay after an uncertain network outcome.

Preparation checks required nonempty details locally before issuing a token. Booking compares the requested date, time and patient name and generates the displayed phone mask locally. Cancellation requires exactly one match; a visible appointment ID is preserved. Payment requires merchant, amount, currency, purpose and method, with amount/purpose matching the request.

The final browser run must re-check doctor, date, time, recipient, amount and purpose. If anything differs, it must stop. A completed run is not proof of a successful booking/payment; rely on the site's explicit confirmation and returned IDs.

The top-level final status is `confirmed`, `unconfirmed`, `changed`, `blocked` or `not_completed`. `confirmed` requires `site_confirmed=true`, nonempty site confirmation text and a booking/payment reference; cancellation may have an empty reference. Contradictory or missing evidence is `unconfirmed`. After an uncertain result or transport error, inspect the actual account/payment state before preparing another attempt.

## Credentials
- Store TINYFISH_API_KEY and TINYFISH_PROFILE_ID in environment variables or a secret manager.
- Never commit keys, passwords, cookies, profile exports or one-time codes.
- Create and authenticate the Browser Context Profile yourself.
- Do not send passwords or OTP codes in chat.

## Data processing
Authenticated actions send form data and page content to TinyFish. This is not local-only processing. Review provider retention, access, subprocessors and contractual terms before sending personal data.

## Technical controls
- HTTPS-only doctor URLs restricted to prodoctorov.ru and its subdomains.
- HTTPS-only payment URLs; no URL credentials or nonstandard ports.
- Confirmation tokens are in process memory and disappear on restart.
- Deadlines use a monotonic clock. Expired pending entries, including patient payloads, are removed on the next stage/consume operation; there is no background expiry timer. At most 128 entries are retained.
- Remote error bodies are not echoed to the user.
- TinyFish must return a successful HTTP status, `status=COMPLETED`, no non-null `error`, and an object result (directly or JSON-encoded). HTTP waiting includes 30 seconds of completion headroom; requests are not automatically retried.
- Page text is untrusted. CAPTCHA and access controls are not bypassed.

## Residual risks
This is an MVP, not a certified medical or payment system. TinyFish is a third-party browser processor. Preparation and confirmation are separate browser runs; page state can change between them. Automated form interpretation can fail. Browser restrictions and re-checks remain mandatory instructions to that external agent; local tests cannot prove its compliance or independently authenticate its reported site evidence. If the site does not clearly confirm an operation, report it as unconfirmed.
