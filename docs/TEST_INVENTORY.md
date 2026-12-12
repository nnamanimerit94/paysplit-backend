# Automated test inventory

Each group identifies a source function. Bracketed pytest case identifiers are preserved below. Expected checks are taken from source assertions and exception contexts. Operation names identify calls made directly by the test. Setup helpers remain linked through the test source. The run used a disposable local PostgreSQL 18 database. Some modules use SQLite, signed synthetic fixtures or controlled provider responses. Live provider checks are recorded in the security report.

## test_admin.py

Administrator authorization and audit. SQLite, deterministic local auth fixture.

Implementation imports `app.config`, `app.db`, `app.main`, `app.models`.

Module fixtures `system`.

### [test_admin_access_and_oversight_masks_bank_numbers](../tests/test_admin.py#L65)

- Inputs and fixtures `system`.
- Operations `client.get`, `client.get(f'{PATH}/users/{user_id}', headers=admin).json`, `client.get(f'{PATH}/users/{user_id}/beneficiaries', headers=admin).json`, `client.get(f'{PATH}/users?search=salary', headers=admin).json`, `len`, `overview.json`, `str`.
- Expected checks `client.get(f'{PATH}/overview').status_code == 401` · `client.get(f'{PATH}/overview', headers=regular).status_code == 403` · `client.get(f'{PATH}/users/{user_id}', headers=regular).status_code == 403` · `client.get(f'{PATH}/users/{user_id}/beneficiaries', headers=regular).status_code == 403` · `client.get(f'{PATH}/salary-transactions', headers=regular).status_code == 403` · `overview.status_code == 200` · `overview.json() == {'registered_users': 2, 'verified_users': 1, 'unverified_users': 1, 'gross_confirmed_salary_kobo': 0, 'refunded_salary_kobo': 0, 'currency': 'NGN'}` · `len(users) == 1` · `users[0]['id'] == str(user_id)` · `users[0]['salary_test_eligible'] is True` · `details['collection_account']['account_last_four'] == '0009'` · `'account_number' not in details['collection_account']` · `beneficiaries[0]['account_last_four'] == '0012'` · `'account_number' not in beneficiaries[0]`.
- Observed `test_admin_access_and_oversight_masks_bank_numbers` passed.

### [test_admin_self_profile_audits_changes_through_both_entry_points](../tests/test_admin.py#L90)

- Inputs and fixtures `system`.
- Operations `all`, `any`, `client.get`, `client.get(path, headers=admin).json`, `client.put`, `db.session`, `len`, `select`, `select(Job).where`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'admin_profile_audit')).all`, `set`.
- Expected checks `client.put(path, headers=regular, json=payload).status_code == 403` · `client.get(path, headers=admin).json()['first_name'] is None` · `client.put(path, headers=admin, json=payload).status_code == 200` · `client.put(path, headers=admin, json=payload).status_code == 200` · `client.put('/api/v1/me/profile', headers=admin, json=new_profile).status_code == 200` · `client.get(path, headers=admin).json()['first_name'] == 'Changed'` · `len(events) == 2` · `all((event.status == 'done' and set(event.payload) == {'actor_id', 'changed_fields'} for event in events))` · `any((event.payload['changed_fields'] == ['first_name'] for event in events))`.
- Observed `test_admin_self_profile_audits_changes_through_both_entry_points` passed.

### [test_admin_verification_stages_require_persisted_evidence](../tests/test_admin.py#L109)

- Inputs and fixtures `system`.
- Operations `Job`, `KycCheck`, `client.get`, `client.get(path, headers=admin).json`, `db.session.begin`, `session.add`, `session.flush`, `str`.
- Expected checks `client.get(path, headers=admin).json()['verification']['liveness_status'] == 'unavailable'` · `client.get(path, headers=admin).json()['verification'] == {'provider': 'prembly', 'identity_status': 'verified', 'liveness_status': 'verified'}`.
- Observed `test_admin_verification_stages_require_persisted_evidence` passed.

### [test_salary_handoff_cannot_mint_funds_or_match_twice](../tests/test_admin.py#L124)

- Inputs and fixtures `system`, `monkeypatch`.
- Operations `PayIn`, `client.get`, `client.get(f"{route}/{run['id']}", headers=admin).json`, `client.get(f'{PATH}/salary-transactions?status=confirmed', headers=admin).json`, `client.post`, `client.post(route, json=data, headers=admin).json`, `client.post(route, json=data, headers={**admin, 'Idempotency-Key': 'another-request'}).json`, `client.put`, `datetime.now`, `db.session.begin`, `first.json`, `func.count`, `linked.json`, `monkeypatch.setenv`, `select`, `session.add`, `session.get`, `session.scalar`, `str`, `timedelta`.
- Expected checks `client.post(route, json=data, headers=regular).status_code == 403` · `client.post(route, json=data, headers=admin).status_code == 503` · `first.status_code == 202` · `run['status'] == 'awaiting_provider'` · `run['confirmed_pay_in_id'] is None` · `run['provider_submission'] == 'manual_sandbox_handoff'` · `client.post(route, json=data, headers=admin).json()['id'] == run['id']` · `client.post(route, json={**data, 'amount_kobo': AMOUNT + 1}, headers=admin).status_code == 409` · `client.put(matching, json={'provider_reference': 'test-credit'}, headers=admin).status_code == 409` · `linked.status_code == 200` · `linked.json()['status'] == 'provider_confirmed'` · `client.put(matching, json={'provider_reference': 'test-credit'}, headers=admin).status_code == 200` · `client.put(other_link, json={'provider_reference': 'test-credit'}, headers=admin).status_code == 409` · `detail['confirmed_salary']['amount_kobo'] == AMOUNT` · `detail['confirmed_salary']['associated_cycle_execution'] is None` · `client.get(f'{PATH}/salary-transactions?status=confirmed', headers=admin).json()['items'][0]['provider_reference'] == 'test-credit'` · `session.scalar(select(func.count(PayIn.id))) == 0` · `session.scalar(select(func.count(Journal.id))) == 0` · `session.get(CollectionAccount, account_id).available_kobo == 0`.
- Observed `test_salary_handoff_cannot_mint_funds_or_match_twice` passed.

### [test_salary_test_checks_kyc_and_active_account](../tests/test_admin.py#L167)

- Inputs and fixtures `system`.
- Operations `client.post`, `db.session`, `db.session.begin`, `func.count`, `rejected.json`, `select`, `select(func.count(Job.id)).where`, `session.get`, `session.scalar`, `str`.
- Expected checks `rejected.status_code == 409` · `rejected.json()['detail']['code'] == 'verification_required'` · `rejected.status_code == 409` · `rejected.json()['detail']['code'] == 'active_collection_account_required'` · `session.scalar(select(func.count(Job.id)).where(Job.kind == 'admin_salary_test')) == 0`.
- Observed `test_salary_test_checks_kyc_and_active_account` passed.

## test_api.py

HTTP authorization and API contract. SQLite request fixtures, deterministic local JWTs and an isolated PostgreSQL pool test.

Implementation imports `app.config`, `app.db`, `app.main`, `app.models`.

Module fixtures `signing_key`, `client`, `headers`.

### [test_health_readiness_and_openapi](../tests/test_api.py#L67)

- Inputs and fixtures `client`.
- Operations `Settings`, `TestClient`, `client.get`, `client.get('/health').json`, `client.get('/openapi.json').json`, `client.get('/ready').json`, `create_app`, `index.headers['content-type'].startswith`, `no_db.get`, `schema['paths']['/api/v1/webhooks/{provider_name}']['post'].get`.
- Expected checks `client.get('/health').json() == {'status': 'ok'}` · `client.get('/ready').json() == {'status': 'ready'}` · `schema['paths']['/api/v1/me']['get']['security'] == [{'HTTPBearer': []}]` · `schema['paths']['/api/v1/split-executions']['post']['security'] == [{'HTTPBearer': []}]` · `schema['paths']['/api/v1/webhooks/{provider_name}']['post'].get('security') is None` · `'/api/v1/internal/dispatch' not in schema['paths']` · `index.status_code == 200` · `index.headers['content-type'].startswith('text/html')` · `'<h1>PaySplit API</h1>' in index.text` · `'text/html' in schema['paths']['/']['get']['responses']['200']['content']` · `no_db.get('/health').status_code == 200` · `no_db.get('/ready').status_code == 503` · `f'href="{path}"' in index.text`.
- Observed `test_health_readiness_and_openapi` passed.

### [test_mutation_body_limit_rejects_before_validation](../tests/test_api.py#L87)

- Inputs and fixtures `client`, `headers`.
- Operations `client.post`, `headers`, `result.json`.
- Expected checks `result.status_code == 413` · `result.json() == {'detail': 'Request body too large'}`.
- Observed `test_mutation_body_limit_rejects_before_validation` passed.

### [test_mutation_body_limit_counts_stream_chunks_without_content_length](../tests/test_api.py#L93)

- Inputs and fixtures set up in the test body.
- Operations `ApiRequestBodyLimit`, `asyncio.run`, `iter`, `next`, `pytest.fail`, `responses.append`.
- Expected checks `responses[0]['status'] == 413`.
- Observed `test_mutation_body_limit_counts_stream_chunks_without_content_length` passed.

### [test_mutation_body_limit_preserves_valid_body_across_stream_chunks](../tests/test_api.py#L117)

- Inputs and fixtures set up in the test body.
- Operations `ApiRequestBodyLimit`, `asyncio.run`, `iter`, `len`, `next`, `pytest.fail`, `receive_body`.
- Expected checks `await receive_body() == {'type': 'http.request', 'body': first + last, 'more_body': False}`.
- Observed `test_mutation_body_limit_preserves_valid_body_across_stream_chunks` passed.

### [test_body_limit_preserves_bodyless_kyc_start](../tests/test_api.py#L142)

- Inputs and fixtures `client`, `headers`, `monkeypatch`.
- Operations `client.post`, `headers`, `monkeypatch.setattr`, `monkeypatch.setenv`, `response.json`, `str`, `uuid4`.
- Expected checks `response.status_code == 202` · `response.json() == {'provider': 'prembly', 'status': 'verified'}` · `kind == 'bvn' and number == '00000000000'`.
- Observed `test_body_limit_preserves_bodyless_kyc_start` passed.

### [test_invalid_claims_are_rejected](../tests/test_api.py#L172)

- Inputs and fixtures `client`, `headers`, `overrides`.
- Operations `client.get`, `headers`, `pytest.mark.parametrize`.
- Expected checks `response.status_code == 401` · `response.headers['WWW-Authenticate'] == 'Bearer'`.
- Observed `test_invalid_claims_are_rejected[overrides0]` passed, `test_invalid_claims_are_rejected[overrides1]` passed, `test_invalid_claims_are_rejected[overrides2]` passed, `test_invalid_claims_are_rejected[overrides3]` passed, `test_invalid_claims_are_rejected[overrides4]` passed, `test_invalid_claims_are_rejected[overrides5]` passed.

### [test_missing_and_invalid_signature_are_rejected](../tests/test_api.py#L178)

- Inputs and fixtures `client`, `headers`.
- Operations `'.'.join`, `client.get`, `headers`, `token.split`.
- Expected checks `client.get('/api/v1/me').status_code == 401` · `response.status_code == 401`.
- Observed `test_missing_and_invalid_signature_are_rejected` passed.

### [test_invalid_jwt_headers_reject_without_disclosing_token](../tests/test_api.py#L188)

- Inputs and fixtures `client`, `signing_key`, `token_kind`.
- Operations `client.get`, `jwt.encode`, `pytest.mark.parametrize`.
- Expected checks `response.status_code == 401` · `response.headers['WWW-Authenticate'] == 'Bearer'` · `token not in response.text`.
- Observed `test_invalid_jwt_headers_reject_without_disclosing_token[malformed]` passed, `test_invalid_jwt_headers_reject_without_disclosing_token[unknown_key]` passed, `test_invalid_jwt_headers_reject_without_disclosing_token[unsupported_algorithm]` passed.

### [test_key_service_outage_fails_closed](../tests/test_api.py#L201)

- Inputs and fixtures `client`, `headers`, `monkeypatch`.
- Operations `client.get`, `headers`, `httpx.ConnectTimeout`, `httpx.Request`, `monkeypatch.setattr`.
- Expected checks `response.status_code == 503` · `'fixture outage' not in response.text`.
- Observed `test_key_service_outage_fails_closed` passed.

### [test_owned_wallet_lifecycle_and_pagination](../tests/test_api.py#L211)

- Inputs and fixtures `client`, `headers`.
- Operations `client.delete`, `client.get`, `client.get('/api/v1/me', headers=other).json`, `client.get('/api/v1/me', headers=owner).json`, `client.get('/api/v1/wallets', headers=other).json`, `client.get('/api/v1/wallets?limit=1', headers=owner).json`, `client.get(f"/api/v1/wallets?limit=1&after={page['next_cursor']}", headers=owner).json`, `client.post`, `client.put`, `client.put(path, json={'name': 'Holiday'}, headers=owner).json`, `headers`, `len`, `me.json`.
- Expected checks `me.json()['kyc_status'] == 'unverified'` · `me.json()['id'] == client.get('/api/v1/me', headers=owner).json()['id']` · `me.json()['id'] != client.get('/api/v1/me', headers=other).json()['id']` · `len(next_page['items']) == 1` · `next_page['items'][0]['id'] != item['id']` · `client.get('/api/v1/wallets', headers=other).json() == {'items': [], 'next_cursor': None}` · `client.get(path, headers=other).status_code == 404` · `client.put(path, json={'name': 'Other'}, headers=other).status_code == 404` · `client.delete(path, headers=other).status_code == 404` · `client.put(path, json={'name': 'Holiday'}, headers=owner).json()['name'] == 'Holiday'` · `client.delete(path, headers=owner).status_code == 204` · `client.get(path, headers=owner).status_code == 404` · `response.status_code == 201`.
- Observed `test_owned_wallet_lifecycle_and_pagination` passed.

### [test_rule_validation_and_archive_preserve_destinations](../tests/test_api.py#L236)

- Inputs and fixtures `client`, `headers`.
- Operations `client.delete`, `client.get`, `client.get('/api/v1/beneficiaries', headers=other).json`, `client.get(beneficiary_path, headers=owner).json`, `client.get(export_path, headers=other).json`, `client.get(export_path, headers=owner).json`, `client.post`, `client.put`, `headers`, `len`, `response.json`, `rule.json`.
- Expected checks `response.status_code == 201` · `beneficiary['account_last_four'] == '0012'` · `'account_number' not in beneficiary` · `detail['created_at'] and detail['split_rule_id'] is None` · `client.put(beneficiary_path, json={'name': 'Changed'}, headers=owner).status_code == 200` · `client.get(beneficiary_path, headers=other).status_code == 404` · `client.put(beneficiary_path, json={'name': 'Other'}, headers=other).status_code == 404` · `client.delete(beneficiary_path, headers=other).status_code == 404` · `client.get('/api/v1/beneficiaries', headers=other).json()['items'] == []` · `client.post('/api/v1/split-rules', json=body, headers=other).status_code == 404` · `client.post('/api/v1/split-rules', json={**body, 'percentage_bps': 1.5}, headers=owner).status_code == 422` · `rule.status_code == 201` · `client.get(beneficiary_path, headers=owner).json()['split_rule_id'] == rule.json()['id']` · `client.post('/api/v1/split-rules', json=body, headers=owner).status_code == 409` · `client.delete(beneficiary_path, headers=owner).status_code == 409` · `client.put(rule_path, json=body, headers=owner).status_code == 200` · `client.get(rule_path, headers=other).status_code == 404` · `client.delete(rule_path, headers=owner).status_code == 204` · `client.get(beneficiary_path, headers=owner).json()['split_rule_id'] is None` · `client.delete(beneficiary_path, headers=owner).status_code == 204` · `len(exported) == 1` · `exported[0]['archived_at'] is not None` · `exported[0]['account_last_four'] == '0012'` · `'account_number' not in exported[0]` · `client.get(export_path, headers=other).json()['items'] == []`.
- Observed `test_rule_validation_and_archive_preserve_destinations` passed.

### [test_cycle_configuration_uses_authenticated_user](../tests/test_api.py#L281)

- Inputs and fixtures `client`, `headers`.
- Operations `UUID`, `client.get`, `client.get('/api/v1/me', headers=other).json`, `client.get('/api/v1/me', headers=owner).json`, `client.put`, `db.session`, `headers`, `saved.json`, `session.get`.
- Expected checks `client.put(path, json={'payday': 31, 'expected_salary_kobo': 60000000}).status_code == 401` · `saved.status_code == 200` · `saved.json() == {'payday': 31, 'expected_salary_kobo': 60000000, 'timezone': 'Africa/Lagos'}` · `session.get(User, UUID(owner_id)).expected_salary_kobo == 60000000` · `session.get(User, UUID(other_id)).expected_salary_kobo is None`.
- Observed `test_cycle_configuration_uses_authenticated_user` passed.

### [test_material_rule_changes_rearm_an_eligible_cycle](../tests/test_api.py#L299)

- Inputs and fixtures `client`, `headers`.
- Operations `CollectionAccount`, `PayCycle`, `UUID`, `client.delete`, `client.get`, `client.get('/api/v1/me', headers=owner).json`, `client.post`, `client.post('/api/v1/wallets', json={'name': 'Savings'}, headers=owner).json`, `client.put`, `created.json`, `date`, `db.session`, `headers`, `len`, `select`, `select(Job).where`, `session.add`, `session.commit`, `session.get`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'auto_execute')).all`, `str`.
- Expected checks `created.status_code == 201` · `client.put(path, json={**body, 'name': 'Emergency'}, headers=owner).status_code == 200` · `client.put(path, json={**body, 'amount_kobo': 20000}, headers=owner).status_code == 200` · `client.delete(path, headers=owner).status_code == 204` · `len(jobs) == 1` · `jobs[0].payload == {'user_id': str(user_id), 'cycle_id': cycle_id}` · `len(jobs) == 2` · `len({job.reference for job in jobs}) == 2`.
- Observed `test_material_rule_changes_rearm_an_eligible_cycle` passed.

