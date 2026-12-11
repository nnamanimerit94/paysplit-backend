# Architecture

```mermaid
flowchart LR
    Client --> Auth[Supabase Auth]
    Client --> API[FastAPI]
    Providers --> API
    API --> DB[(PostgreSQL)]
    Scheduler --> Worker[Bounded dispatch]
    Worker --> DB
    Worker --> Providers[Paystack / Dojah / Resend]
```

FastAPI validates provider JWTs and scopes reads and mutations to the authenticated user. PostgreSQL stores collection balances, immutable journals, cycle IDs, executions, provider inbox events, and leased jobs. The API and dispatch endpoint share a single application and database. A scheduler outside the process wakes dispatch. Use a dedicated credential on an external scheduler, or a signed short-lived request if the scheduler stores headers where other database roles can read them.

Ingestion commits a minimal inbox record and a corresponding job before acknowledging a webhook. Dispatch verifies provider results and records finance state under the user lock. The provider network call occurs outside that lock. The finance service only accepts exact matched transfer amounts and recipients and a confirmed fee for settlement.

Local setup uses Compose PostgreSQL. Managed deployment proposes Vercel FastAPI and Supabase PostgreSQL. Use a separate migration role and application role, a TLS connection, and a tested scheduler. Credentials remain local or in the candidate-owned hosting configuration.
