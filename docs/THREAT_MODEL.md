# PaySplit threat model

The December 12, 2026 review covers the FastAPI assessment backend, its PostgreSQL state, durable dispatcher and configured sandbox integrations. It uses the OWASP API Security Top 10 for API risk coverage, ASVS 5.0 for control objectives and STRIDE for trust-boundary analysis. The review does not assert an ASVS assurance level. [OWASP API Security Top 10](https://api-security.owasp.org/) · [OWASP ASVS](https://asvs.owasp.org/) · [Microsoft STRIDE](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)

## Assets and boundaries

| Boundary | Assets and principals | Controls and remaining evidence |
| --- | --- | --- |
| Client → Supabase Auth → PaySplit | Anonymous visitors, account owners, separate administrator scope, JWTs, recovery sessions | Supabase owns credential and session issuance. PaySplit validates tokens and checks local ownership and administrator authorization. Provider-side rate limits and recovery policy require separate evidence. |
| PaySplit → PostgreSQL | Customer identity links, beneficiary data, collection accounts, ledger, outbox, provisioning guards | Restricted runtime role, owner-scoped queries, uniqueness constraints, row locks, integer minor units and immutable ledger controls. Backups, restore exercises and runtime-role grants need operations review before real-money use. |
| Provider → public webhook → worker | Signing secrets, event identity, transaction references, derived KYC and payment state | Raw body signature verification, 256 KiB request cap, unique event keys and authenticated provider read-back. Flutterwave records evidence only. HePaid requires a credit attributable to the specific pay-in before allocation. |
| Worker → providers | Test payment keys, provider status, synthetic KYC data, SMTP credentials | Fixed or configuration-controlled provider origins, bounded requests, redacted errors, no real funds. Aggregate balance and request acceptance provide insufficient settlement evidence. |
| GitHub Actions → Vercel → dispatch | Source integrity, deploy configuration, dispatch secret, worker lease | Bounded claims and persistent leases. Scheduler live verification remains separate from local tests. Production dispatch remains paused. |

## STRIDE and control coverage

| Threat | Where it matters | OWASP and ASVS control area | Assessment evidence or gap |
| --- | --- | --- | --- |
| Spoofing | JWT subject, scheduler identity, provider event sender | API2, API8 · authentication, tokens, service-to-service authentication | Signed JWT and raw webhook checks. Supabase and provider callback evidence varies by integration. |
| Tampering | Ownership fields, provider amounts, pay-in and transfer states | API1, API3, API10 · authorization, validation, business logic | Owner-scoped queries and reference, amount and recipient checks on supported reconciliation paths. See the security report for funding and savings holds. |
| Repudiation | Replayed events, duplicate execution, uncertain provider replies | API6, API10 · business logic, security logging | Unique references, durable jobs and ledger audit trail. Email delivery ambiguity remains. |
| Information disclosure | Exceptions, exports, SMTP, deployment logs | API3, API8 · data protection, secure communication, error handling | Masked accounts, private exports, validation error filtering and credential scanning. Hosted log and backup access require ongoing controls. |
| Denial of service | Large bodies, open endpoints, provider quota, pool contention | API4, API6 · validation, resource limits, resilience | Webhook cap and bounded pagination. Application-wide request budgets, edge rate-limit evidence and pool saturation tests are incomplete. |
| Elevation of privilege | Administrator actions, job invocation, customer objects | API1, API5 · access control, configuration | Owner and administrator checks; local regression scope is enumerated in the test inventory. |

API7 (SSRF) review covers provider URL construction and the local-only recovery callback. API9 (inventory management) uses the exported OpenAPI contract and deployment documentation. Neither an endpoint list nor a framework control mapping establishes production security.