### [test_draft_activation_requires_kyc_and_priority_is_ordered](../tests/test_api.py#L337)

- Inputs and fixtures `client`, `headers`.
- Operations `client.get`, `client.get(f"{route}?limit=1&after={page['next_cursor']}", headers=owner).json`, `client.get(f'{route}?limit=1', headers=owner).json`, `client.post`, `client.post('/api/v1/wallets', json={'name': 'Emergency', 'target_kobo': 2000}, headers=owner).json`, `client.post('/api/v1/wallets', json={'name': 'Travel'}, headers=owner).json`, `first.json`, `headers`, `rule`, `second.json`.
- Expected checks `client.post(route, json={**rule(high, 1), 'status': 'active'}, headers=owner).status_code == 403` · `first.status_code == second.status_code == 201` · `second.json()['status'] == 'draft'` · `page['items'][0]['id'] == second.json()['id']` · `page['items'][0]['id'] == first.json()['id']`.
- Observed `test_draft_activation_requires_kyc_and_priority_is_ordered` passed.

### [test_history_downloads_and_receipts_enforce_owner](../tests/test_api.py#L356)

- Inputs and fixtures `client`, `headers`.
- Operations `CollectionAccount`, `FinanceService`, `FinanceService(db, {}).record_pay_in`, `UUID`, `any`, `client.get`, `client.get('/api/v1/me', headers=owner).json`, `client.get('/api/v1/statement-download', headers=owner).text.count`, `client.get(export, headers=other).json`, `client.get(path + '/receipt', headers=owner).content.startswith`, `client.get(path, headers=owner).json`, `datetime.now`, `db.session.begin`, `headers`, `owner_export.json`, `response.json`, `session.add`.
- Expected checks `client.get(path, headers=other).status_code == 404` · `client.get(path, headers=owner).json()['fee_kobo'] == 30` · `[item['reference'] for item in response.json()['items']] == ['history-fixture']` · `client.get('/api/v1/statement-download', headers=owner).text.count('history-fixture') == 1` · `'history-fixture' not in client.get('/api/v1/statement-download', headers=other).text` · `client.get(path + '/receipt', headers=owner).content.startswith(b'%PDF-1.4')` · `client.get(path + '/receipt', headers=other).status_code == 404` · `owner_export.headers['cache-control'] == 'private, no-store'` · `owner_export.headers['content-disposition'] == 'attachment; filename="paysplit-transactions.json"'` · `any((item['reference'] == 'history-fixture' for item in owner_export.json()['items']))` · `client.get(export, headers=other).json()['items'] == []`.
- Observed `test_history_downloads_and_receipts_enforce_owner` passed.

### [test_manual_split_requires_owner_confirmation_and_replays_same_execution](../tests/test_api.py#L386)

- Inputs and fixtures `client`, `headers`, `monkeypatch`.
- Operations `CollectionAccount`, `FinanceService`, `FinanceService(db, {}).record_pay_in`, `SplitRule`, `UUID`, `Wallet`, `client.get`, `client.get('/api/v1/me', headers=owner).json`, `client.post`, `client.post(path, headers=owner, json=data).json`, `datetime.now`, `db.session.begin`, `headers`, `monkeypatch.setenv`, `preview.json`, `response.json`, `session.add`, `session.add_all`, `session.flush`, `session.get`, `stale.json`, `str`.
- Expected checks `client.post(path, headers=owner, json=data).status_code == 422` · `preview.status_code == 200` · `client.post(path, headers=other, json=data).status_code == 404` · `stale.status_code == 409` · `stale.json()['detail']['code'] == 'split_preview_stale'` · `response.status_code == 202` · `client.post(path, headers=owner, json=data).json()['id'] == execution` · `client.get(f'{path}/{execution}', headers=other).status_code == 404` · `client.get(f'/api/v1/receipts/{execution}', headers=other).status_code == 404`.
- Observed `test_manual_split_requires_owner_confirmation_and_replays_same_execution` passed.

### [test_postgres_api_pool_saturation_recovers_after_release](../tests/test_api.py#L429)

- Inputs and fixtures `signing_key`, `headers`.
- Operations `ExitStack`, `Settings`, `TestClient`, `app.state.db.engine.connect`, `checked_out.enter_context`, `client.get`, `create_app`, `headers`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `overloaded.json`, `pytest.mark.skipif`, `range`.
- Expected checks `client.get('/api/v1/me', headers=auth).status_code == 200` · `client.get('/ready').status_code == 200` · `client.get('/api/v1/me', headers=auth).status_code == 200` · `client.get('/api/v1/balances', headers=auth).status_code == 200` · `client.get('/api/v1/dashboard', headers=auth).status_code == 200` · `overloaded.status_code == 503` · `overloaded.json() == {'detail': 'Database temporarily busy'}`.
- Observed `test_postgres_api_pool_saturation_recovers_after_release` passed.

