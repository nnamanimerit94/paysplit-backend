# PaySplit decisions

## Approved MVP policies

- Monthly pay cycles have unique IDs and use the configured payday in Africa/Lagos, clamped to the last calendar day of short months. Store event timestamps in UTC. Expected salary is a threshold for automatic execution, which also requires confirmed funding and verified KYC.
- Each verified deposit is credited once. Attribute it by provider-paid time, with the earliest partially funded earlier cycle below its threshold eligible to receive late funds. Deposits in a completed nominal cycle remain in available balance. Lock the user and enforce a unique execution per cycle.
- Manual execution requires an authenticated owner, eligible unexecuted cycle, verified KYC, active rules, and sufficient eligible unreserved funds. It shares the automatic execution service.
- Allocate integer kobo. Fixed amounts keep their configured amounts. Basis points cannot total above 10,000. Floor each percentage against eligible gross income and retain the remainder. Reject the entire execution if funds cannot cover it.
- The user bears provider fees. Post a collection-borne inbound fee separately. Reserve a configured conservative transfer fee before dispatch and reconcile it with actual provider evidence. A fee omission or excess holds the reservation for reconciliation.
- Deny payouts when verification is pending, missing, or failed, or the verified tier cap is unavailable. The current configurable sandbox cap applies to the total reserved by a cycle. It is an application policy, with official tier thresholds and windows pending the assessment materials.
- Savings entry moves real collected funds between internal subledger accounts. The savings wallet does not report a provider transfer. Separate provider-backed savings movement and its destination remain open assessment requirements.
- Snapshot the rules and destinations. Commit reservations, transfer intents, and jobs together. Use a stable provider reference per transfer and persist the submission boundary before sending. Query the same reference after ambiguous responses and keep funds reserved until safe to release. Terminal failure is currently recorded and released after verification. Automated resubmission of failed transfers is pending.
- Verify webhook signatures against the raw bytes, retain only essential metadata, deduplicate events, and acknowledge after committing the inbox and its job.

## Evidence gaps and conflicts

The role brief, Project Scope, PRD, and reference API outline are still needed to reconcile provisional API and money policies. Candidate-account checks must establish Paystack deposit-to-payout balance linkage, Dojah NIN/BVN and hosted liveness, actual transfer fees, Resend recipient delivery, and independent Supabase account recovery. Vercel deployment requires authorization and remote scheduler recovery evidence.

## Assessment authorization and current provider decision

The candidate lifted the autonomous implementation hold and authorized Codex and its native specialists within assessment-permitted usage. Local readable copies of the supporting scope documents and assessment rules remain outstanding. Record any explicit restrictions when supplied. Retain this AI assistance disclosure in the handover.

