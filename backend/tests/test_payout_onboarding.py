import json
import time
import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException

from backend.tests import test_referral_sample_payments as sample_tests
from backend.app.models.referrals import ReferralPayoutInput, ReferralReviewInput


class PayoutOnboardingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = sample_tests.SamplePaymentTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.service, self.settings = self.fixture.service, self.fixture.settings
        self.employee, self.admin = self.fixture.employee, self.fixture.admin
        self.settings.razorpay_key_id = 'rzp_live_<fixture-original>'
        self.settings.referral_sample_account_enabled = False
        self.settings.referral_sample_payments_enabled = False
        self.settings.payout_data_encryption_key = Fernet.generate_key().decode()
        self.body = {'account_holder_name': 'Manu Kumar', 'phone': '+919876543210',
                     'account_number': '123456789012', 'account_number_confirmation': '123456789012',
                     'ifsc': 'HDFC0001234', 'pan': 'ABCPD1234E', 'consent': True}
        self.bank_status = 'pending'
        self.settlement_id = 'sa_Onboarding123'
        self.service._gateway = Mock(side_effect=self.gateway)

    def product(self):
        return {'id': 'acc_prd_Onboarding123', 'account_id': 'acc_Onboarding123', 'product_name': 'route',
                'activation_status': 'activated', 'requirements': [], 'active_configuration': {
                    'settlement_accounts': [{'id': self.settlement_id, 'method': 'bank_account', 'active': True,
                                            'verification_status': self.bank_status, 'bank_account': {
                                                'account_number': 'XXXXXXXX9012', 'beneficiary_name': 'Manu Kumar',
                                                'code': 'HDFC0001234', 'currency': 'INR', 'is_default': True}}]}}

    def gateway(self, method, path, payload=None, *, headers=None):
        if method == 'POST' and path == '/accounts':
            self.assertTrue(headers.get('Idempotency-Key'))
            return {'id': 'acc_Onboarding123', 'reference_id': payload['reference_id'], 'product_config': self.product()}
        if method == 'GET' and '/products/' in path:
            return self.product()
        if method == 'GET' and path == '/accounts/acc_Onboarding123':
            return {'id': 'acc_Onboarding123'}
        if method == 'POST' and path == '/orders':
            return {'id': 'order_Onboarding123', 'amount': payload['amount'], 'currency': 'INR'}
        raise AssertionError(f'Unexpected mocked provider call: {method} {path}')

    def submit(self, *, process=True):
        return self.service.payout.submit(self.employee, ReferralPayoutInput(**self.body), process=process)

    def assert_http(self, code, function, *args, **kwargs):
        with self.assertRaises(HTTPException) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.status_code, code)

    def test_encrypted_pending_data_and_masked_public_views(self):
        result = self.submit(process=False)
        self.assertEqual(result['payout_account']['status'], 'queued')
        with self.service._connect() as db:
            row = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
            encrypted = row['encrypted_payload']
            self.assertNotIn(self.body['account_number'], encrypted)
            self.assertNotIn(self.body['pan'], encrypted)
            plain = Fernet(self.settings.payout_data_encryption_key.encode()).decrypt(encrypted.encode())
            self.assertEqual(json.loads(plain)['legal_info']['pan'], self.body['pan'])
        self.service.payout.process(self.employee)
        self.assertEqual(self.service.payout.summary(self.employee.id)['bank_last4'], '9012')
        with self.service._connect() as db:
            self.assertEqual(db.execute('SELECT encrypted_payload FROM referral_payout_accounts').fetchone()[0], '')
        for response in [self.fixture.client.get('/api/v1/referrals/dashboard', headers=self.fixture.employee_headers),
                         self.fixture.client.get('/api/v1/admin/profiles', headers=self.fixture.admin_headers),
                         self.fixture.client.get(f'/api/v1/admin/users/{self.employee.id}', headers=self.fixture.admin_headers)]:
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(self.body['account_number'], response.text)
            self.assertNotIn(self.body['pan'], response.text)
            self.assertNotIn('encrypted_payload', response.text)
            self.assertNotIn('payload_digest', response.text)
        content = self.settings.auth_db_path.read_bytes()
        self.assertNotIn(self.body['account_number'].encode(), content)
        self.assertNotIn(self.body['pan'].encode(), content)

    def test_bank_verification_then_admin_approval_links_account_automatically(self):
        self.submit()
        review = ReferralReviewInput(status='approved', note='Employment and payout identity checked.')
        self.assert_http(409, self.service.payout.review, self.admin, self.employee.id, review)
        self.bank_status = 'verified'
        response = self.fixture.client.patch(f'/api/v1/admin/profiles/{self.employee.id}/payout', headers=self.fixture.admin_headers,
                                            json=review.model_dump())
        self.assertEqual(response.status_code, 200)
        with self.service._connect() as db:
            profile = self.service._profile(db, self.employee.id)
            self.assertEqual(profile['linked_account_id'], 'acc_Onboarding123')
            self.assertEqual(profile['payout_last4'], '9012')
            self.assertEqual(profile['employee_status'], 'approved')
        self.assertEqual(self.service.payout.summary(self.employee.id)['status'], 'approved')
        order = self.service.create_order(self.fixture.applicant, self.fixture.listing)
        self.assertTrue(order['key_id'].startswith('rzp_live_'))
        self.assertEqual(self.service._gateway.call_args.args[2]['transfers'][0]['account'], 'acc_Onboarding123')

    def test_timeout_retry_reuses_the_exact_body_and_idempotency_key(self):
        self.submit(process=False)
        calls = []
        def provider(method, path, payload=None, *, headers=None):
            calls.append((deepcopy(payload), deepcopy(headers)))
            if len(calls) == 1:
                raise HTTPException(502, 'Provider timeout')
            return self.gateway(method, path, payload, headers=headers)
        self.service._gateway.side_effect = provider
        self.service.payout.process(self.employee)
        self.assertEqual(self.service.payout.summary(self.employee.id)['status'], 'needs_attention')
        self.service.payout.process(self.employee)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(self.service.payout.summary(self.employee.id)['status'], 'verification_pending')
        self.assert_http(409, self.service.payout.submit, self.employee,
                         ReferralPayoutInput(**{**self.body, 'account_number': '777777779012', 'account_number_confirmation': '777777779012'}))

    def test_worker_lease_and_duplicate_submission_prevent_multiple_accounts(self):
        self.submit(process=False)
        self.submit(process=False)
        with self.service._connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM referral_payout_accounts').fetchone()[0], 1)
            db.execute('UPDATE referral_payout_accounts SET processing_until=?', (time.time() + 120,))
        self.service.payout.process(self.employee)
        self.service._gateway.assert_not_called()
        with self.service._connect() as db:
            db.execute('UPDATE referral_payout_accounts SET processing_until=?', (time.time() - 1,))
        self.service.payout.process(self.employee)
        self.assertEqual(self.service._gateway.call_count, 1)

    def test_validation_does_not_echo_bank_or_pan_inputs(self):
        for override in [{'ifsc': 'INVALID'}, {'account_number_confirmation': '999999999999'},
                         {'pan': 'WRONGPAN12'}, {'consent': False}, {'unexpected': self.body['account_number']}]:
            response = self.fixture.client.post('/api/v1/referrals/payout-account', headers=self.fixture.employee_headers,
                                                json={**self.body, **override})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(self.body['account_number'], response.text)
            self.assertNotIn(self.body['pan'], response.text)
            self.assertTrue(all('input' not in error for error in response.json()['detail']))
        self.service._gateway.assert_not_called()

    def test_ownership_blocking_and_missing_encryption_key(self):
        self.assert_http(403, self.service.payout.submit, self.fixture.applicant, ReferralPayoutInput(**self.body))
        self.assertEqual(self.fixture.client.post('/api/v1/admin/profiles/999/payout/sync', headers=self.fixture.employee_headers).status_code, 403)
        self.settings.payout_data_encryption_key = None
        self.assert_http(503, self.submit)
        self.service._gateway.assert_not_called()

    def test_provider_rejection_allows_corrected_details_without_plaintext_retention(self):
        failure = HTTPException(502, 'Provider declined')
        failure.provider_status = 400
        failure.provider_error_kind = 'validation'
        failure.provider_field = 'legal_info.pan'
        self.service._gateway.side_effect = failure
        self.submit()
        summary = self.service.payout.summary(self.employee.id)
        self.assertFalse(summary['can_retry'])
        self.assertTrue(summary['can_resubmit'])
        self.assertIn('Correct bank details', summary['note'])
        with self.service._connect() as db:
            original = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
            self.assertEqual(original['provider_status'], 'failed')
            self.assertEqual(original['encrypted_payload'], '')
        self.service._gateway.side_effect = self.gateway
        self.submit()
        with self.service._connect() as db:
            new = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
            self.assertNotEqual(original['request_key'], new['request_key'])

    def test_access_denied_http_400_preserves_saved_setup_for_an_identical_retry(self):
        from backend.app.services.referral_service import ReferralService
        calls = []
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET linked_account_id='' WHERE user_id=?", (self.employee.id,))

        def provider(method, url, **kwargs):
            calls.append((method, url, deepcopy(kwargs['json']), deepcopy(kwargs['headers'])))
            request = httpx.Request(method, url)
            if len(calls) <= 2:
                return httpx.Response(400, json={'error': {'code': 'BAD_REQUEST_ERROR', 'reason': 'NA',
                    'field': None, 'description': 'Access Denied'}}, request=request)
            return httpx.Response(200, json={'id': 'acc_Onboarding123',
                'reference_id': kwargs['json']['reference_id'], 'product_config': self.product()}, request=request)

        self.service._gateway = Mock(side_effect=lambda *args, **kwargs: ReferralService._gateway(self.service, *args, **kwargs))
        with patch('backend.app.services.referral_service.httpx.request', side_effect=provider):
            result = self.submit()['payout_account']
            self.assertEqual(result['provider_status'], 'setup_blocked')
            self.assertTrue(result['can_retry'])
            self.assertFalse(result['can_resubmit'])
            self.assertIn('access', result['note'].lower())
            self.assertIn('linked-account', result['note'])
            self.assertNotIn('rejected the payout details', result['note'])
            self.assertNotIn('Correct bank details', result['note'])
            with self.service._connect() as db:
                original = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                self.assertTrue(original['encrypted_payload'])
                self.assertFalse(original['provider_account_id'])
                self.assertEqual(original['review_status'], 'pending')
            self.assertFalse(self.service.dashboard(self.employee)['payout_ready'])
            self.assert_http(409, self.service.payout.review, self.admin, self.employee.id,
                             ReferralReviewInput(status='approved', note='Bank holder checked.'))
            with self.service._connect() as db:
                unchanged = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                self.assertEqual(unchanged['encrypted_payload'], original['encrypted_payload'])
                self.assertEqual(unchanged['request_key'], original['request_key'])
                self.assertEqual(unchanged['review_status'], 'pending')
                self.assertFalse(self.service._profile(db, self.employee.id)['linked_account_id'])
            # Repeated submission cannot manufacture a fresh provider request.
            self.submit()
            self.assertEqual(len(calls), 2)
            self.assert_http(409, self.service.payout.submit, self.employee,
                             ReferralPayoutInput(**{**self.body, 'ifsc': 'HDFC0005678'}))
            result = self.service.payout.process(self.employee)['payout_account']
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(calls[0], calls[2])
        self.assertEqual(result['provider_status'], 'verification_pending')
        with self.service._connect() as db:
            recovered = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
            self.assertEqual(recovered['request_key'], original['request_key'])
            self.assertEqual(recovered['encrypted_payload'], '')
            self.assertEqual(recovered['review_status'], 'pending')
            self.assertFalse(self.service._profile(db, self.employee.id)['linked_account_id'])

    def test_unknown_http_rejections_preserve_original_request_without_replacement(self):
        from backend.app.services.referral_service import ReferralService
        for status in (400, 422):
            with self.subTest(status=status):
                with self.service._connect() as db:
                    db.execute('DELETE FROM referral_payout_accounts')
                self.submit(process=False)
                with self.service._connect() as db:
                    original = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                response = httpx.Response(status, json={'error': {'code': 'BAD_REQUEST_ERROR', 'reason': 'NA',
                    'field': None, 'description': 'Unrecognized provider response'}},
                    request=httpx.Request('POST', 'https://api.razorpay.com/v2/accounts'))
                self.service._gateway = Mock(side_effect=lambda *args, **kwargs: ReferralService._gateway(self.service, *args, **kwargs))
                with patch('backend.app.services.referral_service.httpx.request', return_value=response):
                    result = self.service.payout.process(self.employee)['payout_account']
                self.assertEqual(result['provider_status'], 'needs_attention')
                self.assertTrue(result['can_retry'])
                self.assertFalse(result['can_resubmit'])
                self.assertNotIn('rejected the payout details', result['note'])
                with self.service._connect() as db:
                    unchanged = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                    self.assertEqual(unchanged['encrypted_payload'], original['encrypted_payload'])
                    self.assertEqual(unchanged['request_key'], original['request_key'])
                    self.assertEqual(unchanged['payload_digest'], original['payload_digest'])
                self.assert_http(409, self.service.payout.submit, self.employee,
                                 ReferralPayoutInput(**{**self.body, 'ifsc': 'HDFC0005678'}))
                self.assertEqual(self.submit()['payout_account']['provider_status'], 'needs_attention')

    def test_bank_verification_failure_preserves_attempt_until_provider_reconciliation(self):
        from backend.app.services.referral_service import ReferralService
        for error in [{'reason': 'bank_account_verification_failed'},
                      {'description': 'Bank account verification failed'}]:
            with self.subTest(error=error):
                with self.service._connect() as db:
                    db.execute('DELETE FROM referral_payout_accounts')
                    db.execute("UPDATE referral_profiles SET linked_account_id='' WHERE user_id=?", (self.employee.id,))
                self.submit(process=False)
                with self.service._connect() as db:
                    original = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                response = httpx.Response(422, json={'error': {'code': 'BAD_REQUEST_ERROR',
                    'field': 'settlement_accounts[0].bank_account.account_number', **error}},
                    request=httpx.Request('POST', 'https://api.razorpay.com/v2/accounts'))
                self.service._gateway = Mock(side_effect=lambda *args, **kwargs: ReferralService._gateway(self.service, *args, **kwargs))
                with patch('backend.app.services.referral_service.httpx.request', return_value=response) as request:
                    result = self.service.payout.process(self.employee)['payout_account']
                    self.assertEqual(result['provider_status'], 'needs_attention')
                    self.assertIn('reconcile', result['note'])
                    self.assertTrue(result['can_retry'])
                    self.assertFalse(result['can_resubmit'])
                    self.assert_http(409, self.service.payout.review, self.admin, self.employee.id,
                                     ReferralReviewInput(status='approved', note='Bank holder checked.'))
                    self.assertEqual(request.call_count, 2)
                    self.assertEqual(self.submit()['payout_account']['provider_status'], 'needs_attention')
                    self.assertEqual(request.call_count, 2)
                    self.assert_http(409, self.service.payout.submit, self.employee,
                                     ReferralPayoutInput(**{**self.body, 'ifsc': 'HDFC0005678'}))
                with self.service._connect() as db:
                    unchanged = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                    self.assertTrue(unchanged['encrypted_payload'])
                    self.assertEqual(unchanged['encrypted_payload'], original['encrypted_payload'])
                    self.assertEqual(unchanged['request_key'], original['request_key'])
                    self.assertEqual(unchanged['payload_digest'], original['payload_digest'])
                    self.assertEqual(unchanged['review_status'], 'pending')
                    self.assertFalse(unchanged['provider_account_id'])
                    self.assertFalse(self.service._profile(db, self.employee.id)['linked_account_id'])
                self.assertFalse(self.service.dashboard(self.employee)['payout_ready'])

    def test_configuration_rejections_keep_encrypted_setup_and_reuse_it_on_admin_retry(self):
        for status, field, feature_disabled, expected in [
            (401, '', False, 'merchant credentials'),
            (403, '', False, 'linked-account API access'),
            (404, '', False, 'could not find'),
            (400, '', True, 'Integration Manager'),
            (400, 'profile', False, 'different linked-account'),
        ]:
            with self.subTest(status=status, field=field, feature_disabled=feature_disabled):
                with self.service._connect() as db:
                    db.execute('DELETE FROM referral_payout_accounts')
                calls = []
                failure = HTTPException(502, 'Private provider response')
                failure.provider_status = status
                failure.provider_field = field
                failure.provider_feature_disabled = feature_disabled
                def provider(method, path, payload=None, *, headers=None):
                    calls.append((method, path, deepcopy(payload), deepcopy(headers)))
                    if len(calls) == 1:
                        raise failure
                    return self.gateway(method, path, payload, headers=headers)
                self.service._gateway.side_effect = provider
                result = self.submit()['payout_account']
                self.assertEqual(result['provider_status'], 'setup_blocked')
                self.assertTrue(result['can_retry'])
                self.assertFalse(result['can_resubmit'])
                self.assertIn(expected, result['note'])
                self.assertFalse(self.service.dashboard(self.employee)['payout_ready'])
                with self.service._connect() as db:
                    row = db.execute('SELECT * FROM referral_payout_accounts').fetchone()
                    self.assertTrue(row['encrypted_payload'])
                    self.assertNotIn(self.body['account_number'], row['encrypted_payload'])
                    self.assertEqual(row['review_status'], 'pending')
                # A duplicate submission must not replace the blocked attempt.
                self.submit()
                self.assertEqual(len(calls), 1)
                response = self.fixture.client.post(f'/api/v1/admin/profiles/{self.employee.id}/payout/sync',
                                                    headers=self.fixture.admin_headers)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['payout_account']['provider_status'], 'verification_pending')
                self.assertEqual(calls[0], calls[1])
                with self.service._connect() as db:
                    self.assertEqual(db.execute('SELECT encrypted_payload FROM referral_payout_accounts').fetchone()[0], '')

    def test_replacement_credentials_can_retry_a_confirmed_configuration_rejection(self):
        failure = HTTPException(502, 'Invalid credentials')
        failure.provider_status = 401
        self.service._gateway.side_effect = failure
        self.submit()
        original = (deepcopy(self.service._gateway.call_args.args), deepcopy(self.service._gateway.call_args.kwargs))
        self.settings.razorpay_key_id = 'rzp_live_<fixture-replacement>'
        self.service._gateway.side_effect = self.gateway
        self.service.payout.process(self.employee)
        self.assertEqual((self.service._gateway.call_args.args, self.service._gateway.call_args.kwargs), original)
        self.assertEqual(self.service.payout.summary(self.employee.id)['provider_status'], 'verification_pending')

    def test_credential_change_after_timeout_cannot_start_another_merchant_setup(self):
        self.service._gateway.side_effect = HTTPException(502, 'Timeout')
        self.submit()
        self.settings.razorpay_key_id = 'rzp_live_<fixture-replacement>'
        self.service._gateway.reset_mock()
        self.assert_http(409, self.service.payout.process, self.employee)
        self.service._gateway.assert_not_called()
        self.assertTrue(self.service.payout.summary(self.employee.id)['can_retry'])

    def test_existing_account_conflict_preserves_original_attempt(self):
        failure = HTTPException(502, 'Account already exists')
        failure.provider_status = 409
        self.service._gateway.side_effect = failure
        result = self.submit()['payout_account']
        self.assertEqual(result['provider_status'], 'needs_attention')
        self.assertIn('reconcile', result['note'])
        self.assertFalse(result['can_resubmit'])
        self.assertTrue(result['can_retry'])
        with self.service._connect() as db:
            self.assertTrue(db.execute('SELECT encrypted_payload FROM referral_payout_accounts').fetchone()[0])
        changed = ReferralPayoutInput(**{**self.body, 'ifsc': 'HDFC0005678'})
        self.assert_http(409, self.service.payout.submit, self.employee, changed)

    def test_admin_decline_preserves_provider_recovery_guidance(self):
        failure = HTTPException(502, 'Route access denied')
        failure.provider_status = 403
        self.service._gateway.side_effect = failure
        original = self.submit()['payout_account']
        self.service.payout.review(self.admin, self.employee.id,
                                  ReferralReviewInput(status='rejected', note='Merchant access needs to be resolved.'))
        result = self.service.payout.summary(self.employee.id)
        self.assertEqual(result['note'], original['note'])
        self.assertEqual(result['review_status'], 'rejected')
        self.assertTrue(result['can_retry'])
        self.assertFalse(result['can_resubmit'])

    def test_legacy_failed_attempt_explains_resubmission_and_cannot_be_approved(self):
        self.submit(process=False)
        with self.service._connect() as db:
            db.execute("UPDATE referral_payout_accounts SET provider_status='failed',encrypted_payload='',note=?",
                       ('Razorpay did not accept payout setup. Check your details; an admin may need to enable Route for this merchant.',))
        result = self.service.payout.summary(self.employee.id)
        self.assertIn('removed', result['note'])
        self.assertIn('Correct bank details', result['note'])
        self.assertFalse(result['can_retry'])
        self.assertTrue(result['can_resubmit'])
        self.assert_http(409, self.service.payout.review, self.admin, self.employee.id,
                         ReferralReviewInput(status='approved', note='Bank holder checked.'))
        self.service._gateway.assert_not_called()
        self.assertEqual(self.service.payout.summary(self.employee.id)['review_status'], 'pending')

    def test_legacy_generic_invalid_details_note_does_not_blame_unconfirmed_bank_inputs(self):
        self.submit(process=False)
        with self.service._connect() as db:
            db.execute("UPDATE referral_payout_accounts SET provider_status='failed',encrypted_payload='',note=?",
                       ('Razorpay rejected the payout details. Check the account holder name, PAN, bank account number and IFSC. '
                        'The employee must open Referrals > Wallet > Correct bank details and submit again. '
                        'If the details are correct, an admin must review the onboarding requirements with Razorpay.',))
        result = self.service.payout.summary(self.employee.id)
        self.assertIn('removed', result['note'])
        self.assertIn('access', result['note'].lower())
        self.assertIn('reason was not retained', result['note'])
        self.assertIn('Correct bank details', result['note'])
        self.assertNotIn('Check the account holder name, PAN, bank account number and IFSC', result['note'])
        self.assertNotIn('rejected the payout details', result['note'])
        self.assertFalse(result['can_retry'])
        self.assertTrue(result['can_resubmit'])

    def test_error_while_refreshing_existing_account_does_not_allow_replacement(self):
        self.submit()
        failure = HTTPException(502, 'Invalid bank details during refresh')
        failure.provider_status = 422
        self.service._gateway.side_effect = failure
        result = self.service.payout.process(self.employee)['payout_account']
        self.assertEqual(result['provider_status'], 'needs_attention')
        self.assertTrue(result['can_retry'])
        self.assertFalse(result['can_resubmit'])
        self.assertEqual(result['provider_account_id'], 'acc_Onboarding123')

    def test_gateway_uses_only_known_error_fields_without_exposing_provider_values(self):
        from backend.app.services.referral_service import ReferralService
        for field, expected_field in [('legal_info.pan', 'legal_info.pan'),
                                      ('settlement_accounts[0].bank_account.code', 'settlement_accounts[0].bank_account.code'),
                                      (self.body['pan'], ''), (['unexpected'], '')]:
            with self.subTest(field=field):
                response = httpx.Response(400, json={'error': {'field': field, 'reason': self.body['pan'],
                    'description': f"Rejected {self.body['account_number']} {self.body['pan']}",
                    'metadata': self.body}}, request=httpx.Request('POST', 'https://api.razorpay.com/v2/accounts'))
                with patch('backend.app.services.referral_service.httpx.request', return_value=response):
                    with self.assertRaises(HTTPException) as caught:
                        ReferralService._gateway(self.service, 'POST', '/accounts', {})
                failure = caught.exception
                self.assertEqual(failure.provider_status, 400)
                self.assertEqual(failure.provider_field, expected_field)
                self.assertFalse(failure.provider_feature_disabled)
                state, note = self.service.payout._failure(failure, sync=False)
                self.assertEqual(state, 'failed' if expected_field else 'needs_attention')
                if expected_field == 'legal_info.pan':
                    self.assertIn('Check the individual PAN', note)
                self.assertNotIn(self.body['pan'], note)
                self.assertNotIn(self.body['account_number'], note)
                self.assertNotIn(self.body['pan'], str(vars(failure)))
                self.assertNotIn(self.body['account_number'], str(vars(failure)))

    def test_gateway_handles_feature_access_errors_and_non_json_provider_responses(self):
        from backend.app.services.referral_service import ReferralService
        for body in [{'error': {'reason': 'feature_not_enabled'}}, {'error': None}, [], 'bad gateway']:
            with self.subTest(body=body):
                kwargs = {'text': body} if isinstance(body, str) else {'json': body}
                response = httpx.Response(400, **kwargs, request=httpx.Request('POST', 'https://api.razorpay.com/v2/accounts'))
                with patch('backend.app.services.referral_service.httpx.request', return_value=response):
                    with self.assertRaises(HTTPException) as caught:
                        ReferralService._gateway(self.service, 'POST', '/accounts', {})
                self.assertEqual(caught.exception.provider_feature_disabled, body == {'error': {'reason': 'feature_not_enabled'}})

    def test_destination_changes_cannot_become_verified_on_a_later_refresh(self):
        self.bank_status = 'verified'
        self.submit()
        self.service.payout.review(self.admin, self.employee.id, ReferralReviewInput(status='approved', note='Identity checked.'))
        self.settlement_id = 'sa_ChangedDestination'
        self.service.payout.process(self.employee)
        self.service.payout.process(self.employee)
        self.assertEqual(self.service.payout.summary(self.employee.id)['provider_status'], 'needs_attention')
        self.assert_http(409, self.service.create_order, self.fixture.applicant, self.fixture.listing)
        with self.service._connect() as db:
            self.assertEqual(db.execute('SELECT settlement_id FROM referral_payout_accounts').fetchone()[0], 'sa_Onboarding123')

    def test_mode_mismatch_and_manual_account_substitution_are_rejected(self):
        self.bank_status = 'verified'
        self.submit()
        self.assert_http(400, self.service.payout.review, self.admin, self.employee.id,
                         ReferralReviewInput(status='approved', note='Reviewed bank.', linked_account_id='acc_OtherPerson'))
        self.settings.razorpay_key_id = 'rzp_test_changedMode'
        self.assert_http(409, self.service.payout.process, self.employee)

    def test_pending_employee_can_submit_without_a_manual_account_approval_cycle(self):
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET status='pending',employee_status='pending',linked_account_id='' WHERE user_id=?", (self.employee.id,))
        response = self.fixture.client.post('/api/v1/referrals/payout-account', headers=self.fixture.employee_headers, json=self.body)
        self.assertEqual(response.status_code, 200)
        self.bank_status = 'verified'
        self.service.review(self.admin, self.employee.id, ReferralReviewInput(status='approved', note='Employment and identity verified.'))
        self.assertEqual(self.service.dashboard(self.employee)['profile']['status'], 'approved')
        self.assertEqual(self.service.payout.summary(self.employee.id)['review_status'], 'pending')
        self.service.payout.review(self.admin, self.employee.id, ReferralReviewInput(status='approved', note='Bank holder checked.'))
        self.assertTrue(self.service.dashboard(self.employee)['payout_ready'])

    def test_employment_approval_needs_no_bank_and_does_not_enable_checkout(self):
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET status='pending',employee_status='pending',linked_account_id='' WHERE user_id=?", (self.employee.id,))
        response = self.fixture.client.patch(f'/api/v1/admin/profiles/{self.employee.id}', headers=self.fixture.admin_headers,
                                            json={'status': 'approved', 'note': 'Employment evidence checked.'})
        self.assertEqual(response.status_code, 200)
        dashboard = self.service.dashboard(self.employee)
        self.assertEqual(dashboard['profile']['employee_status'], 'approved')
        self.assertIsNone(dashboard['payout_account'])
        self.assertFalse(dashboard['payout_ready'])
        self.assertFalse(self.service.listings()[0]['payout_ready'])
        self.service._gateway.assert_not_called()
        self.assert_http(409, self.service.create_order, self.fixture.applicant, self.fixture.listing)
        self.service._gateway.assert_not_called()
        self.submit()
        self.assertEqual(self.service.dashboard(self.employee)['profile']['employee_status'], 'approved')
        self.assertFalse(self.service.dashboard(self.employee)['payout_ready'])

    def test_bank_approval_requires_employment_and_an_independent_admin(self):
        self.bank_status = 'verified'
        self.submit()
        review = ReferralReviewInput(status='approved', note='Bank evidence checked.')
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET employee_status='pending' WHERE user_id=?", (self.employee.id,))
        self.assert_http(409, self.service.payout.review, self.admin, self.employee.id, review)
        self.assertEqual(self.service.payout.summary(self.employee.id)['review_status'], 'pending')
        response = self.fixture.client.patch(f'/api/v1/admin/profiles/{self.employee.id}/payout',
                                            headers=self.fixture.employee_headers, json=review.model_dump())
        self.assertEqual(response.status_code, 403)
        self.assert_http(403, self.service.payout.review, self.admin, self.admin.id, review)

    def test_bank_reviews_stay_visible_after_employment_approval(self):
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET linked_account_id='' WHERE user_id=?", (self.employee.id,))
        self.bank_status = 'verified'
        self.submit()
        queue = self.fixture.client.get('/api/v1/admin/profiles?status=pending', headers=self.fixture.admin_headers).json()
        self.assertIn(self.employee.id, [p['user_id'] for p in queue['items']])
        self.assertGreater(self.fixture.admin_service.overview()['pending_profiles'], 0)
        self.service.payout.review(self.admin, self.employee.id, ReferralReviewInput(status='approved', note='Bank holder checked.'))
        self.assertTrue(self.service.listings()[0]['payout_ready'])
        queue = self.fixture.client.get('/api/v1/admin/profiles?status=pending', headers=self.fixture.admin_headers).json()
        self.assertNotIn(self.employee.id, [p['user_id'] for p in queue['items']])
        self.service.payout.review(self.admin, self.employee.id, ReferralReviewInput(status='rejected', note='Bank evidence needs a further check.'))
        self.assertFalse(self.service.dashboard(self.employee)['payout_ready'])
        self.assert_http(409, self.service.create_order, self.fixture.applicant, self.fixture.listing)
        self.service.payout.review(self.admin, self.employee.id, ReferralReviewInput(status='approved', note='Further evidence checked.'))
        self.assertTrue(self.service.dashboard(self.employee)['payout_ready'])

    def test_account_creation_uses_v2_and_idempotency_header(self):
        response = httpx.Response(200, json={'id': 'acc_Check'}, request=httpx.Request('POST', 'https://api.razorpay.com/v2/accounts'))
        from backend.app.services.referral_service import ReferralService
        with patch('backend.app.services.referral_service.httpx.request', return_value=response) as request:
            ReferralService._gateway(self.service, 'POST', '/accounts', {'type': 'route'}, headers={'Idempotency-Key': 'saved-key'})
        self.assertEqual(request.call_args.args[1], 'https://api.razorpay.com/v2/accounts')
        self.assertEqual(request.call_args.kwargs['headers']['Idempotency-Key'], 'saved-key')


if __name__ == '__main__':
    unittest.main()
