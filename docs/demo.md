# PaySplit assessment demo

Aim for four minutes. Use the candidate's provider test accounts, provider-approved fixtures and a test mailbox. Prepare the signup, password reset and verification sessions before recording if email or provider processing can take longer than the recording window. Use only actual responses and sanitized provider records. Keep terminal input, headers, keys, full account numbers, identity data and email addresses off the recording.

## Before recording

- Run the setup, migration and test commands from the [README](../README.md). Confirm which checks ran against PostgreSQL.
- Set `PAY_SPLIT_URL` to the authorized deployed API or a local base URL for a development walkthrough. Run `curl -fsS "$PAY_SPLIT_URL/health"`, `curl -fsS "$PAY_SPLIT_URL/ready"` and `curl -fsS "$PAY_SPLIT_URL/openapi.json" -o /tmp/paysplit-openapi.json`. Record whether these checks used the deployed or local environment.
- Confirm that the provider dashboards are in test mode, the HTTPS callback routes are accessible, and the scheduler actually processes due jobs. Follow the [deployment checks](deployment.md). Use a separate cycle for the manual-execution example if the automatic job has already executed the salary cycle.
- Prepare one optional timeout or retry example from automated tests. Keep its synthetic provider responses identified as failure injection.

## 3–5 minute recording

| Time | What to show | Evidence to capture |
| --- | --- | --- |
| 0:00–0:35 | Introduce the backend and show OpenAPI. Sign in through the managed provider, then call `GET /api/v1/me`. | Successful session and authenticated response with secrets hidden. |
| 0:35–1:10 | Start or resume hosted KYC and show `GET /api/v1/kyc` after the signed provider result. | Provider test event and API status. If the API still holds the user at pending, show that status and state what evidence is missing. |
| 1:10–1:55 | Show the collection account, configure the pay cycle, and create a wallet, a beneficiary and fixed and percentage split rules. | Owned API resources, masked account details and integer kobo amounts. |
| 1:55–2:45 | Send an approved demo-bank deposit to the test collection account. Open `GET /api/v1/pay-cycles` and inspect automatic execution when the cycle is eligible. | Sanitized provider reference, callback receipt, verified funding status and execution status. |
| 2:45–3:30 | Open balances, the execution receipt and ledger statements. Follow the beneficiary transfer reference in the provider dashboard. | Available and reserved amounts, settled transfer status, fees and savings balance. State explicitly if the savings amount is an internal allocation and identify any unresolved provider movement requirement. |
| 3:30–4:15 | Show duplicate protection by repeating a manual request with the same idempotency key and exact body on a fresh eligible cycle, or by viewing a provider replay that generated no second credit. | One execution ID or one deposit credit and the unchanged ledger. |
| 4:15–4:45 | Explain the transaction and recovery path. | A signed callback enters the inbox, PostgreSQL commits the reservation and durable job, and the worker reconciles the outcome by stable reference. |

For the allocation walkthrough, ₦600,000 is 60,000,000 kobo. A 10% rule plus fixed amounts of ₦100,000, ₦50,000 and ₦200,000 allocates ₦410,000. That leaves ₦190,000 before fees. Use only amounts supported by the provider's sandbox and the configured verification tier for live calls.

## Handoff evidence

Record the actual base URL, commit SHA, timestamp in Africa/Lagos, completed steps and any blocked steps. Include sanitized callback, pay-in and transfer references only when observed. For scheduler recovery, note a due job that survived a missed tick or restart and show its resulting single settlement. Confirm that the video runs for 3–5 minutes and that secrets and identity data remain outside the frame.

## Verified fallback walkthrough

Use the final 3:44 local evidence cut. It has synthetic narration. Replace the voice track if the assessment requires candidate narration. Keep credentials, tokens, identity numbers and full account references outside the recording.

| Time | Show |
| --- | --- |
| 0:00–0:45 | Hosted health, readiness and OpenAPI parity. |
| 0:45–1:20 | Genuine protected reads, customer admin denial and verified Prembly sandbox KYC. |
| 1:20–2:10 | Integer-kobo example and PostgreSQL protections backed by local regression. |
| 2:10–3:20 | The HePaid Test account attempt and the separate Flutterwave evidence. Label the 422 and unmatched balance explicitly. |
| 3:20–4:00 | Signed inbox design, negative verification, isolated transactional inbox confirmation and verified direct dispatcher isolation, pending GitHub scheduled wake-up and blocked salary funding. |

Use the [readiness evidence](progress.md) when updating the script. Show a successful deposit or payout only if it has been independently verified.

## Final submission checklist

- [ ] Confirm the reviewer can access the [repository](https://github.com/nnamanimerit94/paysplit-backend) and identify release `a05622ac`.
- [ ] Open the [live API](https://paysplit-backend-three.vercel.app), then check the links to Swagger, health and readiness. Include the [OpenAPI download](https://paysplit-backend-three.vercel.app/openapi.json) and [API examples](api-examples.md).
- [ ] Include the [tool-choice writeup](tool-choices.md), [requirements matrix](requirements-matrix.md) and [security report](SECURITY_TEST_REPORT.md).
- [ ] Watch the full 3–5-minute narrated video. Verify audible narration, readable evidence and reviewer access to the final file. The prepared evidence cut uses synthetic narration. Confirm the assessment's voice requirement before upload.
- [ ] Show the successful password recovery evidence. Keep hosted scheduled wake-up, signed provider delivery and salary-funded settlement labeled as pending or blocked. Show confirmed isolated application mail delivery separately.
- [ ] Check that the video and submission exclude tokens, recovery URLs, test credentials, private notes and personal identity data. Verify the submission receipt before December 12, 2026 at 13:19 WAT.