Keep Paystack as the current adapter while the candidate seeks confirmation of test dedicated-account eligibility. The configured test key accessed the balance and balance ledger, while dedicated-account and dedicated-provider reads both returned HTTP 403. Flutterwave Payout Subaccounts is the strongest documented payment fallback because a provider-hosted NGN wallet can receive test funding and fund withdrawals to a bank or another payout wallet. Before a material provider change, verify candidate-account access, virtual-account deposit linkage, signed callbacks, sandbox withdrawal and its transfer IP allowlist implications for free hosting. Monnify documents unsigned sandbox notifications, leaving the required callback authentication open. Ninja remains the KYC fallback subject to acceptance of provider-simulated liveness and a non-real fixture. [Flutterwave payout subaccounts](https://developer.flutterwave.com/docs/payout-subaccount) · [Flutterwave transfer testing](https://developer.flutterwave.com/docs/testing) · [Monnify webhooks](https://developers.monnify.com/docs/webhooks) · [Ninja KYC](https://www.ninja.ng/docs/#testing-hosted-kyc)

## Processed refunds and ambiguous provisioning

Paystack's signed refund callback is a notification. The worker re-verifies a test NGN dedicated-account transaction and looks up processed refunds for its transaction ID, then records the returned refund IDs and amounts. All verified rows in that lookup commit together. Refunds against an unexecuted cycle reduce eligible income and debit only the original deposit's still-available contribution. When funds were committed or do not cover the refund, record the uncovered amount and freeze new disbursement while leaving settled and submitted records intact. The migration adds an append-only refund record. The current flow covers processed refunds and leaves pending provider debits, chargebacks and provider sweeps as release risks until the provider contract and live behavior are verified. [Paystack refunds](https://paystack.com/docs/payments/refunds/) · [Refund API](https://paystack.com/docs/api/refund/)

Provision collection accounts with a durable user-scoped guard committed before contacting the provider. A timeout leaves the guard in reconciliation. A known customer permits read-only recovery of an existing test account. A missing customer result requires investigation. The stable guard was chosen over a lease-based resubmission because payment-side effects can outlive lease expiry.

Flutterwave's documented Payout Subaccount flow uses V3 webhooks. The published V3 static verification header does not establish payload-bound signing for those callbacks. The team needs provider evidence of a supported payload-bound contract before adopting the fallback. The separate V4 account and payout contracts do not establish linkage to V3 subaccounts. [Payout subaccounts](https://developer.flutterwave.com/docs/payout-subaccount) · [V3 webhooks](https://developer.flutterwave.com/docs/webhooks)

## Organizer-supplied HePaid and ZeptoMail

Prioritize HePaid as the payment candidate. Freeze Paystack/Flutterwave troubleshooting while proving the supplied HePaid test product. Keep the existing payment path intact pending linked sandbox evidence and a supported topology. Choose organizer SMTP as the opt-in notification transport and the preferred candidate for Supabase Auth. Keep Resend as the default for compatibility with existing environments. SMTP transport selection and Auth configuration are independent. [Capability and configuration evidence](HEPAID_FEASIBILITY.md)

## PRD v1.2 and role-specific scope

The candidate supplied readable PRD v1.2 and Project Scope v0.1 extracts. The later role-specific material reports organizer-provided HePaid and ZeptoMail access. This differs from the general Scope §§8–9, which assigns all sandbox provisioning to candidates and says no keys are issued. Treat the supplied credentials as a role-specific exception pending confirmation. Ask Talent Nation for the canonical OpenAPI, permitted fixture list and HePaid simulator API or documented manual path. Do not copy the credential-bearing role brief into Git.

PRD FR-14–20 supersedes the provisional whole-split rejection behavior. Select active rules in priority order, then by creation time and stable ID, calculate percentages from original eligible pay-in income, skip individually unaffordable allocations, and continue. Goals are internal ledger destinations under FR-09–11. Keep the provider holding the underlying cash, preserve a strict collected-funds gate, and avoid opening a provider wallet for every goal. Wallet-to-salary return remains gated on approved operating-model support. Admin simulator handoff records intent and reconciles only confirmed incoming provider funds.

The general Scope mentions alternate bank-link rails. PRD §6.2 excludes linking a personal account as an alternate salary-funding source. PaySplit uses only a dedicated salary collection account and prevents withdrawals or debits from an external user account. Preserve the distinction between a verified test pay-in and a production salary.

The selected Prembly adapter uses only provider test credentials, allowlisted Supabase test identities, and approved sandbox fixtures. Separate face-bound registry and liveness results are mandatory. Store provider references and status only. Dojah remains available as the default hosted flow pending confirmed provider access. Real sandbox response compatibility still needs verification.

### December 11 requirements reconciliation

The PRD identifies wallets as internal goals. An internal ledger allocation moves an existing claim on provider-backed funds and creates no salary income. Live custody evidence still requires showing the linked settlement balance and confirming the role brief's expected savings movement. Wallet-to-salary returns (FR-11) are conditional on provider support.

Organizer clarification remains open for the canonical OpenAPI outline, tier names and limits, authoritative salary identification criteria, international market coverage, fee and rounding policy where provider behavior differs, and FR-11. The role brief supplies HePaid and SMTP sandbox access while the general Scope describes candidate-owned provider credentials. The actual ZeptoMail sender authorization is unverified. The sandbox adapter's fixture verification cannot be represented as a production KYC or regulatory decision.


### First hosted verification boundary

Use the stable Vercel Production domain for the assessment sandbox with Production-only configuration. The first public deployment matched the published contract. Preserve role separation when investigating hosted activity. Read-only statement counters under the migration login confirmed that the restricted role served readiness, following a permission denial when the runtime role queried the extensions schema. Keep the HePaid callback, verified-tier cap, application SMTP and scheduler dependent on their separate sandbox prerequisites. [Verification](progress.md#first-vercel-production-verification) · [Runbook](deployment.md)


### HePaid test product and funding source

Keep the organization-balance virtual-account path used by the implementation. HePaid's documented simulator example describes a Wema wallet. Confirm the separate dedicated-account topology before running the simulator against a PaySplit-issued account. Approval for a wallet topology would be a material integration change. The admin test endpoint records and matches the same provider-confirmed deposit. It has no authority to invent a credit. The approved tier cap and observed fee rule remain explicit gates. [HePaid release checklist](HEPAID_FEASIBILITY.md#candidate-checklist-for-the-first-hosted-hepaid-settlement)

### Payment fallback after the HePaid console blocker

Keep Flutterwave v4 as the leading independent feasibility candidate. Paystack is the smallest code path if its Test Bank entitlement is enabled. Monnify sandbox lacks signed callbacks under the documented contract. Provider access, signed release behavior and a single linked DVA-to-payout run must be confirmed before any routing change. The ledger, KYC gates and both current payment adapters remain in place. [Comparison and acceptance gates](PAYMENT_FALLBACK.md)

The candidate confirmed HePaid self-registration is closed. Suspend further HePaid investigation until access changes, retain its implementation and credentials, and prepare Flutterwave v4 as the approved fallback investigation. Add evidence reads before writes. A wallet balance alone cannot bind a verified charge to payout funds. The running financial path stays gated pending candidate credentials and a linked sandbox result.

Squad remains a documented fallback candidate without verified independent end-to-end eligibility. Unauthenticated middleware responses do not establish simulator availability for an entitled merchant. Obtain sandbox access, fixtures and linked wallet-to-payout evidence before introducing another adapter. [Squad verification](PAYMENT_FALLBACK.md#squad-endpoint-and-enrollment-verification)

HePaid remains viable for API-first provisioning and verification investigation despite console access limits. A positive shared Test balance is provider liquidity and cannot satisfy the salary-funded invariant. Keep the existing topology until the approved simulator rail is known. An authenticated polling option requires an explicit evidence source and assessor approval if signed delivery remains unavailable. [API-only evidence](HEPAID_FEASIBILITY.md#read-only-reinvestigation-after-the-api-only-lead)

### HePaid is primary again

Keep the existing organization-balance DVA topology while the candidate investigates synthetic identity and simulator support. The single authorized create returned 422 and the exact reference returned 404. Preserve the reconciliation guard. Flutterwave remains an unchanged fallback. Treat authenticated polling as a proposed evidence mechanism with explicit provenance and shared financial validation. [Phase outcome](HEPAID_FEASIBILITY.md#primary-integration-and-single-approved-dva-attempt)

For future HePaid HTTP errors, retain the sanitized projection after HTTPX buffers the response. Keep the original candidate guard and historical 422/404 evidence. No corrected operation will be submitted until a HePaid-accepted Test fixture and an explicit guarded transition are approved. [Validation and recovery design](HEPAID_FEASIBILITY.md#resolving-the-hepaid-creation-rejection)

## December 12 defensive audit funding hold

The local worker requires provider-attributable proof of a spendable pay-in before recording a HePaid salary credit. The available merchant balance is shared and supplies no transaction-level confirmation. Provider-backed wallet credits also require verifiable finality and fee fields before submission or settlement. Hold both operations while the evidence is unavailable. Keep existing signed event ingress, bank transfer reconciliation, refund verification and durable audit history.

### Bind reviewed manual splits to execution

FR-18 asks users to review the expected allocations before confirming. The previously published API returned a preview, then accepted a separate execution without checking that its plan matched. The local candidate signs the resolved owner, cycle, account, funding and tier state plus rules, destinations, allocations and fee reserves. Its ten-minute confirmation contains an expiry and HMAC, and the preview reveals only masked bank details. The execution compares the confirmed state after locking the user and collection account. Changed state returns HTTP 409 before reservation, execution inserts or financial jobs. Idempotency checks run first so successful retries, including accepted requests from the previous contract, still return their original execution. A request without a confirmation cannot start a new manual run. Automatic runs keep their existing checks and do not require confirmation. The candidate needs a dedicated `SPLIT_PREVIEW_SECRET` before publication.
