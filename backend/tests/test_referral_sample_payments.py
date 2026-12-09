import hashlib
import hmac
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.app.api.routes.admin import router as admin_router, get_admin_service
from backend.app.api.routes.referrals import router
from backend.app.models.referrals import ReferralProfileInput, ReferralReviewInput, ReferralListingInput, ReferralSamplePaymentInput
from backend.app.services.admin_service import AdminService
from backend.app.services.auth_service import AuthService, get_auth_service
from backend.app.services.payment_service import PaymentService
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID
from backend.app.services.referral_service import ReferralService, get_referral_service


class SamplePaymentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = SimpleNamespace(auth_db_path=Path(directory.name) / 'auth.db',
            jwt_secret_key='sample-tests-secret-at-least-thirty-two-characters', jwt_expiry_minutes=60,
            razorpay_key_id='rzp_test_sample', razorpay_key_secret='secret', razorpay_webhook_secret='webhook',
            referral_sample_account_enabled=True, referral_sample_payments_enabled=True)
        self.auth = AuthService(self.settings)
        self.service = ReferralService(self.settings)
        self.payments = PaymentService(self.settings)
        self.admin_service = AdminService(self.auth, self.service, self.payments)
        self.auth.provision_admin('Admin', 'admin@example.com', 'sample-admin-password')
        self.admin_token, _ = self.auth.admin_login('admin@example.com', 'sample-admin-password')
        self.admin = self.auth.get_admin_from_token(self.admin_token)
        self.applicant_token, _ = self.auth.signup('Applicant', 'applicant@example.com', 'user-password')
        self.employee_token, _ = self.auth.signup('Employee', 'employee@example.com', 'user-password')
        self.stranger_token, _ = self.auth.signup('Stranger', 'stranger@example.com', 'user-password')
        self.applicant = self.auth.get_user_from_token(self.applicant_token)
        self.employee = self.auth.get_user_from_token(self.employee_token)
        self.service._gateway = Mock(side_effect=AssertionError('Sample flows must never call Razorpay'))
        for user, role in [(self.applicant, 'applicant'), (self.employee, 'employee')]:
            self.service.save_profile(user, ReferralProfileInput(role=role, experience='fresher',
                contact_email=user.email, profile_url='https://example.com/profile', evidence_url='https://example.com/evidence',
                verification_note='Local sample identity and employment evidence.', consent=True,
                company='Example' if role == 'employee' else '', company_email='employee@example.com' if role == 'employee' else ''))
            self.service.review(self.admin, user.id, ReferralReviewInput(status='approved', note='Local sample review',
                linked_account_id=SAMPLE_LINKED_ACCOUNT_ID if role == 'employee' else ''), local_request=True)
        self.listing = self.service.create_listing(self.employee, ReferralListingInput(job_id='SAMPLE-1', title='Engineer',
            location='Remote', eligibility='both', job_url='https://example.com/job', description='Local sample Python engineering opportunity.'))['id']
        self.app = FastAPI()
        self.app.include_router(router, prefix='/api/v1')
        self.app.include_router(admin_router, prefix='/api/v1')
        self.app.dependency_overrides[get_auth_service] = lambda: self.auth
        self.app.dependency_overrides[get_referral_service] = lambda: self.service
        self.app.dependency_overrides[get_admin_service] = lambda: self.admin_service
        self.client = TestClient(self.app, base_url='http://127.0.0.1', client=('127.0.0.1', 50000))
        self.addCleanup(self.client.close)
        self.headers = {'Authorization': f'Bearer {self.applicant_token}'}
        self.employee_headers = {'Authorization': f'Bearer {self.employee_token}'}
        self.admin_headers = {'Authorization': f'Bearer {self.admin_token}'}
        self.body = {'listing_id': self.listing, 'consent': True}

    def assert_http(self, code, function, *args, **kwargs):
        with self.assertRaises(HTTPException) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.status_code, code)

    def complete(self):
        response = self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_complete_sample_unlocks_both_participants_without_charging(self):
        job = self.client.get('/api/v1/referrals/listings', headers=self.headers).json()['listings'][0]
        self.assertTrue(job['sample_checkout_available'])
        self.assertNotIn('linked_account_id', job)
        self.assertNotIn('contact_email', job)
        result = self.complete()
        self.assertTrue(result['sample_payment'])
        self.assertTrue(result['contact_unlocked'])
        self.assertFalse(result['captured'])
        self.assertEqual(result['amount'], 2500)
        request_id = result['request_id']
        path = f'/api/v1/referrals/requests/{request_id}/contact'
        self.assertEqual(self.client.get(path, headers=self.headers).json()['email'], self.employee.email)
        self.assertEqual(self.client.get(path, headers=self.employee_headers).json()['email'], self.applicant.email)
        self.assertEqual(self.client.get(path, headers={'Authorization': f'Bearer {self.stranger_token}'}).status_code, 404)
        row = self.client.get('/api/v1/referrals/dashboard', headers=self.headers).json()['requests'][0]
        self.assertTrue(row['sample_payment'])
        self.assertEqual(row['payment_status'], 'sample')
        self.assertTrue(row['order_id'].startswith('sample_order_'))
        sync = self.client.post(f'/api/v1/referrals/requests/{request_id}/sync', headers=self.headers).json()
        self.assertTrue(sync['sample_payment'])
        self.assertFalse(sync['captured'])
        self.service._gateway.assert_not_called()

    def test_auth_consent_and_server_pricing_are_required(self):
        path = '/api/v1/referrals/sample-payments'
        self.assertEqual(self.client.post(path, json=self.body).status_code, 401)
        for body in ({'listing_id': self.listing}, {**self.body, 'consent': False}, {**self.body, 'amount': 1}):
            self.assertEqual(self.client.post(path, headers=self.headers, json=body).status_code, 422)
        self.assertEqual(self.client.post(path, headers=self.employee_headers, json=self.body).status_code, 400)
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET experience='experienced' WHERE user_id=?", (self.applicant.id,))
        self.assertEqual(self.complete()['amount'], 5000)
        self.service._gateway.assert_not_called()

    def test_remote_live_keys_and_disabled_modes_cannot_use_sample(self):
        for field in ['referral_sample_payments_enabled', 'referral_sample_account_enabled']:
            setattr(self.settings, field, False)
            self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 403)
            setattr(self.settings, field, True)
        self.settings.razorpay_key_id = 'rzp_live_sample'
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 403)
        self.settings.razorpay_key_id = 'rzp_test_sample'
        for host, address in [('https://platform.example', '127.0.0.1'), ('http://localhost', '203.0.113.21')]:
            with TestClient(self.app, base_url=host, client=(address, 50001)) as remote:
                self.assertFalse(remote.get('/api/v1/referrals/listings', headers=self.headers).json()['listings'][0]['sample_checkout_available'])
                self.assertEqual(remote.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 403)
        result = self.complete()
        with TestClient(self.app, base_url='https://platform.example', client=('127.0.0.1', 50002)) as remote:
            self.assertEqual(remote.get(f"/api/v1/referrals/requests/{result['request_id']}/contact", headers=self.headers).status_code, 403)
        self.settings.referral_sample_payments_enabled = False
        self.assertEqual(self.client.get(f"/api/v1/referrals/requests/{result['request_id']}/contact", headers=self.headers).status_code, 403)
        self.service._gateway.assert_not_called()

    def test_approval_blocking_and_eligibility_checks_still_apply(self):
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET status='pending' WHERE user_id=?", (self.applicant.id,))
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 403)
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET status='approved' WHERE user_id=?", (self.applicant.id,))
            db.execute("UPDATE referral_listings SET eligibility='experienced' WHERE id=?", (self.listing,))
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 400)
        with self.service._connect() as db:
            db.execute("UPDATE referral_listings SET eligibility='both' WHERE id=?", (self.listing,))
            db.execute("UPDATE users SET blocked_at='2026-10-14' WHERE id=?", (self.employee.id,))
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 403)
        self.service._gateway.assert_not_called()

    def test_duplicate_and_concurrent_clicks_create_one_sample(self):
        payload = ReferralSamplePaymentInput(**self.body)
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(lambda _: self.service.sample_payment(self.applicant, payload, local_request=True), range(3)))
        self.assertEqual(len({result['request_id'] for result in results}), 1)
        self.assertEqual(self.complete()['request_id'], results[0]['request_id'])
        with self.service._connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM referral_requests').fetchone()[0], 1)
        self.service._gateway.assert_not_called()

    def test_real_accounts_and_existing_provider_orders_cannot_be_simulated(self):
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET linked_account_id='acc_realAccount' WHERE user_id=?", (self.employee.id,))
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 409)
        with self.service._connect() as db:
            db.execute('UPDATE referral_profiles SET linked_account_id=? WHERE user_id=?', (SAMPLE_LINKED_ACCOUNT_ID, self.employee.id))
            db.execute("""INSERT INTO referral_requests(listing_id,applicant_id,employee_id,amount,linked_account_id,order_id,created_at,payout_mode)
                VALUES (?,?,?,?,?,'order_realExisting','2026-10-14','wallet')""", (self.listing, self.applicant.id, self.employee.id, 2500, 'acc_realAccount'))
        self.assertEqual(self.client.post('/api/v1/referrals/sample-payments', headers=self.headers, json=self.body).status_code, 409)
        with self.service._connect() as db:
            row = db.execute('SELECT * FROM referral_requests').fetchone()
            self.assertEqual(row['order_id'], 'order_realExisting')
            self.assertEqual(row['status'], 'awaiting_payment')
        self.service._gateway.assert_not_called()

    def test_samples_never_fund_wallets_revenue_or_provider_verification(self):
        result = self.complete()
        request_id = result['request_id']
        self.assertEqual(self.client.patch(f'/api/v1/referrals/requests/{request_id}', headers=self.employee_headers,
            json={'status': 'referred', 'note': 'Local sample referral submitted', 'proof_url':'https://example.com/proof'}).status_code, 200)
        self.assertEqual(self.service.wallet.summary(self.employee.id)['total_earned'], 0)
        self.assertEqual(self.admin_service.overview()['referral_revenue'], 0)
        self.assert_http(409, self.service.wallet.withdraw, self.employee)
        with self.service._connect() as db:
            row = db.execute('SELECT * FROM referral_requests WHERE id=?', (request_id,)).fetchone()
            self.service.wallet.record_credit(db, row)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM referral_wallet_credits').fetchone()[0], 0)
        self.assert_http(400, self.service._confirm_payment, row, {'status': 'captured'})
        payload = SimpleNamespace(razorpay_order_id=row['order_id'], razorpay_payment_id='pay_fake', razorpay_signature='0' * 64)
        self.assert_http(400, self.service.verify_payment, self.applicant, payload)
        event = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': {'id': 'pay_fake', 'order_id': row['order_id']}}}}).encode()
        signature = hmac.new(b'webhook', event, hashlib.sha256).hexdigest()
        self.service.webhook(event, signature)
        self.service._gateway.assert_not_called()


if __name__ == '__main__':
    unittest.main()
