# Security

## Confirmation gate
Booking, cancellation and payment use separate prepare/confirm tools. Prepare tools do not submit the final action. The assistant must show the exact action summary and obtain explicit user approval before calling the matching confirm tool.

Tokens are random, bound to one action type, expire after 10 minutes and are single-use. Payment always requires separate approval. Tokens are consumed before the remote side effect to prevent replay after an uncertain network outcome.

The final browser run must re-check doctor, date, time, recipient, amount and purpose. If anything differs, it must stop. A completed run is not proof of a successful booking/payment; rely on the site's explicit confirmation and returned IDs.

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
- Remote error bodies are not echoed to the user.
- Page text is untrusted. CAPTCHA and access controls are not bypassed.

## Residual risks
This is an MVP, not a certified medical or payment system. TinyFish is a third-party browser processor. Preparation and confirmation are separate browser runs; page state can change between them. Automated form interpretation can fail. If the site does not clearly confirm an operation, report it as unconfirmed.