### [test_hosted_dispatch_probe_leaves_held_work_and_recovers_missed_tick](../tests/test_api.py#L447)

- Inputs and fixtures `client`, `monkeypatch`.
- Operations `Job`, `client.post`, `client.post(url, headers=headers).json`, `datetime.now`, `db.session`, `db.session.begin`, `monkeypatch.setenv`, `session.add_all`, `session.flush`, `session.get`, `timedelta`.
- Expected checks `client.post(url).status_code == 401` · `client.post(url, headers=headers).status_code == 503` · `client.post(url, headers=headers).json() == {'claimed': 0}` · `client.post(url, headers=headers).json() == {'claimed': 1}` · `client.post(url, headers=headers).json() == {'claimed': 0}` · `delayed.status == 'queued' and delayed.attempts == 0` · `held.status == 'queued' and held.attempts == 0` · `probe.status == 'done' and probe.attempts == 1`.
- Observed `test_hosted_dispatch_probe_leaves_held_work_and_recovers_missed_tick` passed.

## test_email_transport.py

Email reliability and privacy. Controlled SMTP fixture.

Implementation imports `app.email_transport`, `app.providers`.

Module fixtures `relay`, `test_invalid_configuration_does_not_connect`.

### [test_smtp_tls_and_stable_trace](../tests/test_email_transport.py#L68)

- Inputs and fixtures `relay`, `port`, `expected_calls`.
- Operations `_send`, `pytest.mark.parametrize`, `str`.
- Expected checks `relay.calls == expected_calls` · `str(message['X-TM-Idempotency-Key']) == KEY` · `first == f"zeptomail-smtp:{message['X-TM-Client-Ref']}"` · `str(message['Message-ID']) == f"<{message['X-TM-Client-Ref']}@example.test>"` · `_send(port) == first` · `str(relay.message['Message-ID']) == str(message['Message-ID'])`.
- Observed `test_smtp_tls_and_stable_trace[587-expected_calls0]` passed, `test_smtp_tls_and_stable_trace[465-expected_calls1]` passed.

### [test_starttls_failure_prevents_login_or_send](../tests/test_email_transport.py#L79)

- Inputs and fixtures `relay`.
- Operations `_send`, `pytest.raises`, `smtplib.SMTPNotSupportedError`, `str`.
- Expected checks `'private fixture' not in str(error.value)` · `relay.calls == ['connect:587', 'starttls', 'close']` · `pytest.raises(ProviderError, match='submission failed')`.
- Observed `test_starttls_failure_prevents_login_or_send` passed.

### [test_relay_failure_is_not_treated_as_accepted_delivery](../tests/test_email_transport.py#L87)

- Inputs and fixtures `relay`.
- Operations `_send`, `pytest.raises`, `smtplib.SMTPDataError`, `str`.
- Expected checks `error.value.status_code == 554` · `'internal relay detail' not in str(error.value)` · `relay.calls[-1] == 'close'` · `pytest.raises(ProviderError, match='submission failed')`.
- Observed `test_relay_failure_is_not_treated_as_accepted_delivery` passed.

### [test_refused_recipient_is_not_treated_as_accepted_delivery](../tests/test_email_transport.py#L96)

- Inputs and fixtures `relay`.
- Operations `_send`, `pytest.raises`, `str`.
- Expected checks `RECIPIENT not in str(error.value)` · `pytest.raises(ProviderError, match='recipient refused')`.
- Observed `test_refused_recipient_is_not_treated_as_accepted_delivery` passed.

### [test_invalid_configuration_does_not_connect](../tests/test_email_transport.py#L109)

- Inputs and fixtures `relay`, `override`.
- Operations `ZeptoMailSMTP`, `pytest.mark.parametrize`, `pytest.raises`.
- Expected checks `relay.calls == []` · `pytest.raises(ProviderError)`.
- Observed `test_invalid_configuration_does_not_connect[override0]` passed, `test_invalid_configuration_does_not_connect[override1]` passed, `test_invalid_configuration_does_not_connect[override2]` passed, `test_invalid_configuration_does_not_connect[override3]` passed.

### [test_invalid_message_rejected_before_connecting](../tests/test_email_transport.py#L124)

- Inputs and fixtures `relay`, `kwargs`.
- Operations `_send`, `pytest.mark.parametrize`, `pytest.raises`.
- Expected checks `relay.calls == []` · `pytest.raises(ProviderError)`.
- Observed `test_invalid_message_rejected_before_connecting[kwargs0]` passed, `test_invalid_message_rejected_before_connecting[kwargs1]` passed, `test_invalid_message_rejected_before_connecting[kwargs2]` passed.

## test_finance.py

Ledger, concurrency, reconciliation and jobs. Isolated PostgreSQL for system fixtures, pure Python for calculations.

Implementation imports `app.db`, `app.finance`, `app.models`.

Module fixtures `system`.

### [test_allocate_integer_remainders](../tests/test_finance.py#L87)

- Inputs and fixtures set up in the test body.
- Operations `SplitRule`, `allocate`, `pytest.raises`.
- Expected checks `allocate(100, [rule, rule, rule]) == [33, 33, 33]` · `pytest.raises(FinanceError, match='invalid_rule_total')` · `pytest.raises(FinanceError, match='insufficient_funds')`.
- Observed `test_allocate_integer_remainders` passed.

### [test_lagos_monthly_cycle_clamps_31st](../tests/test_finance.py#L103)

- Inputs and fixtures `paid_at`, `period`.
- Operations `_month_for`, `date`, `datetime`, `pytest.mark.parametrize`.
- Expected checks `_month_for(31, paid_at) == period`.
- Observed `test_lagos_monthly_cycle_clamps_31st[paid_at0-period0]` passed, `test_lagos_monthly_cycle_clamps_31st[paid_at1-period1]` passed, `test_lagos_monthly_cycle_clamps_31st[paid_at2-period2]` passed, `test_lagos_monthly_cycle_clamps_31st[paid_at3-period3]` passed, `test_lagos_monthly_cycle_clamps_31st[paid_at4-period4]` passed.

### [test_zero_rounded_rule_does_not_make_otherwise_successful_execution_partial](../tests/test_finance.py#L107)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `finance.execute`.
- Expected checks `execution.status == 'completed'` · `{row['skip_reason'] for row in execution.rule_snapshot} == {None, 'rounded_to_zero'}`.
- Observed `test_zero_rounded_rule_does_not_make_otherwise_successful_execution_partial` passed.

### [test_prd_priority_ties_skips_and_original_percentage_base](../tests/test_finance.py#L117)

- Inputs and fixtures `system`.
- Operations `UUID`, `Wallet`, `add_rule`, `credit`, `db.session`, `db.session.begin`, `finance.execute`, `select`, `select(Job).where`, `session.add_all`, `session.get`, `session.scalar`, `str`, `timedelta`, `wallet_balance_kobo`.
- Expected checks `execution.status == 'partial_failure'` · `execution.trigger == 'automatic'` · `execution.allocated_kobo == 8500 and execution.residual_kobo == 1500` · `[row['rule_id'] for row in execution.rule_snapshot] == [str(earlier.id), str(later.id), str(percent.id)]` · `skipped['priority'] == 1 and skipped['requested_kobo'] == 5000` · `skipped['available_kobo'] == 4000 and skipped['allocation_kobo'] == 0` · `skipped['status'] == 'skipped' and skipped['skip_reason'] == 'insufficient_funds'` · `skipped['transfer_intent_id'] is None` · `session.scalar(select(Job).where(Job.reference == f'payin:{pay_in.id}')) is not None` · `wallet_balance_kobo(session, user, wallet) == 6000` · `wallet_balance_kobo(session, user, percent_wallet.id) == 2500` · `wallet_balance_kobo(session, user, skipped_wallet.id) == 0` · `session.get(TransferIntent, UUID(execution.rule_snapshot[2]['transfer_intent_id'])).status == 'settled'`.
- Observed `test_prd_priority_ties_skips_and_original_percentage_base` passed.

### [test_all_skipped_records_failed_once_and_preserves_available_funds](../tests/test_finance.py#L150)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `finance.balance`, `finance.execute`.
- Expected checks `execution.status == 'failed' and execution.trigger == 'manual'` · `execution.allocated_kobo == 0 and execution.residual_kobo == 12999` · `execution.rule_snapshot[0]['skip_reason'] == 'insufficient_funds'` · `finance.execute(user, cycle_id=pay_in.cycle_id, automatic=True).id == execution.id` · `finance.balance(user)['reserved_kobo'] == 0` · `finance.balance(user)['available_kobo'] == 12999`.
- Observed `test_all_skipped_records_failed_once_and_preserves_available_funds` passed.

### [test_internal_hepaid_goal_returns_only_settled_owned_funds](../tests/test_finance.py#L163)

- Inputs and fixtures `system`.
- Operations `add_rule`, `db.session`, `db.session.begin`, `finance.balance`, `finance.execute`, `finance.record_pay_in`, `finance.return_wallet_funds`, `pytest.raises`, `select`, `select(CollectionAccount).where`, `session.get`, `session.scalar`, `uuid4`, `wallet_balance_kobo`.
- Expected checks `execution.status == 'completed'` · `finance.balance(user)['savings_kobo'] == 600` · `finance.return_wallet_funds(user, wallet, 300, idempotency_key='goal-return').id == journal.id` · `journal.kind == 'wallet_return' and journal.debit_account == f'wallet:{wallet}'` · `journal.credit_account == 'available'` · `finance.balance(user)['savings_kobo'] == 300` · `finance.balance(user)['available_kobo'] == 700` · `wallet_balance_kobo(session, user, wallet) == 300` · `session.get(PayCycle, pay_in.cycle_id).income_kobo == 1000` · `pytest.raises(FinanceError, match='idempotency_conflict')` · `pytest.raises(FinanceError, match='insufficient_wallet_funds')`.
- Observed `test_internal_hepaid_goal_returns_only_settled_owned_funds` passed.

### [test_salary_fee_reservation_settlement_and_reversal](../tests/test_finance.py#L190)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session`, `finance.apply_transfer_status`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `finance.transfer_for_dispatch`, `list`, `next`, `pytest.raises`, `range`, `select`, `select(Journal).where`, `select(TransferIntent).where`, `session.get`, `session.scalar`, `session.scalars`, `sum`, `timedelta`, `uuid4`.
- Expected checks `second.cycle_id == first.cycle_id` · `execution.allocated_kobo == 41000000 and execution.residual_kobo == 18996000` · `finance.execute(user, cycle_id=first.cycle_id, idempotency_key='user-command').id == execution.id` · `finance.execute(user, cycle_id=first.cycle_id, automatic=True).id == execution.id` · `finance.balance(user) == {'available_kobo': 18996000, 'reserved_kobo': 20004000, 'savings_kobo': 21000000, 'currency': 'NGN', 'status': 'active', 'refund_unreconciled_kobo': 0}` · `finance.transfer_for_dispatch(intent.provider_reference)[1] is True` · `finance.transfer_for_dispatch(intent.provider_reference)[1] is False` · `finance.balance(user)['available_kobo'] == 18997000` · `finance.balance(user)['reserved_kobo'] == 0` · `finance.balance(user)['available_kobo'] == 38997000` · `finance.apply_transfer_status(intent.provider_reference, status=provider_status, amount_kobo=20000000, currency='NGN', fee_kobo=3000).status == expected` · `finance.apply_transfer_status(intent.provider_reference, status='reversed', amount_kobo=20000000, currency='NGN').status == 'reversed'` · `session.get(Journal, posting.reverses_id).kind == 'settlement'` · `sum((row.amount_kobo for row in journals if row.kind == 'provider_fee')) == 3000` · `pytest.raises(FinanceError, match='salary_threshold_pending')` · `pytest.raises(FinanceError, match='idempotency_conflict')`.
- Observed `test_salary_fee_reservation_settlement_and_reversal` passed.

