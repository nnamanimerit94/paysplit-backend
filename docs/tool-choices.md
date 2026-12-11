# Tool choices

| Area | Choice and trade-off |
|---|---|
| API | Python, FastAPI and Pydantic for typed request validation and generated OpenAPI. Django would provide a larger application framework. |
| Database | PostgreSQL, SQLAlchemy and Alembic for row locks, uniqueness, auditable migrations and short atomic transactions. SQLite is useful for smoke tests and lacks equivalent locking evidence. |
| Work queue | PostgreSQL inbox/outbox with leases. Redis or a broker adds a second system and requires handling the database-to-broker commit boundary. |
| Auth | Supabase manages password storage, recovery and sessions. FastAPI validates asymmetric JWTs and checks ownership itself. Default SMTP limits independent testing. Firebase is a fallback. |
| Money | Paystack has documented NGN virtual accounts and test payouts. The candidate test account must prove a deposit funds the balance used for payouts. Flutterwave is a fallback subject to equivalent proof. |
| KYC | Dojah hosted verification minimizes identity data held by PaySplit. Sandbox liveness needs account proof. |
| Email | Resend test mail and idempotency support fit low volume. A verified sender domain is needed for broader recipient delivery. |
| Deployment | Vercel Hobby is the candidate API host, Supabase is the durable database, and a separate tick drives jobs. Native Hobby cron timing is limited. |
| Verification | pytest for local cases, real PostgreSQL for transaction races, provider sandboxes for external effects. Injected HTTP responses exercise parsing and failures separately. |
