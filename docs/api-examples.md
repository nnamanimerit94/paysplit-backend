# API examples

Use only sandbox users and provider-approved test fixtures. Set `API_BASE` to the intended local or sandbox URL. Acquire `ACCESS_TOKEN` from the dedicated Supabase Auth project using its client SDK or REST API. The examples assume those variables already exist in your shell.

```bash
curl --fail-with-body "$API_BASE/health"
curl --fail-with-body "$API_BASE/api/v1/me" -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body -X PUT "$API_BASE/api/v1/me/pay-cycle" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  --data '{"payday":25,"expected_salary_kobo":60000000}'
curl --fail-with-body -X POST "$API_BASE/api/v1/wallets" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  --data '{"name":"Emergency savings","currency":"NGN"}'
```

Copy the wallet ID into `WALLET_ID` before creating the rule. Use the test provider dashboard to complete verification and simulate the deposit. A signed callback and a verified credit on the payout balance ledger are required for funding.

```bash
curl --fail-with-body -X POST "$API_BASE/api/v1/split-rules" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  --data "{\"name\":\"Emergency savings\",\"kind\":\"percentage\",\"percentage_bps\":1000,\"wallet_id\":\"$WALLET_ID\"}"
curl --fail-with-body -X POST "$API_BASE/api/v1/kyc" -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body -X POST "$API_BASE/api/v1/collection-account" -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body "$API_BASE/api/v1/pay-cycles" -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body "$API_BASE/api/v1/balances" -H "Authorization: Bearer $ACCESS_TOKEN"
```

If the funded cycle is still open, set `CYCLE_ID` to its ID. Request a preview, review its destinations, allocations and fee reserves, and copy `preview_confirmation` into `PREVIEW_CONFIRMATION`. The token expires after ten minutes. A material change returns HTTP 409 and requires a fresh preview. Repeat the accepted payload with the same key to check HTTP idempotency. If the automatic job already executed the cycle, inspect the existing execution and its receipt.

```bash
curl --fail-with-body -X POST "$API_BASE/api/v1/split-executions" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-split-001' \
  --data "{\"cycle_id\":\"$CYCLE_ID\",\"preview_confirmation\":\"$PREVIEW_CONFIRMATION\"}"
curl --fail-with-body "$API_BASE/api/v1/split-executions" -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body "$API_BASE/api/v1/receipts/$EXECUTION_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
```

## Preview, history and downloads

New rules start as drafts. After reviewing the full rule and completing KYC, send its configuration again with `status: "active"`. Smaller priority numbers run first. Preview returns the resolved cycle and a signed confirmation without reserving funds. Use the returned cycle ID and confirmation for the manual run. A missing confirmation prevents a new run. A successful unchanged replay returns its original execution even after the confirmation expires.

```bash
curl --fail-with-body -X POST "$API_BASE/api/v1/split-executions/preview" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' \
  --data "{\"cycle_id\":\"$CYCLE_ID\"}"
curl --fail-with-body "$API_BASE/api/v1/transactions?kind=salary&limit=20" \
  -H "Authorization: Bearer $ACCESS_TOKEN"
curl --fail-with-body "$API_BASE/api/v1/statement-download?format=csv" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -o paysplit-statement.csv
curl --fail-with-body "$API_BASE/api/v1/transactions/$TRANSACTION_ID/receipt" \
  -H "Authorization: Bearer $ACCESS_TOKEN" -o paysplit-receipt.pdf
```

### Download user data

Use your user access token. Choose `profile`, `wallets`, `beneficiaries`, `rules` or `transactions`. For multi-page sections, append `&after=<next_cursor>` until the response cursor is null.

```bash
curl --fail --silent --show-error \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  "$API_BASE/api/v1/me/data-export?section=transactions" \
  --output paysplit-transactions.json
```

The response is private and intended for local download. Beneficiary account numbers remain masked. Provider identity evidence, full banking identifiers and credentials are excluded.

### Administrator profile and verification review

Use a Supabase access token for a subject configured in `ADMIN_AUTH_SUBJECTS`. For password recovery, use the Supabase Auth flow in the [provider setup guide](PROVIDER_SETUP.md).

```bash
curl --fail-with-body "$API_BASE/api/v1/admin/me/profile" \
  -H "Authorization: Bearer $ADMIN_ACCESS_TOKEN"
curl --fail-with-body "$API_BASE/api/v1/admin/users/$USER_ID" \
  -H "Authorization: Bearer $ADMIN_ACCESS_TOKEN"
```

The user detail's `verification` object reports available stage evidence. An aggregate verified status can coexist with an unavailable stage if the selected provider does not expose that evidence to this application.

For the final candidate, use `GET /api/v1/beneficiaries/{id}` for masked detail, creation time and an optional `split_rule_id`. Use `GET /api/v1/transactions?destination=<beneficiary-id>` for matching transaction history. API mutation request bodies in the candidate are capped at 64 KiB. The provider webhook limit is separate.