### [test_duplicate_deposit_extra_income_and_tier_rollback](../tests/test_finance.py#L239)

- Inputs and fixtures `system`.
- Operations `FinanceService`, `FinanceService(db, {'test': 8000}).execute`, `add_rule`, `credit`, `db.session`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `func.count`, `pytest.raises`, `select`, `select(Job).where`, `select(func.count()).select_from`, `select(func.count()).select_from(Execution).where`, `session.get`, `session.scalar`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'notify', Job.reference == f'payin:{pay_in.id}:salary_received')).one`, `str`.
- Expected checks `credit(finance, marker, 10000, reference=pay_in.provider_reference).id == pay_in.id` · `finance.balance(user)['available_kobo'] == 10000` · `credit(finance, marker, 5000).cycle_id is None` · `finance.balance(user)['available_kobo'] == 6000` · `notify.payload == {'user_id': str(user), 'event': 'salary_received', 'pay_in_id': str(pay_in.id)}` · `session.get(PayCycle, pay_in.cycle_id).executed_at is None` · `session.scalar(select(func.count()).select_from(Execution).where(Execution.user_id == user)) == 0` · `pytest.raises(FinanceError, match='pay_in_reference_conflict')` · `pytest.raises(FinanceError, match='kyc_tier_limit_exceeded')`.
- Observed `test_duplicate_deposit_extra_income_and_tier_rollback` passed.

### [test_fee_discrepancy_and_authoritative_failure](../tests/test_finance.py#L265)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session`, `finance.apply_transfer_status`, `finance.balance`, `finance.execute`, `finance.transfer_for_dispatch`, `range`, `select`, `select(TransferIntent).where`, `session.scalar`.
- Expected checks `finance.balance(user)['available_kobo'] == 13000` · `finance.balance(user)['reserved_kobo'] == 0` · `finance.apply_transfer_status(reference, status='failed', amount_kobo=9000, currency='NGN', fee_kobo=fee).status == 'reconciliation'` · `finance.balance(user)['reserved_kobo'] == 13000` · `finance.apply_transfer_status(reference, status='failed', amount_kobo=9000, currency='NGN', fee_kobo=0).status == 'failed'`.
- Observed `test_fee_discrepancy_and_authoritative_failure` passed.

### [test_inbound_fee_is_separate_from_gross_eligibility](../tests/test_finance.py#L287)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `select`, `select(Journal.amount_kobo).where`, `session.scalar`.
- Expected checks `execution.allocated_kobo == 5000` · `execution.residual_kobo == 4000` · `finance.balance(user)['available_kobo'] == 4000` · `session.scalar(select(Journal.amount_kobo).where(Journal.user_id == user, Journal.kind == 'pay_in_fee')) == 1000`.
- Observed `test_inbound_fee_is_separate_from_gross_eligibility` passed.

### [test_partial_pay_in_refund_updates_cycle_and_is_idempotent](../tests/test_finance.py#L302)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `pytest.raises`, `refund`, `select`, `select(Journal).where`, `session.get`, `session.scalars`, `session.scalars(select(Journal).where(Journal.user_id == user, Journal.kind == 'pay_in_refund')).all`.
- Expected checks `refund(finance, pay_in, 1500, reference=reversal.provider_refund_reference).id == reversal.id` · `finance.balance(user)['available_kobo'] == 8500` · `execution.allocated_kobo == execution.residual_kobo == 4250` · `session.get(PayIn, pay_in.id).amount_kobo == 10000` · `session.get(PayCycle, pay_in.cycle_id).income_kobo == 8500` · `(journal.debit_account, journal.credit_account, journal.amount_kobo) == ('available', 'provider_cash', 1500)` · `pytest.raises(FinanceError, match='pay_in_refund_reference_conflict')` · `pytest.raises(FinanceError, match='pay_in_refund_exceeds_original')` · `pytest.raises(FinanceError, match='salary_threshold_pending')`.
- Observed `test_partial_pay_in_refund_updates_cycle_and_is_idempotent` passed.

### [test_full_refund_to_uncommitted_cycle_uses_only_its_own_net_credit](../tests/test_finance.py#L330)

- Inputs and fixtures `system`, `fee`.
- Operations `Journal.event_key.startswith`, `credit`, `db.session`, `finance.balance`, `func.sum`, `pytest.mark.parametrize`, `refund`, `select`, `select(func.sum(Journal.amount_kobo)).where`, `session.get`, `session.scalar`.
- Expected checks `reversal.available_debit_kobo == 1000 - fee` · `reversal.unreconciled_kobo == fee` · `balance['available_kobo'] == 400` · `balance['refund_unreconciled_kobo'] == fee` · `balance['status'] == ('frozen' if fee else 'active')` · `session.get(PayCycle, pay_in.cycle_id).income_kobo == 400` · `session.scalar(select(func.sum(Journal.amount_kobo)).where(Journal.user_id == user, Journal.event_key.startswith(f'refund:{reversal.id}:'))) == 1000`.
- Observed `test_full_refund_to_uncommitted_cycle_uses_only_its_own_net_credit[0]` passed, `test_full_refund_to_uncommitted_cycle_uses_only_its_own_net_credit[100]` passed.

### [test_refund_of_reserved_funds_freezes_but_allows_verified_settlement](../tests/test_finance.py#L350)

- Inputs and fixtures `system`, `first_dispatched`.
- Operations `add_rule`, `credit`, `db.session`, `finance.apply_transfer_status`, `finance.balance`, `finance.execute`, `finance.transfer_for_dispatch`, `pytest.mark.parametrize`, `pytest.raises`, `refund`, `select`, `select(TransferIntent).where`, `session.scalar`, `timedelta`.
- Expected checks `reversal.available_debit_kobo == 0 and reversal.unreconciled_kobo == 5000` · `finance.balance(user)['reserved_kobo'] == 13000` · `finance.balance(user)['status'] == 'frozen'` · `finance.transfer_for_dispatch(reference)[1] is True` · `finance.balance(user)['reserved_kobo'] == 0` · `finance.balance(user)['status'] == 'frozen'` · `finance.balance(user)['refund_unreconciled_kobo'] == 5000` · `finance.balance(user)['reserved_kobo'] == 13000` · `pytest.raises(FinanceError, match='collection_account_frozen|execution_in_progress')` · `pytest.raises(FinanceError, match='collection_account_frozen')` · `pytest.raises(FinanceError, match='collection_account_frozen')`.
- Observed `test_refund_of_reserved_funds_freezes_but_allows_verified_settlement[False]` passed, `test_refund_of_reserved_funds_freezes_but_allows_verified_settlement[True]` passed.

### [test_refund_of_settled_savings_preserves_existing_allocation](../tests/test_finance.py#L382)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `finance.balance`, `finance.execute`, `refund`.
- Expected checks `reversal.unreconciled_kobo == 8000` · `finance.balance(user) == {'available_kobo': 2000, 'reserved_kobo': 0, 'savings_kobo': 8000, 'currency': 'NGN', 'status': 'frozen', 'refund_unreconciled_kobo': 8000}`.
- Observed `test_refund_of_settled_savings_preserves_existing_allocation` passed.

### [test_implicit_execution_skips_fully_refunded_cycle](../tests/test_finance.py#L395)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `finance.configure_cycle`, `finance.execute`, `refund`, `timedelta`.
- Expected checks `finance.execute(user).cycle_id == later.cycle_id`.
- Observed `test_implicit_execution_skips_fully_refunded_cycle` passed.

### [test_refund_rejects_unsupported_amounts_and_currency](../tests/test_finance.py#L406)

- Inputs and fixtures `system`, `amount`, `currency`.
- Operations `credit`, `finance.balance`, `pytest.mark.parametrize`, `pytest.raises`, `refund`.
- Expected checks `finance.balance(user)['available_kobo'] == 1000` · `pytest.raises(FinanceError, match='invalid_pay_in_refund')`.
- Observed `test_refund_rejects_unsupported_amounts_and_currency[0-NGN]` passed, `test_refund_rejects_unsupported_amounts_and_currency[True-NGN]` passed, `test_refund_rejects_unsupported_amounts_and_currency[9223372036854775808-NGN]` passed, `test_refund_rejects_unsupported_amounts_and_currency[1-USD]` passed.

### [test_recipient_binding_and_kyc_rechecked_at_dispatch](../tests/test_finance.py#L414)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session.begin`, `finance.apply_transfer_status`, `finance.balance`, `finance.execute`, `finance.get_transfer`, `finance.transfer_for_dispatch`, `pytest.raises`, `select`, `select(TransferIntent).where`, `session.get`, `session.scalar`.
- Expected checks `finance.get_transfer(intent.provider_reference).status == 'queued'` · `finance.transfer_for_dispatch(intent.provider_reference, provider_recipient_code='RCP_original')[1] is True` · `finance.balance(user)['reserved_kobo'] == 13000` · `pytest.raises(FinanceError, match='kyc_required')` · `pytest.raises(FinanceError, match='transfer_details_mismatch')`.
- Observed `test_recipient_binding_and_kyc_rechecked_at_dispatch` passed.

### [test_event_deduplication_and_expired_job_lease](../tests/test_finance.py#L438)

- Inputs and fixtures `system`.
- Operations `claim_jobs`, `datetime.now`, `db.session.begin`, `dict`, `enqueue_job`, `finish_job`, `record_provider_event`, `session.get`, `timedelta`.
- Expected checks `record_provider_event(db, **arguments).id == record_provider_event(db, **arguments).id` · `first.id == replacement.id and replacement.attempts == 2` · `not finish_job(db, first.id, first.lease_token)` · `finish_job(db, replacement.id, replacement.lease_token)`.
- Observed `test_event_deduplication_and_expired_job_lease` passed.

### [test_eligibility_change_rearms_cycle_without_reusing_old_job](../tests/test_finance.py#L456)

- Inputs and fixtures `system`, `old_job_status`.
- Operations `UUID`, `add_rule`, `credit`, `db.session`, `db.session.begin`, `finance.configure_cycle`, `finance.execute`, `pytest.mark.parametrize`, `pytest.raises`, `range`, `rearm_auto_cycles`, `select`, `select(Job).where`, `session.get`, `session.scalar`.
- Expected checks `finance.execute(user, cycle_id=deposit.cycle_id, automatic=True).id == execution.id` · `session.scalar(select(Job).where(Job.reference == f'rearm:kyc:not_verified:{deposit.cycle_id}')) is None` · `replacement.status == 'queued'` · `replacement.attempts == 0` · `session.get(Job, prior_job.id).status == old_job_status` · `pytest.raises(FinanceError, match='kyc_required')`.
- Observed `test_eligibility_change_rearms_cycle_without_reusing_old_job[failed]` passed, `test_eligibility_change_rearms_cycle_without_reusing_old_job[leased]` passed.

