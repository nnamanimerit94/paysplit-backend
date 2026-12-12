# Architecture

```mermaid
flowchart LR
    Client --> Auth[Supabase Auth]
    Client --> API[FastAPI on Vercel]
    API --> DB[(Restricted PostgreSQL connection)]
    Prembly[Prembly sandbox] --> API
    HePaid[HePaid sandbox] --> API
    Flutterwave[Flutterwave sandbox] --> API
    Scheduler[GitHub Actions] --> Worker[Authenticated bounded dispatcher]
    Worker --> DB
    Worker --> HePaid
    Worker --> ZeptoMail[ZeptoMail SMTP]
```

FastAPI validates Supabase JWTs and checks customer ownership in its queries. The API and dispatcher use the same PostgreSQL database with a restricted runtime role. The Supabase Data API stays disabled. PostgreSQL stores customer resources, cycle identities, collection balances, immutable journals, execution snapshots, provider events and leased jobs. Alembic runs with separate migration privileges.

Webhook handlers verify signatures before recording a minimal event. Financial event processing separately verifies provider state. The worker makes provider calls outside financial locks and reconciles using stable references. HePaid remains primary, with candidate-attributable funding and savings finality holds. Flutterwave remains evidence-only. The application keeps internal money as integer kobo and records each state change using balanced journal postings.

The final local candidate signs manual previews and checks them under the existing execution locks before it reserves funds. Automatic allocation uses its existing eligibility and cycle checks. The candidate also bounds PostgreSQL connections per application process. See [engineering decisions](decisions.md) and [security evidence](SECURITY_TEST_REPORT.md).

The deployed probe-only dispatcher was verified with an inert job and an unchanged financial queue. GitHub cron delivery remains unverified and opt-in stays false. The held notification stays isolated. Full payment and scheduler limitations are in the [requirements matrix](requirements-matrix.md).
