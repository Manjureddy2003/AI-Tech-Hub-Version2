import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import jwt
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.app.api.routes.admin import router, get_admin_service
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.referrals import router as referrals_router
from backend.app.models.referrals import ReferralProfileInput, ReferralReviewInput, ReferralListingInput
from backend.app.services.admin_service import AdminService
from backend.app.services.activity_service import record_user_activity
from backend.app.services.auth_service import AuthService, get_auth_service
from backend.app.services.payment_service import PaymentService
from backend.app.services.referral_service import ReferralService, get_referral_service
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID


class AdminTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = SimpleNamespace(auth_db_path=Path(directory.name) / 'auth.db',
            jwt_secret_key='test-secret-that-is-at-least-thirty-two-characters', jwt_expiry_minutes=10080,
            google_client_id='google-test-client', referral_admin_emails=('listed@example.com',),
            razorpay_key_id='test', razorpay_key_secret='secret', razorpay_webhook_secret='secret')
        self.auth = AuthService(self.settings)
        self.referrals = ReferralService(self.settings)
        self.payments = PaymentService(self.settings)
        self.service = AdminService(self.auth, self.referrals, self.payments)
        self.user_token, self.user = self.auth.signup('Test User', 'user@example.com', 'user-password')
        self.auth.provision_admin('Owner', 'admin@example.com', 'admin-password-123')
        self.admin_token, self.admin_response = self.auth.admin_login('admin@example.com', 'admin-password-123')
        self.admin = self.auth.get_admin_from_token(self.admin_token)
        app = FastAPI()
        app.middleware('http')(record_user_activity)
        for item in (router, auth_router, referrals_router):
            app.include_router(item, prefix='/api/v1')
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_referral_service] = lambda: self.referrals
        app.dependency_overrides[get_admin_service] = lambda: self.service
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.headers = {'Authorization': f'Bearer {self.admin_token}'}

    def assert_http(self, code, function, *args):
        with self.assertRaises(HTTPException) as caught:
            function(*args)
        self.assertEqual(caught.exception.status_code, code)

    def submit(self, user=None):
        user = user or self.auth.get_user_from_token(self.user_token)
        self.referrals.save_profile(user, ReferralProfileInput(role='applicant', experience='fresher',
            contact_email=user.email, profile_url='https://example.com/profile',
            evidence_url='https://example.com/evidence', verification_note='Evidence of identity and experience.', consent=True))
        return user

    def test_public_credentials_cannot_access_admin_endpoints(self):
        for path in ('/admin/me', '/admin/overview', '/admin/users', '/admin/profiles',
                     '/admin/records/activity', '/admin/records/payments', '/referrals/admin/profiles'):
            self.assertEqual(self.client.get('/api/v1' + path).status_code, 401)
            response = self.client.get('/api/v1' + path, headers={'Authorization': f'Bearer {self.user_token}'})
            self.assertEqual(response.status_code, 403)
        for path, body in ((f'/admin/users/{self.user.id}/status', {'blocked': True, 'reason': 'Reviewed abuse'}),
                           (f'/admin/profiles/{self.user.id}', {'status': 'approved', 'note': 'Identity checked'}),
                           ('/admin/listings/1', {'active': False})):
            self.assertEqual(self.client.patch('/api/v1' + path, headers={'Authorization': f'Bearer {self.user_token}'}, json=body).status_code, 403)
        self.assertEqual(self.client.post('/api/v1/admin/login', json={'email': self.user.email, 'password': 'user-password'}).status_code, 401)

    def test_email_allowlist_and_signup_role_cannot_grant_admin(self):
        token, _ = self.auth.signup('Listed', 'listed@example.com', 'user-password')
        self.assert_http(403, self.auth.get_admin_from_token, token)
        response = self.client.post('/api/v1/auth/signup', json={'name': 'Fake Admin', 'email': 'fake@example.com', 'password': 'user-password', 'role': 'admin'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.auth.get_user_from_token(response.json()['access_token']).role, 'user')
        self.assert_http(403, self.referrals.require_admin, self.auth.get_user_from_token(token))

    def test_admin_session_cannot_be_obtained_from_public_login(self):
        self.assertEqual(self.client.post('/api/v1/auth/login', json={'email': 'admin@example.com', 'password': 'admin-password-123'}).status_code, 403)
        self.assertEqual(self.client.get('/api/v1/auth/me', headers=self.headers).status_code, 403)
        self.assertEqual(self.client.get('/api/v1/admin/me', headers=self.headers).status_code, 200)
        claims = jwt.decode(self.admin_token, self.settings.jwt_secret_key, algorithms=['HS256'])
        self.assertEqual(claims['session_type'], 'admin')
        from datetime import datetime, UTC
        self.assertLessEqual(claims['exp'] - datetime.now(UTC).timestamp(), 3600)
        with patch('backend.app.services.auth_service.google_id_token.verify_oauth2_token', return_value={
            'iss': 'accounts.google.com', 'sub': 'google-owner', 'email': 'admin@example.com', 'email_verified': True}):
            self.assert_http(403, self.auth.login_with_google, 'credential')

    def test_block_revokes_sessions_and_unblock_requires_fresh_login(self):
        self.submit()
        self.referrals.review(self.admin, self.user.id, ReferralReviewInput(status='approved', note='Identity verified'))
        with self.auth._connect() as db:
            db.execute("UPDATE referral_profiles SET employee_status='approved',role='both',company='Example' WHERE user_id=?", (self.user.id,))
        listing = self.referrals.create_listing(self.auth.get_user_from_token(self.user_token), ReferralListingInput(
            job_id='JOB-1', title='Engineer', location='Remote', eligibility='both',
            job_url='https://example.com/jobs/1', description='Engineering position with Python and API work.'))
        self.assertEqual(len(self.referrals.listings()), 1)
        response = self.client.patch(f'/api/v1/admin/users/{self.user.id}/status', headers=self.headers, json={'blocked': True, 'reason': 'Repeated abuse reported'})
        self.assertEqual(response.status_code, 200)
        self.assert_http(403, self.auth.get_user_from_token, self.user_token)
        self.assert_http(403, self.auth.login, self.user.email, 'user-password')
        self.assertEqual(self.referrals.listings(), [])
        self.assert_http(403, self.referrals._approved, self._connection(), self.user.id, 'applicant')
        self.assertEqual(self.client.patch(f"/api/v1/admin/listings/{listing['id']}", headers=self.headers, json={'active': True}).status_code, 409)
        self.client.patch(f'/api/v1/admin/users/{self.user.id}/status', headers=self.headers, json={'blocked': False, 'reason': 'Appeal accepted after review'})
        self.assert_http(401, self.auth.get_user_from_token, self.user_token)
        new_token, _ = self.auth.login(self.user.email, 'user-password')
        self.assertEqual(self.auth.get_user_from_token(new_token).id, self.user.id)
        self.assertEqual(len(self.referrals.listings()), 1)
        with self.auth._connect() as db:
            actions = [row[0] for row in db.execute("SELECT action FROM user_activity WHERE user_id=?", (self.admin.id,))]
        self.assertIn('block_user', actions)
        self.assertIn('unblock_user', actions)

    def _connection(self):
        import sqlite3
        connection = sqlite3.connect(self.settings.auth_db_path)
        connection.row_factory = sqlite3.Row
        self.addCleanup(connection.close)
        return connection

    def test_review_blocked_profile_and_admin_account_block_are_rejected(self):
        self.submit()
        self.service.set_block(self.admin, self.user.id, True, 'Reviewing abuse')
        self.assertEqual(self.client.patch(f'/api/v1/admin/profiles/{self.user.id}', headers=self.headers, json={'status': 'approved', 'note': 'Identity verified'}).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/v1/admin/users/{self.admin.id}/status', headers=self.headers, json={'blocked': True, 'reason': 'Wrong account'}).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/v1/admin/users/{self.user.id}/status', headers=self.headers, json={'blocked': True, 'reason': '     '}).status_code, 422)

    def test_admin_logout_and_console_password_reset_revoke_tokens(self):
        self.assertEqual(self.client.post('/api/v1/admin/logout', headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/admin/users', headers=self.headers).status_code, 401)
        token, _ = self.auth.admin_login('admin@example.com', 'admin-password-123')
        self.auth.provision_admin('Owner', 'admin@example.com', 'replacement-password')
        self.assert_http(401, self.auth.get_admin_from_token, token)

    def test_admin_login_attempts_are_limited(self):
        for _ in range(5):
            self.assert_http(401, self.auth.admin_login, 'admin@example.com', 'wrong-password')
        self.assert_http(429, self.auth.admin_login, 'admin@example.com', 'admin-password-123')

    def test_sample_account_is_local_opt_in_test_only_and_cannot_take_payments(self):
        self.submit()
        with self.auth._connect() as db:
            db.execute("UPDATE referral_profiles SET role='employee',employee_status='pending',company='Example',company_email='user@example.com' WHERE user_id=?", (self.user.id,))
        self.settings.referral_sample_account_enabled = True
        self.settings.razorpay_key_id = 'rzp_test_sample'
        self.referrals._gateway = Mock()
        body = {'status': 'approved', 'note': 'Local approval workflow test', 'linked_account_id': SAMPLE_LINKED_ACCOUNT_ID}
        path = f'/api/v1/admin/profiles/{self.user.id}'
        with TestClient(self.client.app, base_url='http://127.0.0.1', client=('127.0.0.1', 50001)) as local:
            self.assertEqual(local.get('/api/v1/admin/overview', headers=self.headers).json()['sample_linked_account_id'], SAMPLE_LINKED_ACCOUNT_ID)
            self.settings.referral_sample_account_enabled = False
            self.assertEqual(local.patch(path, headers=self.headers, json=body).status_code, 400)
            self.settings.referral_sample_account_enabled = True
            self.settings.razorpay_key_id = 'rzp_live_sample'
            self.assertEqual(local.patch(path, headers=self.headers, json=body).status_code, 400)
            self.assertIsNone(local.get('/api/v1/admin/overview', headers=self.headers).json()['sample_linked_account_id'])
            self.settings.razorpay_key_id = 'rzp_test_sample'
            with TestClient(self.client.app, base_url='https://platform.example', client=('127.0.0.1', 50002)) as remote_host:
                self.assertEqual(remote_host.patch(path, headers=self.headers, json=body).status_code, 400)
            with TestClient(self.client.app, base_url='http://localhost', client=('203.0.113.20', 50003)) as remote_client:
                self.assertEqual(remote_client.patch(path, headers=self.headers, json=body).status_code, 400)
            response = local.patch(path, headers=self.headers, json=body)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()['sample_account'])
            self.referrals._gateway.assert_not_called()
            profile = local.get('/api/v1/admin/profiles', headers=self.headers).json()['items'][0]
            self.assertTrue(profile['sample_account'])
            self.assertTrue(profile['employee_review'])
            self.assertEqual(profile['employee_status'], 'approved')
            events = local.get('/api/v1/admin/records/activity', headers=self.headers).json()['items']
            self.assertTrue(any(event['action'] == 'profile_sample_approved' for event in events))
            employee = self.auth.get_user_from_token(self.user_token)
            listing = self.referrals.create_listing(employee, ReferralListingInput(job_id='SAMPLE-JOB', title='Engineer', location='Remote', eligibility='both', job_url='https://example.com/jobs/1', description='Engineering position with Python and API work.'))
            applicant_token, _ = self.auth.signup('Applicant', 'applicant@example.com', 'user-password')
            applicant = self.auth.get_user_from_token(applicant_token)
            self.submit(applicant)
            self.referrals.review(self.admin, applicant.id, ReferralReviewInput(status='approved', note='Identity checked'))
            for enabled, key in [(True, 'rzp_test_sample'), (False, 'rzp_live_sample')]:
                self.settings.referral_sample_account_enabled = enabled
                self.settings.razorpay_key_id = key
                self.assert_http(409, self.referrals.create_order, applicant, listing['id'])
            self.referrals._gateway.assert_not_called()
            with self.auth._connect() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM referral_requests').fetchone()[0], 0)
            # Replacing a sample with a real account requires normal provider verification.
            self.referrals._gateway.return_value = {'id': 'acc_verifiedReal'}
            response = local.patch(path, headers=self.headers, json={**body, 'linked_account_id': 'acc_verifiedReal'})
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json()['sample_account'])
            self.referrals._gateway.assert_called_once_with('GET', '/accounts/acc_verifiedReal')
            self.assertFalse(local.get('/api/v1/admin/profiles', headers=self.headers).json()['items'][0]['sample_account'])

    def test_user_activity_records_operations_without_bodies_or_tokens(self):
        headers = {'Authorization': f'Bearer {self.user_token}'}
        self.assertEqual(self.client.get('/api/v1/referrals/dashboard', headers=headers).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/auth/me', headers=headers).status_code, 200)
        payload = {'role': 'applicant', 'experience': 'fresher', 'contact_email': self.user.email,
            'profile_url': 'https://example.com', 'evidence_url': 'https://example.com/evidence',
            'verification_note': 'PRIVATE BODY MUST NOT BE LOGGED', 'consent': True}
        self.assertEqual(self.client.put('/api/v1/referrals/profile', headers=headers, json=payload).status_code, 200)
        result = self.client.get('/api/v1/admin/records/activity?status=user', headers=self.headers).json()['items']
        self.assertEqual(len(result), 2)
        self.assertEqual({item['action'] for item in result}, {'profile', 'dashboard'})
        self.assertNotIn(self.user_token, str(result))
        self.assertNotIn('PRIVATE BODY', str(result))

    def test_admin_lists_user_detail_search_and_audit_hide_secrets(self):
        self.submit()
        response = self.client.patch(f'/api/v1/admin/profiles/{self.user.id}', headers=self.headers, json={'status': 'rejected', 'note': 'Please submit clearer evidence'})
        self.assertEqual(response.status_code, 200)
        for path in ('/admin/users', f'/admin/users/{self.user.id}', '/admin/profiles', '/admin/records/activity', '/admin/records/listings', '/admin/records/requests', '/admin/records/payments', '/admin/records/withdrawals', '/admin/overview'):
            response = self.client.get('/api/v1' + path, headers=self.headers)
            self.assertEqual(response.status_code, 200, path)
            self.assertNotIn('password_hash', response.text)
            self.assertNotIn('jwt_secret', response.text)
        self.assertEqual(self.client.get('/api/v1/admin/users?q=unmatched', headers=self.headers).json()['total'], 0)
        result = self.client.get('/api/v1/admin/profiles?status=rejected', headers=self.headers).json()
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['review_note'], 'Please submit clearer evidence')
        self.assertEqual(self.client.get('/api/v1/admin/users?limit=1&offset=1', headers=self.headers).json()['items'], [])
        events = self.client.get('/api/v1/admin/records/activity', headers=self.headers).json()['items']
        self.assertTrue(any(event['action'] == 'profile_rejected' for event in events))

    def test_upgrade_keeps_existing_user_accounts_and_tokens(self):
        import sqlite3
        path = Path(self.settings.auth_db_path).with_name('legacy.db')
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,password_hash TEXT,created_at TEXT)')
            db.execute("INSERT INTO users VALUES(1,'Legacy','legacy@example.com','unused','2026-01-01')")
            db.commit()
        settings = SimpleNamespace(auth_db_path=path, jwt_secret_key=self.settings.jwt_secret_key, jwt_expiry_minutes=60)
        auth = AuthService(settings)
        from datetime import datetime, timedelta, UTC
        token = jwt.encode({'sub': '1', 'exp': datetime.now(UTC) + timedelta(minutes=10)}, settings.jwt_secret_key, algorithm='HS256')
        self.assertEqual(auth.get_user_from_token(token).email, 'legacy@example.com')
        self.assert_http(403, auth.get_admin_from_token, token)


if __name__ == '__main__':
    unittest.main()