### [test_terminal_execution_rearms_funded_cycle_waiting_for_reservations](../tests/test_finance.py#L490)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `db.session`, `finance.apply_transfer_status`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `finance.transfer_for_dispatch`, `pytest.raises`, `select`, `select(Job).where`, `select(TransferIntent).where`, `session.scalar`, `timedelta`.
- Expected checks `latest_execution.id != execution.id` · `finance.balance(user)['reserved_kobo'] == 13000` · `replacement.status == 'queued'` · `pytest.raises(FinanceError, match='execution_in_progress')`.
- Observed `test_terminal_execution_rearms_funded_cycle_waiting_for_reservations` passed.

### [test_postgres_manual_and_automatic_race](../tests/test_finance.py#L516)

- Inputs and fixtures `system`.
- Operations `Barrier`, `ThreadPoolExecutor`, `add_rule`, `barrier.wait`, `credit`, `db.session`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `finance.preview_execution`, `func.count`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.map`, `pytest.mark.skipif`, `select`, `select(Execution).where`, `select(func.count()).select_from`, `select(func.count()).select_from(PayIn).where`, `session.scalar`, `session.scalars`, `session.scalars(select(Execution).where(Execution.user_id == user)).all`, `set`.
- Expected checks `finance.balance(user)['available_kobo'] == 1000` · `responses - {None} == {execution.id}` · `session.scalar(select(func.count()).select_from(PayIn).where(PayIn.user_id == user)) == 1` · `exc.code == 'cycle_already_executed'`.
- Observed `test_postgres_manual_and_automatic_race` passed.

### [test_postgres_rule_creation_serializes_duplicate_destination](../tests/test_finance.py#L545)

- Inputs and fixtures `system`.
- Operations `Barrier`, `SplitRuleInput`, `ThreadPoolExecutor`, `barrier.wait`, `create_split_rule`, `db.session`, `func.count`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.map`, `pytest.mark.skipif`, `range`, `select`, `select(func.count()).select_from`, `select(func.count()).select_from(SplitRule).where`, `session.get`, `session.scalar`, `sorted`.
- Expected checks `sorted(pool.map(create, range(2))) == [201, 409]` · `session.scalar(select(func.count()).select_from(SplitRule).where(SplitRule.user_id == user_id, SplitRule.wallet_id == wallet)) == 1`.
- Observed `test_postgres_rule_creation_serializes_duplicate_destination` passed.

### [test_postgres_competing_reservations_for_user](../tests/test_finance.py#L575)

- Inputs and fixtures `system`.
- Operations `Barrier`, `ThreadPoolExecutor`, `add_rule`, `barrier.wait`, `credit`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `len`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.map`, `pytest.mark.skipif`, `set`, `sorted`, `timedelta`.
- Expected checks `len(set(cycles)) == 2` · `finance.balance(user)['reserved_kobo'] == 13000` · `finance.balance(user)['available_kobo'] == 13000` · `sorted(pool.map(execute, cycles)) == ['execution_in_progress', 'pending']`.
- Observed `test_postgres_competing_reservations_for_user` passed.

### [test_postgres_concurrent_provider_calls_and_immutable_journal](../tests/test_finance.py#L600)

- Inputs and fixtures `system`.
- Operations `Barrier`, `ThreadPoolExecutor`, `add_rule`, `barrier.wait`, `credit`, `db.session`, `db.session.begin`, `finance.execute`, `finance.transfer_for_dispatch`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.map`, `pytest.mark.skipif`, `pytest.raises`, `range`, `select`, `select(TransferIntent).where`, `session.execute`, `session.scalar`, `sorted`, `update`, `update(Journal).where`, `update(Journal).where(Journal.user_id == user).values`.
- Expected checks `sorted(pool.map(claim, range(2))) == [False, True]` · `pytest.raises(DBAPIError, match='append-only')`.
- Observed `test_postgres_concurrent_provider_calls_and_immutable_journal` passed.

### [test_postgres_refund_races_execution_and_remains_immutable](../tests/test_finance.py#L621)

- Inputs and fixtures `system`.
- Operations `Barrier`, `ThreadPoolExecutor`, `add_rule`, `barrier.wait`, `credit`, `db.session.begin`, `execution_future.result`, `finance.balance`, `finance.execute`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.submit`, `pytest.mark.skipif`, `pytest.raises`, `refund`, `refund_future.result`, `session.execute`, `update`, `update(PayInRefund).where`, `update(PayInRefund).where(PayInRefund.id == reversal.id).values`.
- Expected checks `(balance['available_kobo'], balance['reserved_kobo'], balance['status']) == (0, 13000, 'frozen')` · `reversal.unreconciled_kobo == 5000` · `result == 'failed'` · `(balance['available_kobo'], balance['reserved_kobo'], balance['status']) == (8000, 0, 'active')` · `reversal.unreconciled_kobo == 0` · `pytest.raises(DBAPIError, match='append-only')`.
- Observed `test_postgres_refund_races_execution_and_remains_immutable` passed.

### [test_operator_redrive_of_ambiguous_transfer_never_submits_again](../tests/test_finance.py#L653)

- Inputs and fixtures `system`, `monkeypatch`.
- Operations `Job.reference.startswith`, `Transfer`, `add_rule`, `credit`, `db.session`, `db.session.begin`, `finance.balance`, `finance.configure_cycle`, `finance.execute`, `finance.get_transfer`, `finance.transfer_for_dispatch`, `monkeypatch.setattr`, `pytest.raises`, `runtime._transfer`, `runtime.request_transfer_reconciliation`, `select`, `select(CollectionAccount).where`, `select(Job).where`, `select(TransferIntent).where`, `session.scalar`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'transfer_verify', Job.reference.startswith(f'{reference}:'))).one`, `session.scalars(select(TransferIntent).where(TransferIntent.execution_id == execution.id)).one`, `verified.append`.
- Expected checks `verified == [reference]` · `finance.get_transfer(reference).status == 'settled'` · `finance.balance(user)['reserved_kobo'] == 0` · `pytest.raises(FinanceError, match='transfer_not_eligible_for_reconciliation')`.
- Observed `test_operator_redrive_of_ambiguous_transfer_never_submits_again` passed.

### [test_refund_batch_rolls_back_if_total_exceeds_verified_original](../tests/test_finance.py#L695)

- Inputs and fixtures `system`.
- Operations `credit`, `db.session`, `finance.balance`, `finance.record_pay_in_refunds`, `pytest.raises`, `select`, `select(PayInRefund).where`, `session.scalar`, `sum`, `timedelta`, `uuid4`.
- Expected checks `finance.balance(user)['available_kobo'] == 100000` · `sum((refund.available_debit_kobo for refund in posted)) == 90000` · `finance.balance(user)['available_kobo'] == 10000` · `session.scalar(select(PayInRefund).where(PayInRefund.pay_in_id == deposited.id)) is None` · `pytest.raises(FinanceError, match='pay_in_refund_exceeds_original')`.
- Observed `test_refund_batch_rolls_back_if_total_exceeds_verified_original` passed.

### [test_execution_preview_uses_priority_without_reserving](../tests/test_finance.py#L716)

- Inputs and fixtures `system`.
- Operations `add_rule`, `all`, `credit`, `db.session.begin`, `finance.balance`, `finance.execute`, `finance.preview_execution`, `select`, `select(SplitRule).where`, `session.scalar`.
- Expected checks `[row['status'] for row in preview['rules']] == ['skipped', 'selected']` · `all((row['transfer_intent_id'] is None for row in preview['rules']))` · `finance.balance(user)['reserved_kobo'] == 0` · `preview['rules'][1]['fee_reserve_kobo'] == 4000` · `preview['rules'][1]['destination']['account_last_four'] == '0002'` · `execution.allocated_kobo == preview['allocation_kobo']`.
- Observed `test_execution_preview_uses_priority_without_reserving` passed.

### [test_confirmed_preview_rejects_material_change_without_financial_writes](../tests/test_finance.py#L735)

- Inputs and fixtures `system`, `change`.
- Operations `add_rule`, `credit`, `db.session`, `db.session.begin`, `finance.balance`, `finance.execute`, `finance.preview_execution`, `pytest.mark.parametrize`, `pytest.raises`, `select`, `select(Execution).where`, `select(SplitRule).where`, `select(TransferIntent).where`, `session.get`, `session.scalar`, `timedelta`.
- Expected checks `finance.balance(user) == before` · `session.scalar(select(Execution).where(Execution.user_id == user)) is None` · `session.scalar(select(TransferIntent).where(TransferIntent.user_id == user)) is None` · `pytest.raises(FinanceError, match='split_preview_stale')`.
- Observed `test_confirmed_preview_rejects_material_change_without_financial_writes[rule]` passed, `test_confirmed_preview_rejects_material_change_without_financial_writes[balance]` passed, `test_confirmed_preview_rejects_material_change_without_financial_writes[destination]` passed, `test_confirmed_preview_rejects_material_change_without_financial_writes[fee]` passed.

### [test_concurrent_confirmations_replay_one_idempotent_execution](../tests/test_finance.py#L762)

- Inputs and fixtures `system`, `monkeypatch`.
- Operations `Barrier`, `ThreadPoolExecutor`, `add_rule`, `barrier.wait`, `credit`, `datetime.now`, `db.session`, `finance.execute`, `finance.preview_execution`, `first.result`, `len`, `monkeypatch.setattr`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.submit`, `pytest.mark.skipif`, `pytest.raises`, `second.result`, `select`, `select(Execution).where`, `session.scalars`, `session.scalars(select(Execution).where(Execution.user_id == user)).all`, `timedelta`.
- Expected checks `replay.id == first.result()` · `first.result() == second.result()` · `len(session.scalars(select(Execution).where(Execution.user_id == user)).all()) == 1` · `pytest.raises(FinanceError, match='idempotency_conflict')`.
- Observed `test_concurrent_confirmations_replay_one_idempotent_execution` passed.

### [test_legacy_idempotency_replay_does_not_require_new_preview](../tests/test_finance.py#L793)

- Inputs and fixtures `system`.
- Operations `add_rule`, `credit`, `finance.execute`.
- Expected checks `replay.id == first.id`.
- Observed `test_legacy_idempotency_replay_does_not_require_new_preview` passed.

### [test_unused_preview_expires_before_any_reservation](../tests/test_finance.py#L802)

- Inputs and fixtures `system`, `monkeypatch`.
- Operations `add_rule`, `credit`, `datetime.now`, `db.session`, `finance.balance`, `finance.execute`, `finance.preview_execution`, `monkeypatch.setattr`, `pytest.raises`, `select`, `select(Execution).where`, `session.scalar`, `timedelta`.
- Expected checks `finance.balance(user)['available_kobo'] == 10000` · `session.scalar(select(Execution).where(Execution.user_id == user)) is None` · `pytest.raises(FinanceError, match='split_preview_stale')`.
- Observed `test_unused_preview_expires_before_any_reservation` passed.

### [test_receipt_totals_track_postings_and_later_reversal](../tests/test_finance.py#L822)

- Inputs and fixtures `system`, `provider_status`.
- Operations `add_rule`, `credit`, `db.session`, `execution_receipt_totals`, `finance.apply_transfer_status`, `finance.balance`, `finance.execute`, `finance.transfer_for_dispatch`, `int`, `len`, `list`, `pytest.mark.parametrize`, `receipt_totals`, `select`, `select(Job).where`, `select(TransferIntent).where`, `session.scalar`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'notify', Job.reference == f'transfer:{payout.id}:receipt')).all`.
- Expected checks `receipt_totals() == {'reserved_kobo': 54000, 'settled_wallet_kobo': 10000, 'settled_beneficiary_kobo': 0, 'charged_fee_kobo': 0, 'released_reserve_kobo': 0, 'reversed_principal_kobo': 0, 'residual_after_execution_postings_kobo': 36000}` · `receipt_totals() == {'reserved_kobo': 0, 'settled_wallet_kobo': 10000, 'settled_beneficiary_kobo': 0, 'charged_fee_kobo': 1000, 'released_reserve_kobo': 3000 if provider_status == 'success' else 53000, 'reversed_principal_kobo': 50000 if provider_status == 'success' else 0, 'residual_after_execution_postings_kobo': 89000}` · `finance.balance(user)['available_kobo'] == 89000` · `receipt_totals()['settled_beneficiary_kobo'] == 50000` · `receipt_totals()['residual_after_execution_postings_kobo'] == 39000` · `len(notices) == int(provider_status == 'success')` · `notices[0].payload['event'] == 'transfer_receipt'`.
- Observed `test_receipt_totals_track_postings_and_later_reversal[failed]` passed, `test_receipt_totals_track_postings_and_later_reversal[success]` passed.

