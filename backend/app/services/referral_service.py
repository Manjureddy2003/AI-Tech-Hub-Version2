from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import Depends, HTTPException

from backend.app.core.config import Settings, get_settings
from backend.app.models.referrals import ReferralListingInput, ReferralProfileInput, ReferralReviewInput
from backend.app.services.auth_service import AuthenticatedUser, AuthService
from backend.app.services.payment_service import RAZORPAY_API_URL, payment_signature
from backend.app.services.referral_wallet_service import ReferralWalletService
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID
from backend.app.services.referral_completion_service import ReferralCompletionService
from backend.app.services.referral_payout_service import ReferralPayoutService
from backend.app.services.referral_gateway_errors import payout_error_details

logger = logging.getLogger(__name__)
PRICES = {"fresher": 2500, "experienced": 5000}
PAID_STATES = {"paid", "contacted", "referred"}


class ReferralService:
    """An isolated referral marketplace; existing product purchases are unaffected."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.db_path = Path(settings.auth_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self.wallet = ReferralWalletService(self)
        self.completion = ReferralCompletionService(self)
        self.payout = ReferralPayoutService(self)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=20)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_db(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS referral_profiles (
                    user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, account_email TEXT NOT NULL,
                    role TEXT NOT NULL, experience TEXT NOT NULL, contact_email TEXT NOT NULL,
                    profile_url TEXT NOT NULL, company TEXT NOT NULL, company_email TEXT NOT NULL,
                    evidence_url TEXT NOT NULL, verification_note TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', review_note TEXT NOT NULL DEFAULT '',
                    linked_account_id TEXT NOT NULL DEFAULT '', reviewed_by INTEGER, reviewed_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS referral_listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL,
                    title TEXT NOT NULL, company TEXT NOT NULL, location TEXT NOT NULL,
                    eligibility TEXT NOT NULL, job_url TEXT NOT NULL, description TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS referral_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER NOT NULL,
                    applicant_id INTEGER NOT NULL, employee_id INTEGER NOT NULL,
                    amount INTEGER NOT NULL, linked_account_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'awaiting_payment',
                    order_id TEXT UNIQUE, payment_id TEXT UNIQUE, payment_status TEXT,
                    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, paid_at TEXT,
                    UNIQUE(listing_id, applicant_id)
                );
                CREATE INDEX IF NOT EXISTS referral_request_participants
                    ON referral_requests(applicant_id, employee_id);
            """)
            self._add_column(db, "referral_profiles", "contact_phone", "TEXT NOT NULL DEFAULT ''")
            fresh_employee_status = self._add_column(db, "referral_profiles", "employee_status", "TEXT NOT NULL DEFAULT 'not_submitted'")
            self._add_column(db, "referral_profiles", "employee_evidence_url", "TEXT NOT NULL DEFAULT ''")
            self._add_column(db, "referral_profiles", "employee_verification_note", "TEXT NOT NULL DEFAULT ''")
            self._add_column(db, "referral_profiles", "employee_review_note", "TEXT NOT NULL DEFAULT ''")
            self._add_column(db, "referral_profiles", "payout_last4", "TEXT NOT NULL DEFAULT ''")
            self._add_column(db, "referral_listings", "job_id", "TEXT NOT NULL DEFAULT ''")
            self._add_column(db, "referral_requests", "payout_mode", "TEXT NOT NULL DEFAULT 'direct'")
            fresh_completion = self._add_column(db,"referral_requests","completion_status","TEXT NOT NULL DEFAULT 'not_submitted'")
            self._add_column(db,"referral_requests","proof_url","TEXT NOT NULL DEFAULT ''")
            self._add_column(db,"referral_requests","completion_note","TEXT NOT NULL DEFAULT ''")
            self._add_column(db,"referral_requests","completion_by","INTEGER")
            self._add_column(db,"referral_requests","completion_at","TEXT")
            if fresh_completion:
                db.execute("UPDATE referral_requests SET completion_status='confirmed',completion_note='Completed under the previous referral workflow.' WHERE status='referred'")
            if fresh_employee_status:
                db.execute("""UPDATE referral_profiles SET employee_status=status,
                    employee_evidence_url=evidence_url, employee_verification_note=verification_note,
                    role=CASE WHEN status='approved' THEN 'both' ELSE role END
                    WHERE role IN ('employee','both')""")

    @staticmethod
    def _add_column(db, table, name, definition):
        if name not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            return True
        return False

    def is_admin(self, user):
        return getattr(user, "role", "user") == "admin"

    def require_admin(self, user):
        if not self.is_admin(user):
            raise HTTPException(403, "Referral administrator access is required.")

    def _profile(self, db, user_id):
        return db.execute("SELECT * FROM referral_profiles WHERE user_id = ?", (user_id,)).fetchone()

    def _approved(self, db, user_id, role):
        self._require_active_account(db, user_id)
        profile = self._profile(db, user_id)
        if not profile or profile["status"] != "approved" or (role == "employee" and profile["employee_status"] != "approved"):
            raise HTTPException(403, f"An admin-approved {role} profile is required.")
        return profile

    @staticmethod
    def _require_active_account(db, user_id):
        # Standalone referral storage is also used by service-level tests.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            user = db.execute("SELECT blocked_at FROM users WHERE id=?", (user_id,)).fetchone()
            if not user or user["blocked_at"]:
                raise HTTPException(403, "This user account is unavailable or blocked.")

    def save_profile(self, user, payload: ReferralProfileInput):
        data = payload.model_dump(mode="json", exclude={"consent"})
        data["company"] = data["company"].strip()
        with self._connect() as db:
            existing = self._profile(db, user.id)
            if existing and existing["status"] == "approved":
                raise HTTPException(409, "Your profile is already approved. Contact an admin to change verified details.")
            db.execute("""
                INSERT INTO referral_profiles
                    (user_id, name, account_email, role, experience, contact_email, profile_url,
                     company, company_email, evidence_url, verification_note, created_at, contact_phone,
                     employee_status, employee_evidence_url, employee_verification_note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    role=excluded.role, experience=excluded.experience,
                    contact_email=excluded.contact_email, profile_url=excluded.profile_url,
                    company=excluded.company, company_email=excluded.company_email,
                    evidence_url=excluded.evidence_url, verification_note=excluded.verification_note,
                    contact_phone=excluded.contact_phone, employee_status=excluded.employee_status,
                    employee_evidence_url=excluded.employee_evidence_url,
                    employee_verification_note=excluded.employee_verification_note, employee_review_note='',
                    status='pending', review_note='', linked_account_id='', reviewed_by=NULL, reviewed_at=NULL
                """, (user.id, user.name, user.email, data["role"], data["experience"],
                       data["contact_email"], data["profile_url"], data["company"], data["company_email"],
                       data["evidence_url"], data["verification_note"], datetime.now(UTC).isoformat(),
                       data["contact_phone"], "pending" if data["role"] in {"employee", "both"} else "not_submitted",
                       data["evidence_url"] if data["role"] in {"employee", "both"} else "",
                       data["verification_note"] if data["role"] in {"employee", "both"} else ""))
        return self.dashboard(user)

    def submit_employee(self, user, payload):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            profile = self._approved(db, user.id, "applicant")
            if profile["employee_status"] == "approved":
                raise HTTPException(409, "Your employee access is already approved.")
            db.execute("""UPDATE referral_profiles SET role='both', company=?, company_email=?,
                employee_evidence_url=?, employee_verification_note=?, employee_status='pending',
                employee_review_note='' WHERE user_id=?""", (payload.company, payload.company_email,
                    str(payload.evidence_url), payload.verification_note, user.id))
        return {"message": "Employee verification submitted. Your applicant access remains available."}

    @property
    def sample_account_enabled(self):
        return bool(getattr(self.settings, "referral_sample_account_enabled", False)
                    and (self.settings.razorpay_key_id or "").startswith("rzp_test_"))

    @property
    def sample_payments_enabled(self):
        return bool(self.sample_account_enabled and getattr(self.settings, "referral_sample_payments_enabled", False))

    def _require_sample_payment_access(self, local_request):
        if not local_request or not self.sample_payments_enabled:
            raise HTTPException(403, "Sample payments are available only on localhost with sample mode enabled and Razorpay test keys.")

    def review(self, admin, user_id, payload: ReferralReviewInput, *, local_request=False):
        self.require_admin(admin)
        if admin.id == user_id:
            raise HTTPException(403, "An administrator cannot approve their own referral profile.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            profile = self._profile(db, user_id)
            if not profile:
                raise HTTPException(404, "Profile was not found.")
            self._require_active_account(db, user_id)
            employee_review = profile["role"] in {"employee", "both"} and (
                profile["employee_status"] in {"pending", "rejected"}
                or profile["linked_account_id"] == SAMPLE_LINKED_ACCOUNT_ID)
            if profile["status"] == "approved" and not employee_review:
                raise HTTPException(409, "This profile has already been approved.")
            account = profile["linked_account_id"]
            last4 = payload.payout_last4
            managed = self.payout.summary(user_id) if employee_review else None
            # Employment review is independent of bank verification. Preserve legacy
            # links, but never substitute an employee-submitted bank destination here.
            if payload.status == "approved" and employee_review and payload.linked_account_id:
                account = payload.linked_account_id
                if managed:
                    raise HTTPException(400, "Review the submitted bank account using bank approval.")
                if account == SAMPLE_LINKED_ACCOUNT_ID:
                    if not local_request or not self.sample_account_enabled:
                        raise HTTPException(400, "The sample account requires localhost, Razorpay test keys, and REFERRAL_SAMPLE_ACCOUNT_ENABLED=true.")
                else:
                    # Real accounts must still exist in this merchant's Route account.
                    linked = self._gateway("GET", f"/accounts/{account}")
                    if linked.get("id") != account:
                        raise HTTPException(400, "The Razorpay linked account could not be verified.")
            identity_status = "approved" if profile["status"] == "approved" else payload.status
            db.execute("""UPDATE referral_profiles SET status=?,
                review_note=CASE WHEN status='approved' THEN review_note ELSE ? END,
                employee_status=CASE WHEN ? THEN ? ELSE employee_status END,
                employee_review_note=CASE WHEN ? THEN ? ELSE employee_review_note END,
                linked_account_id=CASE WHEN ? THEN ? ELSE linked_account_id END,
                role=CASE WHEN ? AND ?='approved' THEN 'both' ELSE role END,
                reviewed_by=?, reviewed_at=? WHERE user_id=?""", (identity_status, payload.note,
                    employee_review, payload.status, employee_review, payload.note, employee_review,
                    account, employee_review, payload.status,
                    admin.id, datetime.now(UTC).isoformat(), user_id))
            if employee_review and payload.linked_account_id and payload.status == 'approved':
                db.execute('UPDATE referral_profiles SET payout_last4=? WHERE user_id=?',
                    (last4,user_id))
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_activity'").fetchone():
                action = "profile_sample_approved" if account == SAMPLE_LINKED_ACCOUNT_ID and payload.status == "approved" else f"profile_{payload.status}"
                AuthService._record_activity(db, admin.id, action, "PATCH", f"/admin/profiles/{user_id}", note=payload.note)
        sample = account == SAMPLE_LINKED_ACCOUNT_ID and payload.status == "approved"
        return {"message": "Profile approved for local testing. Real payments are disabled until a real payout account is verified." if sample else f"Profile {payload.status}.", "sample_account": sample}

    def review_queue(self, user):
        self.require_admin(user)
        with self._connect() as db:
            return [{**dict(row), "review_status": row["employee_status"] if row["employee_status"] in {"pending", "rejected"} else row["status"],
                     "employee_review": row["employee_status"] in {"pending", "rejected"} or row["linked_account_id"] == SAMPLE_LINKED_ACCOUNT_ID,
                     "sample_account": row["linked_account_id"] == SAMPLE_LINKED_ACCOUNT_ID,
                     "payout_account": self.payout.summary(row['user_id'])}
                    for row in db.execute("SELECT * FROM referral_profiles ORDER BY CASE WHEN status='pending' OR employee_status='pending' THEN 0 ELSE 1 END, created_at DESC").fetchall()]

    def listings(self, *, local_request=False):
        with self._connect() as db:
            account_filter = ""
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                account_filter = " AND EXISTS (SELECT 1 FROM users u WHERE u.id=l.employee_id AND u.blocked_at IS NULL)"
            rows = db.execute("""
                SELECT l.*, p.name AS employee_name, p.linked_account_id=? AS sample_account FROM referral_listings l
                JOIN referral_profiles p ON p.user_id=l.employee_id
                WHERE l.active=1 AND p.status='approved' AND p.employee_status='approved'
            """ + account_filter + " ORDER BY l.created_at DESC", (SAMPLE_LINKED_ACCOUNT_ID,)).fetchall()
            return [{**dict(row), "sample_account": bool(row["sample_account"]),
                     "payout_ready": self.payout.is_ready(db, row["employee_id"]),
                     "sample_checkout_available": bool(row["sample_account"] and local_request and self.sample_payments_enabled)} for row in rows]

    def create_listing(self, user, payload: ReferralListingInput):
        with self._connect() as db:
            employee = self._approved(db, user.id, "employee")
            cursor = db.execute("""INSERT INTO referral_listings
                (employee_id,title,company,location,eligibility,job_url,description,created_at,job_id)
                VALUES (?,?,?,?,?,?,?,?,?)""", (user.id, payload.title.strip(), employee["company"],
                    payload.location.strip(), payload.eligibility, str(payload.job_url),
                    payload.description.strip(), datetime.now(UTC).isoformat(), payload.job_id))
            return {"id": cursor.lastrowid, "message": "Referral opportunity published."}

    def set_listing_status(self, user, listing_id, active):
        with self._connect() as db:
            self._approved(db, user.id, "employee")
            result = db.execute("UPDATE referral_listings SET active=? WHERE id=? AND employee_id=?",
                                (int(active), listing_id, user.id))
            if result.rowcount != 1:
                raise HTTPException(404, "Your listing was not found.")
        return {"message": "Listing updated."}

    def dashboard(self, user, *, local_request=False):
        with self._connect() as db:
            profile = self._profile(db, user.id)
            requests = db.execute("""SELECT r.*, l.title, l.company, l.job_id, a.name AS applicant_name,
                        e.name AS employee_name FROM referral_requests r
                        JOIN referral_listings l ON l.id=r.listing_id
                        JOIN referral_profiles a ON a.user_id=r.applicant_id
                        JOIN referral_profiles e ON e.user_id=r.employee_id
                        WHERE r.applicant_id=? OR (r.employee_id=? AND r.status != 'awaiting_payment')
                        ORDER BY r.created_at DESC""", (user.id, user.id)).fetchall()
            own_listings = db.execute("SELECT * FROM referral_listings WHERE employee_id=? ORDER BY id DESC", (user.id,)).fetchall()
            payout_ready = self.payout.is_ready(db, user.id)
        return {"profile": {**dict(profile), "sample_account": profile["linked_account_id"] == SAMPLE_LINKED_ACCOUNT_ID} if profile else None, "is_admin": self.is_admin(user),
                "payout_ready": payout_ready,
                "requests": [{**dict(row), "sample_payment": row["payout_mode"] == "sample"} for row in requests], "my_listings": [dict(row) for row in own_listings],
                "prices": PRICES, "wallet": self.wallet.summary(user.id),
                "payout_account": self.payout.summary(user.id),
                "sample_wallet": self.wallet.sample.summary(user.id) if local_request and self.sample_payments_enabled else None,
                "sample_payments_enabled": bool(local_request and self.sample_payments_enabled)}

    def sample_payment(self, user, payload, *, local_request=False):
        self._require_sample_payment_access(local_request)
        if payload.consent is not True:
            raise HTTPException(400, "Confirm contact sharing before completing a sample payment.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            applicant = self._approved(db, user.id, "applicant")
            listing = db.execute("SELECT * FROM referral_listings WHERE id=? AND active=1", (payload.listing_id,)).fetchone()
            if not listing:
                raise HTTPException(404, "This referral listing is no longer available.")
            if listing["employee_id"] == user.id:
                raise HTTPException(400, "You cannot request your own referral.")
            employee = self._approved(db, listing["employee_id"], "employee")
            if employee["linked_account_id"] != SAMPLE_LINKED_ACCOUNT_ID:
                raise HTTPException(409, "Sample checkout is available only for listings with the local sample payout account.")
            if listing["eligibility"] not in {"both", applicant["experience"]}:
                raise HTTPException(400, "This role does not match your approved experience level.")
            existing = db.execute("SELECT * FROM referral_requests WHERE listing_id=? AND applicant_id=?", (listing["id"], user.id)).fetchone()
            amount = PRICES[applicant["experience"]]
            if existing:
                if existing["payout_mode"] != "sample":
                    raise HTTPException(409, "An existing payment request cannot be replaced by a sample. Use its original checkout.")
                if existing["status"] not in PAID_STATES or existing["payment_status"] != "sample":
                    raise HTTPException(409, "This sample request is no longer available.")
                request_id, amount = existing["id"], existing["amount"]
            else:
                now = datetime.now(UTC).isoformat()
                cursor = db.execute("""INSERT INTO referral_requests
                    (listing_id,applicant_id,employee_id,amount,linked_account_id,status,
                     order_id,payment_id,payment_status,note,created_at,paid_at,payout_mode)
                    VALUES (?,?,?,?,?,'paid',?,?,'sample',?,?,?,'sample')""",
                    (listing["id"], user.id, employee["user_id"], amount, SAMPLE_LINKED_ACCOUNT_ID,
                     f"sample_order_{uuid4().hex}", f"sample_payment_{uuid4().hex}",
                     "Local sample payment. No money was charged.", now, now))
                request_id = cursor.lastrowid
                self.wallet.sample.record(db,request_id,employee['user_id'],amount)
        return {"message": "Sample payment completed. No money was charged. Contact details are unlocked for local testing.",
                "sample_payment": True, "captured": False, "contact_unlocked": True,
                "request_id": request_id, "amount": amount, "currency": "INR"}

    def _credentials(self):
        key_id = (self.settings.razorpay_key_id or "").strip()
        secret = (self.settings.razorpay_key_secret or "").strip()
        if not key_id or not secret:
            raise HTTPException(503, "Razorpay Route payments are not configured yet.")
        return key_id, secret

    def _gateway(self, method, path, payload=None, *, headers=None):
        key_id, secret = self._credentials()
        try:
            base_url = RAZORPAY_API_URL.replace('/v1','/v2') if path == '/accounts' or path.startswith('/accounts/') else RAZORPAY_API_URL
            options = {'headers': headers} if headers else {}
            response = httpx.request(method, f"{base_url}{path}", auth=(key_id, secret),
                                     json=payload, timeout=15.0, **options)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            provider_status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            failure = HTTPException(502, "Razorpay could not confirm this request. Please try again.")
            failure.provider_status = provider_status
            # Provider descriptions and metadata can echo bank/PAN values. Only
            # carry known error identifiers into payout recovery messages.
            failure.provider_field = ''
            failure.provider_error_kind = 'unknown'
            failure.provider_feature_disabled = False
            if isinstance(exc, httpx.HTTPStatusError):
                try:
                    body = exc.response.json()
                except ValueError:
                    body = None
                if path == '/accounts' or path.startswith('/accounts/'):
                    diagnostic = payout_error_details(body)
                    failure.provider_field = diagnostic['field']
                    failure.provider_error_kind = diagnostic['kind']
                    error = body.get('error') if isinstance(body, dict) else None
                    failure.provider_feature_disabled = isinstance(error, dict) and error.get('reason') == 'feature_not_enabled'
            logger.warning("Referral gateway request failed: %s %s (status=%s, kind=%s, field=%s)",
                           method, path, provider_status, failure.provider_error_kind, failure.provider_field or 'unspecified')
            raise failure from exc

    def create_order(self, user, listing_id):
        key_id, _ = self._credentials()
        with self._connect() as db:
            # Serialize order creation so concurrent checkout clicks cannot create duplicate charges.
            db.execute("BEGIN IMMEDIATE")
            applicant = self._approved(db, user.id, "applicant")
            listing = db.execute("SELECT * FROM referral_listings WHERE id=? AND active=1", (listing_id,)).fetchone()
            if not listing:
                raise HTTPException(404, "This referral listing is no longer available.")
            if listing["employee_id"] == user.id:
                raise HTTPException(400, "You cannot request your own referral.")
            employee = self._approved(db, listing["employee_id"], "employee")
            self.payout.require_ready(db, employee['user_id'])
            if listing["eligibility"] not in {"both", applicant["experience"]}:
                raise HTTPException(400, "This role does not match your approved experience level.")
            if not employee["linked_account_id"]:
                raise HTTPException(409, "The employee's payout account is not ready.")
            if employee["linked_account_id"] == SAMPLE_LINKED_ACCOUNT_ID:
                raise HTTPException(409, "This referral uses a local sample payout account. An admin must verify a real Razorpay linked account before taking payments.")
            existing = db.execute("SELECT * FROM referral_requests WHERE listing_id=? AND applicant_id=?",
                                  (listing_id, user.id)).fetchone()
            if existing and existing["status"] in PAID_STATES:
                raise HTTPException(409, "You have already paid for this referral. Open My requests to contact the employee.")
            amount = PRICES[applicant["experience"]]
            if existing and existing["order_id"]:
                return {"order_id": existing["order_id"], "request_id": existing["id"], "key_id": key_id,
                        "amount": existing["amount"], "currency": "INR", "title": listing["title"]}
            order = self._gateway("POST", "/orders", {
                "amount": amount, "currency": "INR", "partial_payment": False,
                "receipt": f"ref-{uuid4().hex[:28]}",
                "notes": {"listing_id": str(listing_id), "applicant_id": str(user.id)},
                "transfers": [{"account": employee["linked_account_id"], "amount": amount,
                               "currency": "INR", "on_hold": True}],
            })
            if not order.get("id") or order.get("amount") != amount or order.get("currency") != "INR":
                raise HTTPException(502, "Razorpay returned an invalid referral order.")
            cursor = db.execute("""INSERT INTO referral_requests
                (listing_id,applicant_id,employee_id,amount,linked_account_id,order_id,created_at,payout_mode)
                VALUES (?,?,?,?,?,?,?,'wallet')""", (listing_id, user.id, employee["user_id"], amount,
                    employee["linked_account_id"], order["id"], datetime.now(UTC).isoformat()))
            return {"order_id": order["id"], "request_id": cursor.lastrowid, "key_id": key_id,
                    "amount": amount, "currency": "INR", "title": listing["title"]}

    def _confirm_payment(self, row, payment):
        if row["payout_mode"] == "sample":
            raise HTTPException(400, "Sample payments cannot be confirmed as real payments.")
        if (payment.get("id") is None or payment.get("order_id") != row["order_id"]
                or payment.get("amount") != row["amount"] or payment.get("currency") != "INR"
                or payment.get("status") not in {"authorized", "captured"}):
            raise HTTPException(400, "Payment details did not match this referral order.")
        if payment.get("amount_refunded", 0):
            raise HTTPException(400, "This referral payment has been refunded.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM referral_requests WHERE id=?", (row["id"],)).fetchone()
            if current["status"] == "refunded":
                raise HTTPException(400, "This referral payment has been refunded.")
            db.execute("""UPDATE referral_requests SET payment_id=?,
                payment_status=CASE WHEN payment_status='captured' THEN payment_status ELSE ? END,
                status=CASE WHEN status='awaiting_payment' AND ?='captured' THEN 'paid' ELSE status END,
                paid_at=CASE WHEN ?='captured' THEN COALESCE(paid_at,?) ELSE paid_at END
                WHERE id=?""", (payment["id"], payment["status"], payment["status"], payment["status"],
                                datetime.now(UTC).isoformat(), row["id"]))
            if payment["status"] == "captured" and row["payout_mode"] == "wallet":
                self.wallet.record_credit(db, current)
        return {"message": "Contact unlocked." if payment["status"] == "captured" else "Payment authorised; waiting for capture.",
                "captured": payment["status"] == "captured", "request_id": row["id"]}

    def verify_payment(self, user, payload):
        _, secret = self._credentials()
        with self._connect() as db:
            row = db.execute("SELECT * FROM referral_requests WHERE order_id=? AND applicant_id=?",
                             (payload.razorpay_order_id, user.id)).fetchone()
        if not row:
            raise HTTPException(404, "Your referral order was not found.")
        if row["payout_mode"] == "sample":
            raise HTTPException(400, "Sample payments do not use Razorpay verification.")
        expected = payment_signature(row["order_id"], payload.razorpay_payment_id, secret)
        if not hmac.compare_digest(expected, payload.razorpay_signature):
            raise HTTPException(400, "Payment signature verification failed.")
        payment = self._gateway("GET", f"/payments/{payload.razorpay_payment_id}")
        if payment.get("id") != payload.razorpay_payment_id:
            raise HTTPException(400, "Payment identity did not match.")
        return self._confirm_payment(row, payment)

    def sync_payment(self, user, request_id, *, local_request=False):
        with self._connect() as db:
            row = db.execute("SELECT * FROM referral_requests WHERE id=? AND applicant_id=?", (request_id, user.id)).fetchone()
        if not row or not row["order_id"]:
            raise HTTPException(404, "Your referral order was not found.")
        if row["payout_mode"] == "sample":
            self._require_connection_payment(row, local_request)
            return {"message": "Sample payment completed. No money was charged.", "captured": False,
                    "sample_payment": True, "contact_unlocked": True, "request_id": row["id"]}
        # Also recovers a captured payment when the browser closed before the success callback.
        result = self._gateway("GET", f"/orders/{row['order_id']}/payments")
        for payment in result.get("items", []):
            if payment.get("status") == "captured":
                return self._confirm_payment(row, payment)
        return {"message": "No captured payment yet. You can retry checkout with the same order.", "captured": False}

    def _require_connection_payment(self, row, local_request=False):
        if row["payout_mode"] == "sample":
            self._require_sample_payment_access(local_request)
            expected_status = "sample"
        else:
            expected_status = "captured"
        if row["status"] not in PAID_STATES or row["payment_status"] != expected_status:
            raise HTTPException(402, "Contact details unlock after a confirmed payment.")

    def contact(self, user, request_id, *, local_request=False):
        with self._connect() as db:
            row = db.execute("SELECT * FROM referral_requests WHERE id=? AND (applicant_id=? OR employee_id=?)",
                             (request_id, user.id, user.id)).fetchone()
            if not row:
                raise HTTPException(404, "Referral request was not found.")
            self._require_connection_payment(row, local_request)
            applicant = self._approved(db, row["applicant_id"], "applicant")
            employee = self._approved(db, row["employee_id"], "employee")
            counterpart = employee if user.id == row["applicant_id"] else applicant
            return {"name": counterpart["name"], "email": counterpart["contact_email"],
                    "phone": counterpart["contact_phone"], "profile_url": counterpart["profile_url"], "company": counterpart["company"],
                    "sample_payment": row["payout_mode"] == "sample"}

    def update_request(self, user, request_id, status, note, *, local_request=False, proof_url=''):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._approved(db, user.id, "employee")
            row = db.execute("SELECT * FROM referral_requests WHERE id=? AND employee_id=?", (request_id, user.id)).fetchone()
            if not row:
                raise HTTPException(404, "Your referral request was not found.")
            self._require_connection_payment(row, local_request)
            if row["status"] == "referred" and status != "referred":
                raise HTTPException(409, "A submitted referral cannot be moved backwards.")
            if status == "referred" and len(note.strip()) < 5:
                raise HTTPException(400, "Add a confirmation note when marking a referral submitted.")
            if status=='referred':
                if row['completion_status']=='disputed':
                    raise HTTPException(409,'An administrator must resolve this dispute before new proof is submitted.')
                from urllib.parse import urlsplit
                url=urlsplit(proof_url)
                if url.scheme not in {'http','https'} or not url.netloc:
                    raise HTTPException(400,'Provide a referral confirmation URL or screenshot link.')
                if row['completion_status']=='confirmed':
                    if row['proof_url']==proof_url: return {'message':'This referral is already confirmed.'}
                    raise HTTPException(409,'Confirmed referral evidence cannot be changed.')
                db.execute("UPDATE referral_requests SET proof_url=?,completion_status='submitted',completion_note='',completion_by=NULL,completion_at=NULL WHERE id=?",(proof_url,request_id))
            db.execute("UPDATE referral_requests SET status=?, note=? WHERE id=?", (status, note.strip(), request_id))
            if status == "referred" and row["payout_mode"] != "sample":
                db.execute("UPDATE referral_wallet_credits SET submitted=0,state='pending',updated_at=? WHERE request_id=? AND withdrawal_id IS NULL",(datetime.now(UTC).isoformat(),request_id))
        if status == "referred" and row["payout_mode"] != "sample":
            try:
                self.wallet.sync_credit(request_id)
            except HTTPException:
                # A slow Route transfer must not undo the submitted referral.
                pass
        return {"message": "Referral evidence submitted. Awaiting applicant confirmation." if status=='referred' else "Referral status updated."}

    def webhook(self, raw_body, signature):
        secret = (self.settings.razorpay_webhook_secret or "").strip()
        if not secret:
            raise HTTPException(503, "Referral payment webhook is not configured.")
        expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            raise HTTPException(400, "Invalid webhook signature.")
        try:
            event = json.loads(raw_body)
            if not isinstance(event, dict):
                raise ValueError()
            if event.get('event') in {'transfer.processed','transfer.failed','settlement.processed'}:
                self.wallet.reconcile_event(event)
                return
            if event.get("event") not in {"payment.captured", "order.paid", "payment.refunded"}:
                return
            entity = event["payload"]["payment"]["entity"]
            with self._connect() as db:
                row = db.execute("SELECT * FROM referral_requests WHERE order_id=?", (entity.get("order_id"),)).fetchone()
            if row:
                if row["payout_mode"] == "sample":
                    return
                payment = self._gateway("GET", f"/payments/{entity['id']}")
                if event["event"] == "payment.refunded":
                    if (payment.get("order_id") != row["order_id"] or payment.get("id") != entity["id"]
                            or not payment.get("amount_refunded")):
                        raise HTTPException(400, "Refund details did not match this referral order.")
                    with self._connect() as db:
                        db.execute("UPDATE referral_requests SET status='refunded', payment_status='refunded' WHERE id=?", (row["id"],))
                        db.execute("UPDATE referral_wallet_credits SET state='refunded' WHERE request_id=?", (row["id"],))
                    return
                self._confirm_payment(row, payment)
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(400, "Invalid referral webhook payload.") from exc


_service: ReferralService | None = None


def get_referral_service(settings: Settings = Depends(get_settings)) -> ReferralService:
    global _service
    if _service is None or _service.settings is not settings:
        _service = ReferralService(settings)
    return _service
