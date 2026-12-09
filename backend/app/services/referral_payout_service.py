"""Employee-owned Route onboarding; public views contain masked bank details only."""
import hashlib
import hmac
import json
import re
import time
from datetime import UTC, datetime
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from backend.app.services.auth_service import AuthService
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID


class ReferralPayoutService:
    def __init__(self, referrals):
        self.referrals = referrals
        with referrals._connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS referral_payout_accounts (
                user_id INTEGER PRIMARY KEY, provider_account_id TEXT UNIQUE, product_id TEXT,
                settlement_id TEXT, provider_mode TEXT NOT NULL, credential_fingerprint TEXT NOT NULL,
                holder_name TEXT NOT NULL, bank_last4 TEXT NOT NULL, ifsc TEXT NOT NULL,
                provider_status TEXT NOT NULL, activation_status TEXT NOT NULL DEFAULT '',
                bank_verification TEXT NOT NULL DEFAULT '', review_status TEXT NOT NULL DEFAULT 'pending',
                review_note TEXT NOT NULL DEFAULT '', reviewed_by INTEGER, reviewed_at TEXT,
                note TEXT NOT NULL DEFAULT '', request_key TEXT NOT NULL, payload_digest TEXT NOT NULL,
                encrypted_payload TEXT NOT NULL DEFAULT '', processing_token TEXT, processing_until REAL,
                consent_at TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')

    def _cipher(self):
        key = getattr(self.referrals.settings, 'payout_data_encryption_key', None)
        try:
            return Fernet(key.encode() if isinstance(key, str) else key)
        except (TypeError, ValueError):
            raise HTTPException(503, 'Secure payout setup is not configured. Contact the platform administrator.') from None

    def _credentials(self):
        key, _ = self.referrals._credentials()
        mode = 'live' if key.startswith('rzp_live_') else 'test' if key.startswith('rzp_test_') else None
        if not mode:
            raise HTTPException(503, 'Payout setup requires Razorpay live or test credentials.')
        return mode, hashlib.sha256(key.encode()).hexdigest()

    def _eligible(self, db, user_id):
        self.referrals._require_active_account(db, user_id)
        profile = self.referrals._profile(db, user_id)
        if not profile or profile['status'] == 'rejected' or profile['employee_status'] == 'not_submitted' or profile['role'] not in {'employee', 'both'}:
            raise HTTPException(403, 'Submit your employment details under Verification before setting up payouts.')
        return profile

    @staticmethod
    def _audit(db, user_id, action):
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='user_activity'").fetchone():
            AuthService._record_activity(db, user_id, action, 'POST', '/referrals/payout-account')

    @staticmethod
    def public(row):
        if row is None:
            return None
        fields = ('provider_account_id', 'holder_name', 'bank_last4', 'ifsc', 'provider_mode',
                  'provider_status', 'activation_status', 'bank_verification', 'review_status',
                  'review_note', 'reviewed_at', 'note', 'created_at', 'updated_at')
        result = {key: row[key] for key in fields}
        result['status'] = ('approved' if row['review_status'] == 'approved' and row['provider_status'] == 'verified'
                            else 'rejected' if row['review_status'] == 'rejected'
                            else 'awaiting_admin' if row['provider_status'] == 'verified'
                            else row['provider_status'])
        result['can_retry'] = bool(row['encrypted_payload'] or (row['provider_account_id'] and row['product_id']))
        result['can_resubmit'] = row['provider_status'] == 'failed' and not row['provider_account_id']
        if result['can_resubmit'] and (row['note'].startswith('Razorpay did not accept payout setup.') or
                                      row['note'].startswith('Razorpay rejected the payout details. Check the account holder name, PAN, bank account number and IFSC.')):
            result['note'] = ('The previous setup was rejected and its saved bank/PAN details were removed. '
                              'The specific reason was not retained; this does not establish that the bank details were invalid. '
                              'An admin must confirm linked-account API access and onboarding requirements with Razorpay. '
                              'Then the employee must open Referrals > Wallet > Correct bank details and submit again.')
        return result

    def summary(self, user_id):
        with self.referrals._connect() as db:
            return self.public(db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user_id,)).fetchone())

    def submit(self, user, payload, *, process=True):
        mode, credential_fingerprint = self._credentials()
        cipher = self._cipher()
        now, request_key = datetime.now(UTC).isoformat(), str(uuid4())
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            profile = self._eligible(db, user.id)
            if profile['linked_account_id'] and profile['linked_account_id'] != SAMPLE_LINKED_ACCOUNT_ID:
                raise HTTPException(409, 'Your payout account is already linked. Contact an admin to change the payout destination.')
            body = {
                'type': 'route', 'tnc_accepted': True, 'reference_id': f'careerhub_{user.id}_{request_key}',
                'business_type': 'individual', 'legal_business_name': payload.account_holder_name,
                'email': profile['contact_email'], 'phone': payload.phone,
                'legal_info': {'pan': payload.pan.get_secret_value()},
                'settlement_accounts': [{'method': 'bank_account', 'bank_account': {
                    'account_number': payload.account_number.get_secret_value(),
                    'beneficiary_name': payload.account_holder_name, 'code_type': 'ifsc',
                    'code': payload.ifsc, 'currency': 'INR', 'is_default': True}}],
            }
            # Exclude the random reference from comparison, preserving exact original retries.
            comparable = {key: value for key, value in body.items() if key != 'reference_id'}
            key = getattr(self.referrals.settings, 'payout_data_encryption_key').encode()
            digest = hmac.new(key, json.dumps(comparable, sort_keys=True).encode(), hashlib.sha256).hexdigest()
            existing = db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user.id,)).fetchone()
            if existing and (existing['provider_account_id'] or existing['provider_status'] != 'failed'):
                if existing['provider_mode'] != mode:
                    raise HTTPException(409, 'An administrator must review your existing payout setup before changing payment mode.')
                if not hmac.compare_digest(existing['payload_digest'], digest):
                    raise HTTPException(409, 'Payout setup is already in progress. Retry the saved setup or contact an admin to change details.')
                return {'message': 'Payout details already submitted. Check setup status.', 'payout_account': self.public(existing)}
            encrypted = cipher.encrypt(json.dumps(body).encode()).decode()
            db.execute('''INSERT INTO referral_payout_accounts
                (user_id,provider_mode,credential_fingerprint,holder_name,bank_last4,ifsc,provider_status,
                 request_key,payload_digest,encrypted_payload,consent_at,created_at,updated_at)
                VALUES (?,?,?,?,?,?,'queued',?,?,?,?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET provider_account_id=NULL,product_id=NULL,settlement_id=NULL,
                    provider_mode=excluded.provider_mode,credential_fingerprint=excluded.credential_fingerprint,
                    holder_name=excluded.holder_name,bank_last4=excluded.bank_last4,ifsc=excluded.ifsc,
                    provider_status='queued',activation_status='',bank_verification='',review_status='pending',
                    review_note='',reviewed_by=NULL,reviewed_at=NULL,note='',request_key=excluded.request_key,
                    payload_digest=excluded.payload_digest,encrypted_payload=excluded.encrypted_payload,
                    processing_token=NULL,processing_until=NULL,consent_at=excluded.consent_at,updated_at=excluded.updated_at''',
                (user.id, mode, credential_fingerprint, payload.account_holder_name,
                 payload.account_number.get_secret_value()[-4:], payload.ifsc, request_key, digest, encrypted, now, now, now))
            self._audit(db, user.id, 'payout_setup_submitted')
        if process:
            self.process(user)
        return {'message': 'Payout details submitted. Bank verification and admin approval are required.',
                'payout_account': self.summary(user.id)}

    def process(self, user):
        mode, fingerprint = self._credentials()
        token = uuid4().hex
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._eligible(db, user.id)
            row = db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user.id,)).fetchone()
            if not row:
                raise HTTPException(404, 'Submit payout details first.')
            if row['provider_mode'] != mode:
                raise HTTPException(409, 'Payout account payment mode does not match the current merchant configuration.')
            if row['processing_until'] and row['processing_until'] > time.time():
                return {'message': 'Payout setup is already processing.', 'payout_account': self.public(row)}
            if row['provider_account_id'] and row['product_id']:
                sync = True
            elif not row['encrypted_payload']:
                raise HTTPException(409, 'Re-enter corrected payout details to start a new setup.')
            elif row['credential_fingerprint'] != fingerprint and row['provider_status'] != 'setup_blocked':
                raise HTTPException(409, 'Merchant credentials changed during setup. An administrator must review the saved attempt.')
            else:
                sync = False
            # Rebind credentials only after a confirmed configuration rejection;
            # an unresolved timeout must stay attached to its original merchant.
            db.execute('UPDATE referral_payout_accounts SET processing_token=?,processing_until=?,credential_fingerprint=? WHERE user_id=?',
                       (token, time.time() + 120, fingerprint, user.id))
        try:
            if sync:
                account = self.referrals._gateway('GET', f"/accounts/{row['provider_account_id']}")
                if account.get('id') != row['provider_account_id']:
                    raise HTTPException(502, 'Payout account ownership could not be verified.')
                if account.get('type', 'route') != 'route' or account.get('status') in {'suspended', 'rejected', 'closed', 'blocked'}:
                    raise HTTPException(502, 'Payout account access needs provider review.')
                product = self.referrals._gateway('GET', f"/accounts/{row['provider_account_id']}/products/{row['product_id']}")
                if product.get('id') != row['product_id'] or product.get('account_id', row['provider_account_id']) != row['provider_account_id']:
                    raise HTTPException(502, 'Payout product ownership could not be verified.')
                if product.get('product_name', 'route') != 'route':
                    raise HTTPException(502, 'The linked account has no valid Route payout configuration.')
            else:
                try:
                    body = json.loads(self._cipher().decrypt(row['encrypted_payload'].encode()))
                except (InvalidToken, ValueError):
                    raise HTTPException(503, 'Saved payout details could not be decrypted. Contact the administrator.') from None
                account = self.referrals._gateway('POST', '/accounts', body, headers={'Idempotency-Key': row['request_key']})
                product = account.get('product_config') or {}
                if account.get('reference_id') != body['reference_id']:
                    raise HTTPException(502, 'Payout setup ownership could not be verified. Retry the saved attempt.')
                if not re.fullmatch(r'acc_[A-Za-z0-9]+', account.get('id', '')) or account['id'] == SAMPLE_LINKED_ACCOUNT_ID:
                    raise HTTPException(502, 'The provider did not return a valid payout account.')
                if not re.fullmatch(r'acc_prd_[A-Za-z0-9]+', product.get('id', '')):
                    raise HTTPException(502, 'The provider did not return a complete payout setup. Retry the saved attempt.')
            self._store_result(user.id, row, account['id'], product, token)
        except HTTPException as exc:
            state, note = self._failure(exc, sync=sync)
            definitive = state == 'failed'
            with self.referrals._connect() as db:
                db.execute('''UPDATE referral_payout_accounts SET provider_status=?,note=?,
                    encrypted_payload=CASE WHEN ? THEN '' ELSE encrypted_payload END,updated_at=?
                    WHERE user_id=? AND processing_token=?''',
                    (state, note, definitive, datetime.now(UTC).isoformat(), user.id, token))
        finally:
            with self.referrals._connect() as db:
                db.execute('UPDATE referral_payout_accounts SET processing_token=NULL,processing_until=NULL WHERE user_id=? AND processing_token=?', (user.id, token))
        return {'message': 'Payout setup status refreshed.', 'payout_account': self.summary(user.id)}

    @staticmethod
    def _failure(exc, *, sync):
        code = getattr(exc, 'provider_status', None)
        field = getattr(exc, 'provider_field', '')
        kind = getattr(exc, 'provider_error_kind', 'unknown')
        state = 'needs_attention' if sync else 'setup_blocked'
        retry = 'Check bank status again after this is resolved.' if sync else 'Then select Retry saved setup; bank details do not need to be entered again.'
        if code == 401:
            return state, ('Razorpay rejected the merchant credentials (401). An admin must check the backend '
                           'RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET for the parent merchant and current payment mode. ' + retry)
        if code == 403 or kind == 'route_access':
            return state, ('Razorpay denied linked-account API access for this merchant. This access error does not identify '
                           'a problem with the bank details. The platform owner must ask Razorpay to enable Route linked-account '
                           'creation for the parent merchant and current payment mode through the Razorpay Integration Manager or Support. '
                           'Working Checkout keys do not confirm this access. ' + retry)
        if code == 404 or kind == 'endpoint_unavailable':
            return state, ('Razorpay could not find the payout API or account. An admin must confirm composite linked-account '
                           'onboarding access and the merchant configuration with Razorpay. ' + retry)
        if kind == 'integration' or getattr(exc, 'provider_feature_disabled', False) or (code in {400, 422} and field in {'profile', 'contact_name', 'business_type'}):
            return state, ('Razorpay requires a different linked-account onboarding configuration. An admin must confirm '
                           'the missing requirements and composite onboarding support for individual accounts with the Razorpay Integration Manager. ' + retry)
        if code == 409 or kind == 'conflict':
            return 'needs_attention', ('Razorpay requires review of the original linked-account setup. '
                                       'An admin must reconcile any existing account, verification failure or conflicting request with Razorpay before retrying. '
                                       'The saved request is retained to prevent duplicate accounts.')
        labels = {
            'legal_business_name': 'account holder name', 'phone': 'mobile number', 'email': 'contact email',
            'legal_info.pan': 'individual PAN',
            'settlement_accounts[0].bank_account.account_number': 'bank account number',
            'settlement_accounts[0].bank_account.beneficiary_name': 'account holder name',
            'settlement_accounts[0].bank_account.code': 'IFSC code',
        }
        if not sync and code in {400, 422} and (kind == 'validation' or field in labels):
            detail = f" Check the {labels[field]}." if field in labels else ' Check the account holder name, PAN, bank account number and IFSC.'
            return 'failed', ('Razorpay rejected the payout details.' + detail +
                              ' The employee must open Referrals > Wallet > Correct bank details and submit again. '
                              'If the details are correct, an admin must review the onboarding requirements with Razorpay.')
        if code in {400, 422}:
            return 'needs_attention', (f'Razorpay rejected the request without identifying a specific bank field (HTTP {code}). '
                                       'An admin must review linked-account API access and onboarding requirements with Razorpay. '
                                       + ('Check bank status after the issue is resolved.' if sync else
                                          'The encrypted setup is retained. Retry saved setup after the issue is resolved; do not submit replacement bank details.'))
        return 'needs_attention', ('Payout status could not be confirmed. Check bank status again.' if sync else
                                   'Payout status could not be confirmed. Retry the saved setup; the original request will be reused.')

    def _store_result(self, user_id, previous, account_id, product, token):
        destinations = (product.get('active_configuration') or {}).get('settlement_accounts') or []
        destination = next((item for item in destinations if item.get('method') == 'bank_account'
                            and (item.get('bank_account') or {}).get('is_default') is True), None)
        activation = product.get('activation_status', '')
        verification = destination.get('verification_status', '') if destination else ''
        bank = destination.get('bank_account') or {} if destination else {}
        suffix = re.search(r'([0-9]+)$', str(bank.get('account_number', '')))
        name_matches = ' '.join(str(bank.get('beneficiary_name', '')).casefold().split()) == ' '.join(previous['holder_name'].casefold().split())
        matches = bool(destination and destination.get('id') and destination.get('active') is True
                       and bank.get('currency') == 'INR' and str(bank.get('code', '')).upper() == previous['ifsc']
                       and name_matches and suffix and len(suffix.group(1)) >= 2
                       and suffix.group(1)[-2:] == previous['bank_last4'][-2:]
                       and (not previous['settlement_id'] or destination['id'] == previous['settlement_id']))
        verified = matches and activation == 'activated' and verification == 'verified' and not product.get('requirements')
        state = ('verified' if verified else 'verification_pending' if matches and verification in {'pending', 'in_progress'}
                 and activation not in {'rejected', 'needs_clarification'} else 'needs_attention')
        note = ('Bank verified. Awaiting administrator review.' if verified else
                'Bank verification is pending with Razorpay. Check status again later.' if state == 'verification_pending' else
                'Payout verification needs attention. Contact the administrator to review the linked account in Razorpay.')
        if verified and previous['review_status'] == 'approved':
            note = 'Bank verified. Payout account approved.'
        elif verified and previous['review_status'] == 'rejected':
            note = 'Bank verified. Review the administrator’s note before requesting another review.'
        with self.referrals._connect() as db:
            db.execute('''UPDATE referral_payout_accounts SET provider_account_id=?,product_id=?,settlement_id=?,
                activation_status=?,bank_verification=?,provider_status=?,note=?,encrypted_payload='',updated_at=?
                WHERE user_id=? AND processing_token=?''',
                (account_id, product['id'], previous['settlement_id'] or (destination.get('id') if destination else None),
                 activation, verification, state, note, datetime.now(UTC).isoformat(), user_id, token))
            self._audit(db, user_id, 'payout_bank_verified' if verified else 'payout_verification_pending')

    def require_ready(self, db, user_id):
        row = db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user_id,)).fetchone()
        profile = self.referrals._profile(db, user_id)
        if not profile or not profile['linked_account_id']:
            raise HTTPException(409, 'Add bank details in Wallet and complete bank approval before accepting payments or withdrawing.')
        if row and (row['provider_mode'] != self._credentials()[0] or row['provider_status'] != 'verified'
                    or row['review_status'] != 'approved' or not profile or profile['linked_account_id'] != row['provider_account_id']):
            raise HTTPException(409, 'The payout account needs bank verification and administrator approval before payments or withdrawals.')

    def is_ready(self, db, user_id):
        profile = self.referrals._profile(db, user_id)
        if not profile or profile['status'] != 'approved' or profile['employee_status'] != 'approved' or profile['linked_account_id'] == SAMPLE_LINKED_ACCOUNT_ID:
            return False
        try:
            self.require_ready(db, user_id)
            return True
        except HTTPException:
            return False

    def review(self, admin, user_id, payload):
        self.referrals.require_admin(admin)
        if admin.id == user_id:
            raise HTTPException(403, 'An administrator cannot approve their own payout account.')
        if payload.status == 'approved':
            self.review_sync(admin, user_id)
        now = datetime.now(UTC).isoformat()
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            profile = self._eligible(db, user_id)
            row = db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user_id,)).fetchone()
            if not row:
                raise HTTPException(404, 'The employee must add bank details in Wallet first.')
            if payload.status == 'approved' and (profile['status'] != 'approved' or profile['employee_status'] != 'approved'):
                raise HTTPException(409, 'Approve employment before approving the bank account.')
            account, last4 = self.prepare_review(db, user_id, payload)
            db.execute('UPDATE referral_payout_accounts SET reviewed_by=?,reviewed_at=? WHERE user_id=?',
                       (admin.id, now, user_id))
            if payload.status == 'approved':
                db.execute('UPDATE referral_profiles SET linked_account_id=?,payout_last4=? WHERE user_id=?',
                           (account, last4, user_id))
            elif profile['linked_account_id'] == account:
                db.execute("UPDATE referral_profiles SET linked_account_id='',payout_last4='' WHERE user_id=?", (user_id,))
            AuthService._record_activity(db, admin.id, f'payout_account_{payload.status}', 'PATCH',
                                         f'/admin/profiles/{user_id}/payout', note=payload.note)
        return {'message': 'Bank account approved. Payments and withdrawals are enabled.' if payload.status == 'approved'
                else 'Bank approval declined. The employee can see your review note.',
                'payout_account': self.summary(user_id)}

    def prepare_review(self, db, user_id, payload):
        row = db.execute('SELECT * FROM referral_payout_accounts WHERE user_id=?', (user_id,)).fetchone()
        if not row:
            return payload.linked_account_id, payload.payout_last4
        if payload.status == 'approved':
            if row['provider_mode'] != self._credentials()[0] or row['provider_status'] != 'verified':
                raise HTTPException(409, 'Bank verification is still pending with Razorpay. Employment approval can proceed separately.')
            if payload.linked_account_id and payload.linked_account_id != row['provider_account_id']:
                raise HTTPException(400, 'Use the payout account submitted by this employee.')
        provider_note = ('Bank verified. Payout account approved.' if payload.status == 'approved' else
                         'An administrator requested changes. Review their note below.' if row['provider_status'] == 'verified'
                         else row['note'])
        db.execute('''UPDATE referral_payout_accounts SET review_status=?,review_note=?,note=?,updated_at=? WHERE user_id=?''',
                   (payload.status, payload.note, provider_note, datetime.now(UTC).isoformat(), user_id))
        return row['provider_account_id'] or '', row['bank_last4']

    def review_sync(self, admin, user_id):
        self.referrals.require_admin(admin)
        with self.referrals._connect() as db:
            profile = self._profile_for_sync(db, user_id)
        from backend.app.services.auth_service import AuthenticatedUser
        return self.process(AuthenticatedUser(user_id, profile['name'], profile['account_email']))

    def _profile_for_sync(self, db, user_id):
        profile = self._eligible(db, user_id)
        if not db.execute('SELECT 1 FROM referral_payout_accounts WHERE user_id=?', (user_id,)).fetchone():
            raise HTTPException(404, 'This employee has not submitted payout details yet.')
        return profile