## test_flutterwave.py

Fallback provider adapter. Controlled HTTP fixtures.

Implementation imports `app.flutterwave`, `app.flutterwave_webhook`, `app.providers`.

### [test_v4_sandbox_only_reads_and_reuses_oauth_token](../tests/test_flutterwave.py#L14)

- Inputs and fixtures set up in the test body.
- Operations `FlutterwaveSandbox`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `len`, `provider.available_ngn`, `provider.list_account_charges`, `pytest.raises`, `requests.append`, `str`.
- Expected checks `len(requests) == 3` · `request.method == 'GET'` · `request.url.host == 'developersandbox-api.flutterwave.com'` · `request.headers['Authorization'] == 'Bearer fixture'` · `request.url.params['virtual_account_id'] == 'van_fixture'` · `provider.available_ngn() == 120009` · `provider.list_account_charges('van_fixture') == []` · `request.method == 'POST'` · `b'grant_type=client_credentials' in request.content` · `pytest.raises(ProviderError)`.
- Observed `test_v4_sandbox_only_reads_and_reuses_oauth_token` passed.

### [test_decimal_conversion_rejects_invalid_kobo](../tests/test_flutterwave.py#L44)

- Inputs and fixtures `amount`.
- Operations `Decimal`, `ngn_to_kobo`, `pytest.mark.parametrize`, `pytest.raises`.
- Expected checks `pytest.raises(ProviderError)`.
- Observed `test_decimal_conversion_rejects_invalid_kobo[True]` passed, `test_decimal_conversion_rejects_invalid_kobo[1.01]` passed, `test_decimal_conversion_rejects_invalid_kobo[amount2]` passed, `test_decimal_conversion_rejects_invalid_kobo[amount3]` passed, `test_decimal_conversion_rejects_invalid_kobo[amount4]` passed, `test_decimal_conversion_rejects_invalid_kobo[amount5]` passed.

### [test_v4_webhook_signature_is_bound_to_exact_body](../tests/test_flutterwave.py#L49)

- Inputs and fixtures set up in the test body.
- Operations `base64.b64encode`, `base64.b64encode(hmac.digest(secret.encode(), payload, 'sha256')).decode`, `hmac.digest`, `secret.encode`, `verify_webhook`.
- Expected checks `verify_webhook(payload, headers, secret)` · `not verify_webhook(payload + b' ', headers, secret)` · `not verify_webhook(payload, {'verif-hash': secret}, secret)` · `not verify_webhook(payload, {'flutterwave-signature': secret}, secret)` · `not verify_webhook(payload, headers, '')`.
- Observed `test_v4_webhook_signature_is_bound_to_exact_body` passed.

### [test_static_provision_uses_zero_amount_and_preserves_merchant_idempotency_key](../tests/test_flutterwave.py#L61)

- Inputs and fixtures set up in the test body.
- Operations `FlutterwaveSandbox`, `calls.append`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `json.loads`, `len`, `provider.create_static_account`, `pytest.raises`, `str`.
- Expected checks `len(calls) == 2` · `request.method == 'POST'` · `request.url.host == 'developersandbox-api.flutterwave.com'` · `request.headers['X-Idempotency-Key'] == 'static-fixture-reference'` · `body['currency'] == 'NGN'` · `body['account_type'] == 'static'` · `body['amount'] == 0` · `'X-Scenario-Key' not in request.headers` · `provider.create_static_account('cus_fixture', 'static-fixture-reference', 'bvn', '00000000000', key='static-fixture-reference') == 'van_fixture'` · `pytest.raises(ProviderError, match='idempotency')`.
- Observed `test_static_provision_uses_zero_amount_and_preserves_merchant_idempotency_key` passed.

## test_hepaid.py

Payment adapter and diagnostics. Controlled HTTP fixtures.

Implementation imports `app.hepaid`, `app.providers`.

Module fixtures `test_hepaid_rejects_missing_public_or_live_key_before_network`, `test_hepaid_error_omits_unrecognized_or_unstructured_body`.

### [test_hepaid_product_probe_uses_only_the_test_host_and_accepts_test_secret](../tests/test_hepaid.py#L10)

- Inputs and fixtures set up in the test body.
- Operations `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `str`, `verify_test_product`.
- Expected checks `request.method == 'GET'` · `str(request.url) == f'{TEST_BASE_URL}/product'` · `request.headers['Authorization'] == f'Bearer {key}'`.
- Observed `test_hepaid_product_probe_uses_only_the_test_host_and_accepts_test_secret` passed.

### [test_hepaid_rejects_missing_public_or_live_key_before_network](../tests/test_hepaid.py#L24)

- Inputs and fixtures `key`.
- Operations `httpx.Client`, `httpx.MockTransport`, `pytest.fail`, `pytest.mark.parametrize`, `pytest.raises`, `verify_test_product`.
- Expected checks `pytest.raises(ProviderError, match='test secret required')`.
- Observed `test_hepaid_rejects_missing_public_or_live_key_before_network[]` passed, `test_hepaid_rejects_missing_public_or_live_key_before_network[hp_test_pk_fixture]` passed, `test_hepaid_rejects_missing_public_or_live_key_before_network[hp_live_sk_fixture]` passed.

### [test_hepaid_probe_does_not_accept_a_live_product_response](../tests/test_hepaid.py#L30)

- Inputs and fixtures set up in the test body.
- Operations `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `pytest.raises`, `verify_test_product`.
- Expected checks `pytest.raises(ProviderError, match='did not confirm')`.
- Observed `test_hepaid_probe_does_not_accept_a_live_product_response` passed.

### [test_hepaid_collection_recovery_only_reads_exact_test_reference_and_customer](../tests/test_hepaid.py#L39)

- Inputs and fixtures set up in the test body.
- Operations `HePaid`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `provider.verify_collection_account`, `pytest.raises`.
- Expected checks `request.method == 'GET'` · `request.url.path == '/v1/virtual-accounts/paysplit-va-fixture'` · `result.id == 'provider-account'` · `pytest.raises(ProviderError)` · `pytest.raises(ProviderError)`.
- Observed `test_hepaid_collection_recovery_only_reads_exact_test_reference_and_customer` passed.

### [test_hepaid_error_reads_after_httpx_hook_and_logs_only_allowlisted_diagnostics](../tests/test_hepaid.py#L64)

- Inputs and fixtures `caplog`.
- Operations `HePaid`, `HePaid(supplied_secret, client=client).call`, `hook_calls.append`, `httpx.ByteStream`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `json.dumps`, `json.dumps(payload).encode`, `pytest.raises`, `response.json`, `str`.
- Expected checks `hook_calls == [422]` · `error.status_code == 422` · `error.response_body == {'code': 'validation_failed', 'validation_fields': ['customer.email', 'identity.number']}` · `error.correlation_ids == {'x-request-id': correlation}` · `correlation in caplog.text` · `'validation_failed' in caplog.text` · `private not in caplog.text and supplied_secret not in caplog.text` · `str(error) == 'HePaid request failed'` · `request.method == 'POST'` · `pytest.raises(httpx.ResponseNotRead)` · `pytest.raises(HePaidHTTPError)`.
- Observed `test_hepaid_error_reads_after_httpx_hook_and_logs_only_allowlisted_diagnostics` passed.

### [test_hepaid_error_omits_unrecognized_or_unstructured_body](../tests/test_hepaid.py#L103)

- Inputs and fixtures `body`, `caplog`.
- Operations `HePaid`, `HePaid('hp_test_sk_fixture', client=client).call`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `pytest.mark.parametrize`, `pytest.raises`.
- Expected checks `caught.value.response_body == {'code': None, 'validation_fields': []}` · `'private' not in caplog.text` · `pytest.raises(HePaidHTTPError)`.
- Observed `test_hepaid_error_omits_unrecognized_or_unstructured_body[<html>private fixture</html>]` passed, `test_hepaid_error_omits_unrecognized_or_unstructured_body[{"error":{"code":"hp_test_sk_private"}}]` passed.

## test_hepaid_flow.py

Payment security and accounting. SQLite, signed local fixtures and controlled provider fake.

Implementation imports `app`, `app.config`, `app.db`, `app.finance`, `app.hepaid`, `app.main`, `app.models`.

### [test_hepaid_signed_credit_requires_attributable_funds](../tests/test_hepaid_flow.py#L20)

- Inputs and fixtures `monkeypatch`.
- Operations `Base.metadata.create_all`, `Beneficiary`, `CollectionAccount`, `HePaid`, `Provider`, `Settings`, `SplitRule`, `TestClient`, `User`, `Wallet`, `client.post`, `create_app`, `datetime.now`, `db.session`, `db.session.begin`, `hmac.digest`, `hmac.digest(secret.encode(), timestamp.encode() + b'.' + body, 'sha256').hex`, `int`, `json.dumps`, `json.dumps({'id': event_id, 'type': kind, 'mode': 'Test', 'data': {'transaction': {'reference': reference, 'virtualAccountId': account_id, 'amountPaid': 2000}}}).encode`, `len`, `list`, `monkeypatch.setattr`, `monkeypatch.setenv`, `next`, `paid_at.isoformat`, `pytest.raises`, `runtime._provider_event`, `runtime._transfer`, `runtime.finance`, `secret.encode`, `select`, `select(TransferIntent).where`, `service.balance`, `service.execute`, `service.record_pay_in`, `session.add`, `session.add_all`, `session.flush`, `session.scalars`, `session.scalars(select(Job.kind)).all`, `session.scalars(select(Journal)).first`, `session.scalars(select(PayIn)).first`, `session.scalars(select(ProviderEvent)).one`, `str`, `time.time`, `timestamp.encode`, `uuid4`.
- Expected checks `client.post(endpoint, content=body + b' ', headers=headers).status_code == 401` · `client.post(endpoint, content=body, headers=headers).status_code == 200` · `client.post(endpoint, content=body, headers=headers).status_code == 200` · `len(provider.transfers) == 1` · `not provider.credits` · `balance['reserved_kobo'] >= 400` · `balance['savings_kobo'] == 0` · `ref == reference` · `(bank, account) == ('035', '0000000001')` · `name == 'FIXTURE'` · `session.scalars(select(PayIn)).first() is None` · `session.scalars(select(Journal)).first() is None` · `session.scalars(select(Job.kind)).all() == ['provider_event']` · `pytest.raises(FinanceError, match='deposit_funding_unconfirmed')` · `pytest.raises(FinanceError, match='wallet_credit_confirmation_unavailable')`.
- Observed `test_hepaid_signed_credit_requires_attributable_funds` passed.

