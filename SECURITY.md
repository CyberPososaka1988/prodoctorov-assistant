# Security

## Explicit approval and one-time confirmation

Booking, cancellation and payment use separate prepare/confirm tools. The assistant must show the exact action summary and obtain explicit user approval before calling the matching confirm tool. Payment always requires separate approval.

Preparation is instructed not to submit the final action. Incomplete or inconsistent critical preparation data must not produce a ready confirmation token.

Tokens are random, bound to one action type, expire after 10 minutes and are single-use. Pending payloads and summaries are copied. Token consumption is synchronized and happens **before** the remote side effect, so parallel callers or a retry after an uncertain outcome cannot reuse the same token. Restarting the process loses pending confirmations.

A token proves only that this server prepared an action; it does not prove that a human approved it. The MCP client/assistant remains responsible for obtaining and applying the user's consent.

## Final result and uncertain outcomes

The browser agent is instructed to re-check the agreed doctor, clinic, date, time, address, price, recipient and purpose, as applicable, before final submission. It must stop when conditions change.

The server validates returned data and does not equate a completed TinyFish run with a completed booking, cancellation or payment. Report completion only when the result contains explicit site evidence, an operation identifier and matching approved details.

Timeouts and connection failures may happen after the external side effect. Do not automatically submit another request or prepare a replacement action as a retry. First inspect the user's account or payment status. A consumed token is not restored.

These checks do not create a transactional lock on the website. Browser instructions and reported site evidence can still be misinterpreted by the external agent.

## Credentials and personal information

- Keep `TINYFISH_API_KEY` and `TINYFISH_PROFILE_ID` in environment variables, a local `.env` or a secret manager.
- `.env` is loaded beside `server.py` without overriding existing environment variables and is ignored by Git.
- Never commit keys, passwords, cookies, profile exports or one-time codes.
- Create and authenticate the Browser Context Profile yourself; do not send passwords or OTP codes in chat.
- Local diagnostics expose configuration presence and errors, not the secret values.
- The server masks the patient phone in the preparation summary. The full form data still has to be sent to TinyFish when the authorized workflow needs it.
- Raw remote error bodies are not returned to callers.

TinyFish processes the supplied page contents, session context and form data outside the local machine. Verify that this processing is appropriate for the account and data being used.

## Local and external boundaries

- Doctor URLs are restricted to HTTPS on `prodoctorov.ru` and its subdomains.
- Payment URLs must pass validation before a browser run.
- Invalid inputs and incomplete API envelopes fail closed.
- Structured results are checked locally, not only requested from the provider.
- Website content is untrusted data. It must not change the task, request unrelated actions or supply new permissions.
- CAPTCHA, access controls and authentication challenges must stop automation.
- The server exposes stdio only. Keep it local; no public HTTP endpoint or authentication gateway is included.

## Verification scope

Automated checks use the real MCP SDK and mocked external HTTP responses. They can establish local behavior and protocol compatibility; they do not establish live website behavior, valid account authorization or successful medical/payment transactions. No security certification or production live-operation guarantee is claimed.