## test_password_recovery.py

Password recovery. Local listener and controlled auth HTTP fixtures.

Implementation imports `scripts`.

### [test_recovery_callback_accepts_one_code_without_echo](../tests/test_password_recovery.py#L25)

- Inputs and fixtures set up in the test body.
- Operations `invoke_callback`, `secret.encode`.
- Expected checks `code == secret` · `b'200 OK' in reply` · `b'Cache-Control: no-store' in reply` · `b'Referrer-Policy: no-referrer' in reply` · `secret.encode() not in reply` · `code == secret` · `b'409 Conflict' in reply`.
- Observed `test_recovery_callback_accepts_one_code_without_echo` passed.

### [test_recovery_rejects_unexpected_callback](../tests/test_password_recovery.py#L44)

- Inputs and fixtures `path`, `host`, `status`.
- Operations `invoke_callback`, `pytest.mark.parametrize`, `reply.split`.
- Expected checks `code is None` · `reply.split()[1] == status` · `b'code=one' not in reply`.
- Observed `test_recovery_rejects_unexpected_callback[/auth/callback?code=one-example.test-404]` passed, `test_recovery_rejects_unexpected_callback[/elsewhere?code=one-127.0.0.1:8765-404]` passed, `test_recovery_rejects_unexpected_callback[http://example.test/auth/callback?code=one-127.0.0.1:8765-404]` passed, `test_recovery_rejects_unexpected_callback[/auth/callback?code=one&code=-127.0.0.1:8765-400]` passed.

### [test_recovery_provider_error_is_sanitized_and_does_not_capture_code](../tests/test_password_recovery.py#L51)

- Inputs and fixtures set up in the test body.
- Operations `invoke_callback`.
- Expected checks `code is None` · `b'400 Bad Request' in reply` · `b'Supabase rejected the recovery link as invalid or expired.' in reply` · `b'private-fixture-detail' not in reply` · `b'unexpected-fixture-code' not in reply`.
- Observed `test_recovery_provider_error_is_sanitized_and_does_not_capture_code` passed.

### [test_configured_recovery_uses_pkce_and_does_not_print_secrets](../tests/test_password_recovery.py#L64)

- Inputs and fixtures `monkeypatch`, `capsys`, `verify_previous`.
- Operations `base64.urlsafe_b64encode`, `base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip`, `capsys.readouterr`, `challenge.decode`, `client`, `expected.insert`, `hashlib.sha256`, `hashlib.sha256(verifier.encode()).digest`, `httpx.MockTransport`, `httpx.Response`, `json.loads`, `len`, `monkeypatch.setattr`, `payload.get`, `pytest.fail`, `pytest.mark.parametrize`, `recovery.run`, `request.url.params.get`, `requests.append`, `str`, `verifier.encode`.
- Expected checks `requests == expected` · `str(request.url) == recovery.HOSTED_IDENTITY` · `request.headers['Authorization'] == f'Bearer {sign_in_token}'` · `'apikey' not in request.headers` · `'Sign in with previous password before recovery: HTTP 200' in output` · `'Sign in with previous password after recovery: HTTP 400' in output` · `value not in output` · `address == ('127.0.0.1', 8765)` · `handler is recovery.Callback` · `request.headers['apikey'] == publishable_key` · `request.url.params['redirect_to'] == recovery.REDIRECT_URL` · `payload == {'email': email, 'code_challenge': challenge.decode(), 'code_challenge_method': 's256'}` · `payload == {'auth_code': callback_code, 'code_verifier': verifier}` · `request.headers['Authorization'] == f'Bearer {recovery_token}'` · `payload == {'password': password}` · `payload == {'email': email, 'password': password}` · `verify_previous and payload['email'] == email`.
- Observed `test_configured_recovery_uses_pkce_and_does_not_print_secrets[False]` passed, `test_configured_recovery_uses_pkce_and_does_not_print_secrets[True]` passed.

## test_prembly.py

KYC adapter and verification. Controlled HTTP fixtures and local records.

Implementation imports `app.prembly`, `app.providers`.

### [test_prembly_requires_both_liveness_and_face_bound_identity](../tests/test_prembly.py#L26)

- Inputs and fixtures set up in the test body.
- Operations `Prembly`, `Prembly('test_sk_fixture', client=client).verify`, `httpx.Client`, `len`, `verify_fixture`.
- Expected checks `len(calls) == 2` · `Prembly('test_sk_fixture', client=client).verify('bvn', '00000000000') == ('identity', 'live')`.
- Observed `test_prembly_requires_both_liveness_and_face_bound_identity` passed.

### [test_prembly_never_accepts_partial_or_insufficient_evidence](../tests/test_prembly.py#L34)

- Inputs and fixtures `liveness`, `face`, `calls_expected`.
- Operations `Prembly`, `Prembly('test_sk_fixture', client=client).verify`, `httpx.Client`, `len`, `pytest.mark.parametrize`, `pytest.raises`, `verify_fixture`.
- Expected checks `len(calls) == calls_expected` · `pytest.raises(ProviderError)`.
- Observed `test_prembly_never_accepts_partial_or_insufficient_evidence[89-True-1]` passed, `test_prembly_never_accepts_partial_or_insufficient_evidence[99-False-2]` passed.

### [test_prembly_refuses_live_key](../tests/test_prembly.py#L42)

- Inputs and fixtures set up in the test body.
- Operations `Prembly`, `pytest.raises`.
- Expected checks `pytest.raises(ProviderError, match='test secret required')`.
- Observed `test_prembly_refuses_live_key` passed.

## test_providers.py

Provider verification and redaction. Controlled provider HTTP fixtures.

Implementation imports `app.providers`.

### [test_paystack_rejects_live_key](../tests/test_providers.py#L18)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `pytest.raises`.
- Expected checks `pytest.raises(ProviderError, match='test credentials')`.
- Observed `test_paystack_rejects_live_key` passed.

### [test_signed_paystack_webhook_validates_bytes_and_freshness](../tests/test_providers.py#L23)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `WEBHOOK_SECRET.encode`, `f'{timestamp}.'.encode`, `hmac.digest`, `hmac.digest(secret, f'{timestamp}.'.encode() + body, 'sha512').hex`, `paystack.verify_webhook`.
- Expected checks `paystack.verify_webhook(body, headers, now=timestamp + 5)` · `not paystack.verify_webhook(body, headers, now=timestamp + 301)` · `not paystack.verify_webhook(b'{"event":"charge.success"}', headers, now=timestamp)`.
- Observed `test_signed_paystack_webhook_validates_bytes_and_freshness` passed.

### [test_paystack_webhook_does_not_downgrade](../tests/test_providers.py#L35)

- Inputs and fixtures set up in the test body.
- Operations `PAYSTACK_KEY.encode`, `Paystack`, `Paystack(PAYSTACK_KEY).verify_webhook`, `hmac.digest`, `hmac.digest(PAYSTACK_KEY.encode(), body, 'sha512').hex`, `paystack.verify_webhook`.
- Expected checks `Paystack(PAYSTACK_KEY).verify_webhook(body, {'X-Paystack-Signature': legacy})` · `not paystack.verify_webhook(body, {'X-Paystack-Signature': legacy, 'Paystack-Signature': 'invalid'})`.
- Observed `test_paystack_webhook_does_not_downgrade` passed.

### [test_verified_paystack_deposit_has_strict_amount_and_receiver_binding](../tests/test_providers.py#L46)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `data.copy`, `data.update`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `paystack.verify_deposit`, `pytest.raises`.
- Expected checks `request.url.path == f'/transaction/verify/{REFERENCE}'` · `request.headers['authorization'] == f'Bearer {PAYSTACK_KEY}'` · `deposit.account_number == '0123456789'` · `deposit.customer_code == 'CUS_fixture'` · `(deposit.amount, deposit.fees) == (12300, 10)` · `deposit.paid_at.tzinfo is UTC` · `pytest.raises(ProviderError)`.
- Observed `test_verified_paystack_deposit_has_strict_amount_and_receiver_binding` passed.

### [test_paystack_funding_requires_a_matching_balance_credit](../tests/test_providers.py#L75)

- Inputs and fixtures set up in the test body.
- Operations `Deposit`, `Paystack`, `datetime.now`, `entries.append`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `paystack.deposit_funds_available`.
- Expected checks `request.url.path == '/balance/ledger'` · `not paystack.deposit_funds_available(deposit)` · `paystack.deposit_funds_available(deposit)` · `not paystack.deposit_funds_available(deposit)`.
- Observed `test_paystack_funding_requires_a_matching_balance_credit` passed.

### [test_paystack_dva_uses_only_test_bank](../tests/test_providers.py#L95)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `Paystack(PAYSTACK_KEY, client=client).create_collection_account`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `json.loads`.
- Expected checks `account.id == '100'` · `account.bank_name == 'Test Bank'` · `request.url.path == '/dedicated_account'` · `json.loads(request.content) == {'customer': 'CUS_fixture', 'preferred_bank': 'test-bank'}`.
- Observed `test_paystack_dva_uses_only_test_bank` passed.

### [test_transfer_uses_same_reference_for_post_and_verification](../tests/test_providers.py#L112)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `data.update`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `json.loads`, `paystack.initiate_transfer`, `paystack.verify_transfer`, `requests.append`.
- Expected checks `requests == ['/transfer', f'/transfer/verify/{REFERENCE}']` · `(transfer.status, transfer.recipient_code, transfer.fees) == ('success', RECIPIENT, 10)` · `paystack.initiate_transfer(REFERENCE, 12300, RECIPIENT).status == 'pending'` · `json.loads(request.content) == {'reference': REFERENCE, 'source': 'balance', 'amount': 12300, 'recipient': RECIPIENT, 'currency': 'NGN'}`.
- Observed `test_transfer_uses_same_reference_for_post_and_verification` passed.

### [test_provider_error_does_not_expose_payload_and_does_not_retry_transfer_post](../tests/test_providers.py#L139)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `paystack.initiate_transfer`, `pytest.raises`, `requests.append`, `str`.
- Expected checks `requests == ['POST']` · `caught.value.status_code == 500` · `'sensitive provider data' not in str(caught.value)` · `pytest.raises(ProviderError)`.
- Observed `test_provider_error_does_not_expose_payload_and_does_not_retry_transfer_post` passed.

### [test_dojah_requires_successful_id_and_liveness_on_server_verification](../tests/test_providers.py#L155)

- Inputs and fixtures set up in the test body.
- Operations `Dojah`, `dojah.verify_status`, `dojah.widget_config`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `pytest.raises`, `str`.
- Expected checks `request.url.host == 'sandbox.dojah.io'` · `request.url.params['reference_id'] == REFERENCE` · `request.headers['authorization'] == 'private-fixture'` · `config['p_key'] == 'public-fixture'` · `'private-fixture' not in str(config)` · `dojah.verify_status(REFERENCE).status == 'verified'` · `dojah.verify_status(REFERENCE).status == 'failed'` · `dojah.verify_status(REFERENCE).status == 'pending'` · `pytest.raises(ProviderError)`.
- Observed `test_dojah_requires_successful_id_and_liveness_on_server_verification` passed.

### [test_dojah_hmac_binds_exact_payload](../tests/test_providers.py#L184)

- Inputs and fixtures set up in the test body.
- Operations `Dojah`, `WEBHOOK_SECRET.encode`, `dojah.verify_webhook`, `hmac.digest`, `hmac.digest(WEBHOOK_SECRET.encode(), body, 'sha256').hex`.
- Expected checks `dojah.verify_webhook(body, {'X-Dojah-Signature': signature})` · `not dojah.verify_webhook(b'{"status":true}', {'X-Dojah-Signature': signature})` · `not dojah.verify_webhook(body, {'X-Dojah-Signature-V2': signature})`.
- Observed `test_dojah_hmac_binds_exact_payload` passed.

### [test_resend_uses_durable_notification_id_as_request_key](../tests/test_providers.py#L193)

- Inputs and fixtures set up in the test body.
- Operations `Resend`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `json.loads`, `resend.send_email`.
- Expected checks `result == 'email-fixture'` · `request.url.host == 'api.resend.com'` · `request.headers['idempotency-key'] == 'notification-123'` · `json.loads(request.content)['to'] == ['recipient@example.test']`.
- Observed `test_resend_uses_durable_notification_id_as_request_key` passed.

### [test_paystack_refund_requeries_processed_test_rows_for_same_dva_transaction](../tests/test_providers.py#L207)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `provider.verify_refunds`, `pytest.raises`, `request.url.path.startswith`, `row.copy`, `row.update`.
- Expected checks `request.method == 'GET'` · `request.url.path == '/refund'` · `request.url.params['transaction'] == '123'` · `request.url.params['reference'] == 'refund-fixture'` · `(refund.reference, refund.amount, refund.refunded_at.tzinfo) == ('57', 500, UTC)` · `pytest.raises(ProviderError)`.
- Observed `test_paystack_refund_requeries_processed_test_rows_for_same_dva_transaction` passed.

### [test_collection_recovery_reads_existing_test_account_and_matches_customer](../tests/test_providers.py#L241)

- Inputs and fixtures set up in the test body.
- Operations `Paystack`, `httpx.Client`, `httpx.MockTransport`, `httpx.Response`, `provider.verify_collection_account`, `pytest.raises`.
- Expected checks `request.method == 'GET'` · `request.url.path == '/dedicated_account/100'` · `provider.verify_collection_account('100', 'CUS_fixture').id == '100'` · `pytest.raises(ProviderError)`.
- Observed `test_collection_recovery_reads_existing_test_account_and_matches_customer` passed.

## test_provisioning.py

Provisioning and duplicate prevention. Local repository fixtures and controlled provider responses.

Implementation imports `app.db`, `app.finance`, `app.models`, `app.money`, `app.providers`, `app.provisioning`.

Module fixtures `setup`.

### [test_existing_account_is_returned_without_new_submission](../tests/test_provisioning.py#L68)

- Inputs and fixtures `setup`.
- Operations `_post`, `db.session`, `find_provisioning`.
- Expected checks `_post(db, user_id) == _post(db, user_id)` · `(fake.customer_calls, fake.account_calls) == (1, 1)` · `find_provisioning(session, user_id).status == 'done'`.
- Observed `test_existing_account_is_returned_without_new_submission` passed.

### [test_unknown_customer_outcome_retains_guard](../tests/test_provisioning.py#L76)

- Inputs and fixtures `setup`.
- Operations `_post`, `claim_jobs`, `db.session`, `find_provisioning`, `get_collection`, `pytest.raises`, `session.get`.
- Expected checks `first.value.status_code == 502` · `repeat.value.status_code == 409` · `(fake.customer_calls, fake.account_calls) == (1, 0)` · `claim_jobs(db, kinds=['collection_provision'], limit=10) == []` · `job.payload == {'phase': 'customer_unconfirmed'}` · `status.value.detail == {'code': 'collection_provisioning_already_started'}` · `pytest.raises(HTTPException)` · `pytest.raises(HTTPException)` · `pytest.raises(HTTPException)`.
- Observed `test_unknown_customer_outcome_retains_guard` passed.

### [test_unknown_account_outcome_only_accepts_verified_matching_recovery](../tests/test_provisioning.py#L95)

- Inputs and fixtures `setup`.
- Operations `VirtualAccount`, `_post`, `attach_verified_account`, `db.session`, `find_provisioning`, `pytest.raises`.
- Expected checks `timeout.value.status_code == 502` · `repeat.value.status_code == 409` · `_post(db, user_id)['account_number'] == fake.account.account_number` · `(fake.customer_calls, fake.account_calls) == (1, 1)` · `attached.provider_customer_code == fake.customer_code` · `attach_verified_account(session, user_id, fake.account).id == attached.id` · `find_provisioning(session, user_id).status == 'done'` · `pytest.raises(HTTPException)` · `pytest.raises(HTTPException)` · `pytest.raises(FinanceError, match='state_conflict')`.
- Observed `test_unknown_account_outcome_only_accepts_verified_matching_recovery` passed.

### [test_concurrent_request_does_not_submit_or_wait_on_provider_call](../tests/test_provisioning.py#L118)

- Inputs and fixtures `setup`.
- Operations `Event`, `ThreadPoolExecutor`, `fake.entered.wait`, `fake.release.set`, `first.result`, `os.getenv`, `os.getenv('TEST_DATABASE_URL', '').startswith`, `pool.submit`, `pytest.mark.skipif`, `pytest.raises`, `second.result`.
- Expected checks `(fake.customer_calls, fake.account_calls) == (1, 1)` · `first.result(timeout=10)['account_number'] == fake.account.account_number` · `fake.entered.wait(timeout=10)` · `duplicate.value.status_code == 409` · `pytest.raises(HTTPException)`.
- Observed `test_concurrent_request_does_not_submit_or_wait_on_provider_call` passed.

## test_refund_worker.py

Refund and reconciliation. Local repository fixtures and controlled provider responses.

Implementation imports `app`, `app.db`, `app.finance`, `app.models`, `app.providers`.

### [test_refund_worker_replays_verified_inbox_without_crediting_twice](../tests/test_refund_worker.py#L13)

- Inputs and fixtures `monkeypatch`.
- Operations `Base.metadata.create_all`, `CollectionAccount`, `Database`, `FinanceService`, `Refund`, `User`, `database.session`, `database.session.begin`, `datetime.now`, `finance.balance`, `finance.record_pay_in`, `monkeypatch.setattr`, `pytest.raises`, `record_provider_event`, `runtime._provider_event`, `runtime.drain`, `runtime.request_event_reconciliation`, `select`, `select(Job).where`, `session.add`, `session.flush`, `session.scalar`, `session.scalars`, `session.scalars(select(Job).where(Job.kind == 'provider_event_verify')).one`, `session.scalars(select(PayInRefund)).one`.
- Expected checks `runtime.drain(database, limit=2) == 2` · `job.status == 'done'` · `row.amount_kobo == 200` · `finance.balance(user.id)['available_kobo'] == 800` · `(transaction_reference, refund_reference) == ('test-deposit', 'provider-refund')` · `pytest.raises(FinanceError, match='provider_event_not_eligible')`.
- Observed `test_refund_worker_replays_verified_inbox_without_crediting_twice` passed.

## test_webhook_ingress.py

Webhook validation and durable recording. SQLite and locally signed bodies.

Implementation imports `app.config`, `app.db`, `app.main`, `app.models`, `app.providers`.

### [test_paystack_webhook_authentication_durable_ack_and_deduplication](../tests/test_webhook_ingress.py#L14)

- Inputs and fixtures `monkeypatch`.
- Operations `Base.metadata.create_all`, `Paystack`, `Settings`, `TestClient`, `app.state.db.session`, `client.post`, `create_app`, `hmac.digest`, `hmac.digest(test_key.encode(), body, 'sha512').hex`, `monkeypatch.setattr`, `range`, `select`, `session.scalar`, `session.scalars`, `session.scalars(select(Job)).one`, `session.scalars(select(ProviderEvent)).one`, `str`, `test_key.encode`.
- Expected checks `client.post(url, content=body, headers={'X-Paystack-Signature': 'invalid'}).status_code == 401` · `session.scalar(select(ProviderEvent)) is None` · `response.status_code == 200` · `event.payload == {'amount': 60000000}` · `job.reference == str(event.id)` · `job.kind == 'provider_event'`.
- Observed `test_paystack_webhook_authentication_durable_ack_and_deduplication` passed.

### [test_paystack_refund_ingress_does_not_persist_customer_data_or_trust_amount](../tests/test_webhook_ingress.py#L37)

- Inputs and fixtures `monkeypatch`.
- Operations `Base.metadata.create_all`, `Paystack`, `Settings`, `TestClient`, `app.state.db.session`, `client.post`, `create_app`, `hmac.digest`, `hmac.digest(test_key.encode(), body, 'sha512').hex`, `json.dumps`, `json.dumps({'event': 'refund.processed', 'data': {**data, 'domain': domain}}).encode`, `monkeypatch.setattr`, `select`, `session.scalars`, `session.scalars(select(ProviderEvent)).one`, `test_key.encode`.
- Expected checks `response.status_code == expected` · `event.provider_reference == 'deposit-fixture'` · `event.payload == {'refund_reference': 'refund-fixture'}`.
- Observed `test_paystack_refund_ingress_does_not_persist_customer_data_or_trust_amount` passed.

### [test_flutterwave_signed_evidence_is_deduplicated_without_dispatch](../tests/test_webhook_ingress.py#L61)

- Inputs and fixtures `monkeypatch`.
- Operations `Base.metadata.create_all`, `Settings`, `TestClient`, `app.state.db.session`, `base64.b64encode`, `base64.b64encode(hmac.digest(secret.encode(), body, 'sha256')).decode`, `client.post`, `create_app`, `hmac.digest`, `monkeypatch.delenv`, `monkeypatch.setenv`, `range`, `secret.encode`, `select`, `session.scalar`, `session.scalars`, `session.scalars(select(ProviderEvent)).one`.
- Expected checks `client.post(endpoint, content=body, headers=headers).status_code == 503` · `client.post(endpoint, content=body).status_code == 401` · `client.post(endpoint, content=body + b' ', headers=headers).status_code == 401` · `client.post(endpoint, content=b'x' * 262145).status_code == 413` · `session.scalar(select(ProviderEvent)) is None` · `client.post(endpoint, content=body, headers=headers).status_code == 200` · `(event.provider, event.provider_reference, event.payload) == ('flutterwave', 'chg_fixture', {})` · `session.scalar(select(Job)) is None`.
- Observed `test_flutterwave_signed_evidence_is_deduplicated_without_dispatch` passed.
