from __future__ import annotations

import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.api.routes.referrals import router
from backend.app.models.referrals import ReferralEmployeeInput, ReferralListingInput, ReferralOrderInput, ReferralPaymentInput, ReferralProfileInput, ReferralReviewInput
from backend.app.services.auth_service import AuthenticatedUser, get_auth_service
from backend.app.services.payment_service import payment_signature
from backend.app.services.referral_service import ReferralService, get_referral_service


class ReferralTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings = SimpleNamespace(auth_db_path=Path(self.directory.name) / "auth.db",
            razorpay_key_id="rzp_test_key", razorpay_key_secret="secret",
            razorpay_webhook_secret="webhook-secret", referral_admin_emails=("admin@example.com",))
        self.service = ReferralService(self.settings)
        self.admin = AuthenticatedUser(9, "Admin", "admin@example.com", role="admin")
        self.applicant = AuthenticatedUser(1, "Applicant", "applicant@example.com")
        self.employee = AuthenticatedUser(2, "Employee", "employee@example.com")
        self.stranger = AuthenticatedUser(3, "Stranger", "stranger@example.com")
        self.service._gateway = Mock(side_effect=self.gateway)
        self.order_counter = 0

    def gateway(self, method, path, payload=None):
        if path.startswith("/accounts/"):
            return {"id": path.rsplit("/", 1)[1]}
        if method == "POST" and path == "/orders":
            self.order_counter += 1
            return {"id": f"order_test{self.order_counter}", "amount": payload["amount"], "currency": "INR"}
        raise AssertionError(f"Unexpected gateway call: {method} {path}")

    def submit(self, user, role, experience="fresher"):
        return self.service.save_profile(user, ReferralProfileInput(
            role=role, experience=experience, contact_email=user.email,
            profile_url="https://example.com/profile", company="Capco" if role != "applicant" else "",
            company_email="employee@capco.com" if role != "applicant" else "",
            evidence_url="https://example.com/evidence", verification_note="Identity and experience evidence.", consent=True))

    def approve(self, user, role, experience="fresher"):
        self.submit(user, role, experience)
        self.service.review(self.admin, user.id, ReferralReviewInput(status="approved", note="Identity reviewed.",
            linked_account_id="acc_employee123" if role != "applicant" else ""))

    def setup_listing(self, experience="fresher", eligibility="both"):
        self.approve(self.applicant, "applicant", experience)
        self.approve(self.employee, "employee", "experienced")
        return self.service.create_listing(self.employee, ReferralListingInput(job_id="JOB-123", title="Software Engineer",
            location="Bengaluru", eligibility=eligibility, job_url="https://capco.com/jobs/123",
            description="Python engineer role with API and SQL experience."))["id"]

    def payment(self, order, status="captured", **overrides):
        return {"id": "pay_verified", "order_id": order["order_id"], "amount": order["amount"],
                "currency": "INR", "status": status, **overrides}

    def verify(self, order, status="captured", **overrides):
        self.service._gateway = Mock(return_value=self.payment(order, status, **overrides))
        return self.service.verify_payment(self.applicant, ReferralPaymentInput(
            razorpay_order_id=order["order_id"], razorpay_payment_id="pay_verified",
            razorpay_signature=payment_signature(order["order_id"], "pay_verified", "secret")))

    def assert_http(self, code, function, *args):
        with self.assertRaises(HTTPException) as caught:
            function(*args)
        self.assertEqual(caught.exception.status_code, code)

    def test_both_parties_require_approval(self):
        self.submit(self.applicant, "applicant")
        self.submit(self.employee, "employee")
        payload = ReferralListingInput(job_id="JOB-123", title="Engineer", location="Remote", eligibility="both",
            job_url="https://example.com/job", description="Open engineering role for qualified applicants.")
        self.assert_http(403, self.service.create_listing, self.employee, payload)
        self.service.review(self.admin, self.employee.id, ReferralReviewInput(status="approved",
            note="Employment verified.", linked_account_id="acc_employee123"))
        listing = self.service.create_listing(self.employee, payload)
        self.assert_http(403, self.service.create_order, self.applicant, listing["id"])

    def test_admin_and_self_approval_controls(self):
        self.submit(self.applicant, "applicant")
        review = ReferralReviewInput(status="approved", note="Looks valid.")
        self.assert_http(403, self.service.review, self.stranger, self.applicant.id, review)
        self.submit(self.admin, "applicant")
        self.assert_http(403, self.service.review, self.admin, self.admin.id, review)
        self.assert_http(403, self.service.review_queue, self.stranger)

    def test_explicit_legacy_account_link_must_belong_to_merchant(self):
        self.submit(self.employee, "employee")
        self.service._gateway = Mock(return_value={"id": "acc_other"})
        self.assert_http(400, self.service.review, self.admin, self.employee.id,
                         ReferralReviewInput(status="approved", note="Reviewed employment.", linked_account_id="acc_employee123"))
        self.assertEqual(self.service.dashboard(self.employee)["profile"]["status"], "pending")

    def test_fresher_price_holds_full_fee_for_wallet(self):
        listing = self.setup_listing()
        order = self.service.create_order(self.applicant, listing)
        self.assertEqual(order["amount"], 2500)
        payload = self.service._gateway.call_args.args[2]
        self.assertEqual(payload["transfers"], [{"account": "acc_employee123", "amount": 2500,
            "currency": "INR", "on_hold": True}])
        self.assertFalse(payload["partial_payment"])

    def test_experienced_price_is_fifty_rupees(self):
        listing = self.setup_listing("experienced")
        self.assertEqual(self.service.create_order(self.applicant, listing)["amount"], 5000)

    def test_ineligible_applicant_and_self_referral_blocked(self):
        listing = self.setup_listing(eligibility="experienced")
        self.assert_http(400, self.service.create_order, self.applicant, listing)
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET role='both' WHERE user_id=?", (self.employee.id,))
        self.assert_http(400, self.service.create_order, self.employee, listing)

    def test_unpaid_and_unrelated_users_cannot_read_contact(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.assert_http(402, self.service.contact, self.applicant, order["request_id"])
        self.assert_http(404, self.service.contact, self.stranger, order["request_id"])
        self.assertEqual(self.service.dashboard(self.employee)["requests"], [])
        public_listing = self.service.listings()[0]
        for key in ("contact_email", "company_email", "evidence_url", "linked_account_id"):
            self.assertNotIn(key, public_listing)

    def test_captured_payment_unlocks_both_contacts(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.assertTrue(self.verify(order)["captured"])
        self.assertEqual(self.service.contact(self.applicant, order["request_id"])["email"], self.employee.email)
        self.assertEqual(self.service.contact(self.employee, order["request_id"])["email"], self.applicant.email)
        self.assert_http(404, self.service.contact, self.stranger, order["request_id"])

    def test_authorised_payment_does_not_unlock_contact(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.assertFalse(self.verify(order, "authorized")["captured"])
        self.assert_http(402, self.service.contact, self.applicant, order["request_id"])

    def test_bad_signature_and_order_ownership_rejected(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        payload = ReferralPaymentInput(razorpay_order_id=order["order_id"], razorpay_payment_id="pay_verified", razorpay_signature="0" * 64)
        self.assert_http(400, self.service.verify_payment, self.applicant, payload)
        self.assert_http(404, self.service.verify_payment, self.stranger, payload)

    def test_amount_currency_order_status_and_refund_checks(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        for override in ({"amount": 1}, {"currency": "USD"}, {"order_id": "order_other"},
                         {"id": "pay_other"}, {"amount_refunded": 2500}):
            with self.subTest(override=override):
                with self.assertRaises(HTTPException):
                    self.verify(order, **override)
        with self.assertRaises(HTTPException):
            self.verify(order, "failed")
        self.assert_http(402, self.service.contact, self.applicant, order["request_id"])

    def test_checkout_retry_reuses_order_and_paid_request_cannot_repurchase(self):
        listing = self.setup_listing()
        first = self.service.create_order(self.applicant, listing)
        self.service._gateway.reset_mock()
        second = self.service.create_order(self.applicant, listing)
        self.assertEqual(first["order_id"], second["order_id"])
        self.service._gateway.assert_not_called()
        self.verify(first)
        self.assert_http(409, self.service.create_order, self.applicant, listing)

    def test_verification_is_idempotent_and_does_not_regress_progress(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.verify(order)
        self.complete_referral(order)
        self.verify(order)
        self.verify(order, "authorized")
        request = self.service.dashboard(self.applicant)["requests"][0]
        self.assertEqual(request["status"], "referred")
        self.assertEqual(request["payment_status"], "captured")
        self.service.contact(self.applicant, order["request_id"])

    def test_recovery_when_browser_callback_was_missed(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.service._gateway = Mock(return_value={"items": [self.payment(order)]})
        self.assertTrue(self.service.sync_payment(self.applicant, order["request_id"])["captured"])
        self.service.contact(self.applicant, order["request_id"])
        self.assert_http(404, self.service.sync_payment, self.stranger, order["request_id"])

    def test_employee_progress_ownership_and_confirm_note(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.assert_http(402, self.service.update_request, self.employee, order["request_id"], "contacted", "Hello")
        self.verify(order)
        self.assert_http(403, self.service.update_request, self.applicant, order["request_id"], "referred", "Submitted")
        self.assert_http(400, self.service.update_request, self.employee, order["request_id"], "referred", "")
        self.service.update_request(self.employee, order["request_id"], "contacted", "Requested resume.")
        self.complete_referral(order)
        self.assert_http(409, self.service.update_request, self.employee, order["request_id"], "contacted", "")

    def test_closed_listing_preserves_paid_contact(self):
        listing = self.setup_listing()
        order = self.service.create_order(self.applicant, listing)
        self.verify(order)
        self.service.set_listing_status(self.employee, listing, False)
        self.assertEqual(self.service.listings(), [])
        self.service.contact(self.applicant, order["request_id"])
        self.assert_http(404, self.service.create_order, self.applicant, listing)

    def test_rejection_can_be_resubmitted_but_approved_identity_is_locked(self):
        self.submit(self.applicant, "applicant")
        self.service.review(self.admin, self.applicant.id, ReferralReviewInput(status="rejected", note="Need clearer evidence."))
        self.submit(self.applicant, "applicant")
        self.assertEqual(self.service.dashboard(self.applicant)["profile"]["status"], "pending")
        self.service.review(self.admin, self.applicant.id, ReferralReviewInput(status="approved", note="Evidence verified."))
        self.assert_http(409, self.submit, self.applicant, "applicant", "experienced")

    def test_signed_webhook_recovers_payment_and_refund_closes_access(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        self.service._gateway = Mock(return_value=self.payment(order))
        def webhook(event):
            raw = json.dumps({"event": event, "payload": {"payment": {"entity": self.payment(order)}}}).encode()
            signature = hmac.new(b"webhook-secret", raw, hashlib.sha256).hexdigest()
            self.service.webhook(raw, signature)
        self.assert_http(400, self.service.webhook, b"{}", "invalid")
        webhook("payment.captured")
        webhook("payment.captured")
        self.service.contact(self.applicant, order["request_id"])
        self.service._gateway = Mock(return_value=self.payment(order, "refunded", amount_refunded=2500))
        webhook("payment.refunded")
        self.assert_http(402, self.service.contact, self.applicant, order["request_id"])

    def test_http_auth_and_admin_access_are_enforced(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides[get_referral_service] = lambda: self.service
        auth = Mock()
        auth.get_user_from_token.return_value = self.stranger
        auth.get_admin_from_token.side_effect = HTTPException(403, "Admin session required")
        app.dependency_overrides[get_auth_service] = lambda: auth
        client = TestClient(app)
        self.assertEqual(client.get('/api/v1/referrals/dashboard').status_code, 401)
        headers = {"Authorization": "Bearer session"}
        self.assertEqual(client.get('/api/v1/referrals/admin/profiles', headers=headers).status_code, 403)
        self.assertEqual(client.get('/api/v1/referrals/dashboard', headers=headers).status_code, 200)
        auth.get_admin_from_token.side_effect = None
        auth.get_admin_from_token.return_value = self.admin
        self.assertEqual(client.get('/api/v1/referrals/admin/profiles', headers=headers).status_code, 200)

    def test_model_rejects_missing_consent_and_invalid_company_email(self):
        with self.assertRaises(ValidationError):
            ReferralProfileInput(role="employee", experience="fresher", contact_email="invalid",
                profile_url="https://example.com", evidence_url="https://example.com",
                verification_note="Identity evidence", consent=False)

    def test_model_rejects_client_price_and_whitespace_only_details(self):
        with self.assertRaises(ValidationError):
            ReferralOrderInput(listing_id=1, amount=1)
        with self.assertRaises(ValidationError):
            ReferralListingInput(job_id="JOB-123", title="   ", location="Remote", eligibility="both",
                job_url="https://example.com/job", description="Valid description of an open role.")
        with self.assertRaises(ValidationError):
            ReferralProfileInput(role="applicant", experience="fresher", contact_email="     ",
                profile_url="https://example.com/profile", evidence_url="https://example.com/evidence",
                verification_note="Identity evidence", consent=True)

    def setup_wallet(self):
        listing = self.setup_listing()
        order = self.service.create_order(self.applicant, listing)
        self.verify(order)
        self.transfer = {"id": "trf_wallet123", "source": order["order_id"], "recipient": "acc_employee123",
            "amount": order["amount"], "currency": "INR", "amount_reversed": 0, "status": "processed",
            "on_hold": True, "settlement_status": "on_hold"}
        self.wallet_payment = self.payment(order)
        self.release_count = 0
        self.release_timeout = False

        def gateway(method, path, payload=None):
            if path.startswith('/orders/') and 'expand' in path:
                return {"id": order["order_id"], "transfers": {"items": [dict(self.transfer)]}}
            if method == 'GET' and path.startswith('/payments/'):
                return dict(self.wallet_payment)
            if method == 'GET' and path.startswith('/transfers/'):
                return dict(self.transfer)
            if method == 'PATCH' and path.startswith('/transfers/'):
                self.assertEqual(payload, {"on_hold": False})
                self.release_count += 1
                self.transfer.update(on_hold=False, settlement_status="pending")
                if self.release_timeout:
                    self.release_timeout = False
                    raise HTTPException(502, "Gateway timed out after release.")
                return dict(self.transfer)
            raise AssertionError(f"Unexpected wallet gateway call: {method} {path}")
        self.service._gateway = Mock(side_effect=gateway)
        return order

    def complete_referral(self, order):
        self.service.update_request(self.employee, order["request_id"], "referred", "Submitted referral.", proof_url="https://example.com/referral-proof")
        self.service.completion.decide(self.applicant, order["request_id"], "confirm", "Referral confirmation received.")

    def test_wallet_is_pending_until_referral_submitted(self):
        order = self.setup_wallet()
        self.service.wallet.refresh(self.employee)
        wallet = self.service.wallet.summary(self.employee.id)
        self.assertEqual(wallet["pending"], 2500)
        self.assertEqual(wallet["available"], 0)
        self.assert_http(409, self.service.wallet.withdraw, self.employee)
        self.complete_referral(order)
        self.assertEqual(self.service.wallet.summary(self.employee.id)["available"], 2500)
        self.assertEqual(self.release_count, 0)

    def test_automatic_withdrawal_releases_original_transfer_once(self):
        order = self.setup_wallet()
        self.complete_referral(order)
        result = self.service.wallet.withdraw(self.employee)
        self.assertEqual(self.release_count, 1)
        self.assertEqual(result["wallet"]["available"], 0)
        self.assertEqual(result["wallet"]["withdrawn"], 2500)
        self.assertEqual(result["wallet"]["withdrawals"][0]["status"], "released")
        self.assertFalse(self.transfer["on_hold"])
        self.service.wallet.process_withdrawal(self.employee, result["withdrawal_id"])
        self.assertEqual(self.release_count, 1)
        self.assert_http(409, self.service.wallet.withdraw, self.employee)

    def test_ambiguous_timeout_reserves_balance_and_recovers_without_double_release(self):
        order = self.setup_wallet()
        self.complete_referral(order)
        self.release_timeout = True
        result = self.service.wallet.withdraw(self.employee)
        self.assertEqual(result["wallet"]["processing"], 2500)
        self.assertEqual(result["wallet"]["available"], 0)
        recovered = self.service.wallet.process_withdrawal(self.employee, result["withdrawal_id"])
        self.assertEqual(recovered["wallet"]["processing"], 0)
        self.assertEqual(recovered["wallet"]["withdrawn"], 2500)
        self.assertEqual(self.release_count, 1)

    def test_wallet_cannot_be_read_or_withdrawn_by_another_user(self):
        order = self.setup_wallet()
        self.complete_referral(order)
        self.assertEqual(self.service.wallet.summary(self.stranger.id)["credits"], [])
        result = self.service.wallet.withdraw(self.employee)
        self.assert_http(403, self.service.wallet.process_withdrawal, self.stranger, result["withdrawal_id"])
        wallet_gateway = self.service._gateway
        self.service._gateway = Mock(side_effect=self.gateway)
        self.approve(self.stranger, "employee", "experienced")
        self.service._gateway = wallet_gateway
        self.assert_http(404, self.service.wallet.process_withdrawal, self.stranger, result["withdrawal_id"])

    def test_invalid_transfer_cannot_fund_wallet(self):
        self.setup_wallet()
        self.transfer["recipient"] = "acc_wrong"
        result = self.service.wallet.refresh(self.employee)
        self.assertEqual(result["available"], 0)
        self.assertEqual(self.release_count, 0)
        self.assert_http(409, self.service.wallet.withdraw, self.employee)

    def test_provider_processing_transfer_is_not_withdrawable(self):
        order = self.setup_wallet()
        self.transfer["status"] = "created"
        self.complete_referral(order)
        wallet = self.service.wallet.refresh(self.employee)
        self.assertEqual(wallet["available"], 0)
        self.assertEqual(wallet["pending"], 2500)
        self.assert_http(409, self.service.wallet.withdraw, self.employee)

    def test_duplicate_payment_callbacks_and_submission_do_not_double_credit(self):
        order = self.setup_wallet()
        payload = ReferralPaymentInput(razorpay_order_id=order["order_id"], razorpay_payment_id="pay_verified",
            razorpay_signature=payment_signature(order["order_id"], "pay_verified", "secret"))
        self.service.verify_payment(self.applicant, payload)
        self.service.verify_payment(self.applicant, payload)
        self.complete_referral(order)
        self.complete_referral(order)
        wallet = self.service.wallet.summary(self.employee.id)
        self.assertEqual(wallet["available"], 2500)
        self.assertEqual(len(wallet["credits"]), 1)

    def test_refund_blocks_withdrawal_even_if_webhook_was_missed(self):
        order = self.setup_wallet()
        self.complete_referral(order)
        self.wallet_payment.update(status="refunded", amount_refunded=2500)
        self.assert_http(409,self.service.wallet.withdraw,self.employee)
        self.assertEqual(self.release_count, 0)
        self.assertEqual(self.service.wallet.summary(self.employee.id)["available"], 0)

    def test_external_release_is_not_credited_twice(self):
        order = self.setup_wallet()
        self.transfer.update(on_hold=False, settlement_status="pending")
        self.complete_referral(order)
        wallet = self.service.wallet.summary(self.employee.id)
        self.assertEqual(wallet["available"], 0)
        self.assertEqual(wallet["credits"][0]["state"], "external_release")
        self.assert_http(409, self.service.wallet.withdraw, self.employee)

    def test_bank_settlement_is_only_marked_confirmed_when_provider_confirms(self):
        order = self.setup_wallet()
        self.complete_referral(order)
        result = self.service.wallet.withdraw(self.employee)
        self.assertEqual(result["wallet"]["withdrawals"][0]["status"], "released")
        self.transfer["settlement_status"] = "settled"
        wallet = self.service.wallet.refresh(self.employee)
        self.assertEqual(wallet["withdrawals"][0]["status"], "settled")

    def test_employee_can_request_someone_elses_referral(self):
        listing = self.setup_listing()
        self.approve(self.stranger, "employee", "experienced")
        self.assertEqual(self.service.dashboard(self.stranger)["profile"]["role"], "both")
        order = self.service.create_order(self.stranger, listing)
        self.assertEqual(order["amount"], 5000)

    def test_employee_upgrade_does_not_revoke_applicant_approval(self):
        self.approve(self.applicant, "applicant")
        employee_input = ReferralEmployeeInput(company="Capco", company_email="applicant@capco.com",
            evidence_url="https://example.com/work", verification_note="Employment evidence for admin review.", consent=True)
        self.service.submit_employee(self.applicant, employee_input)
        profile = self.service.dashboard(self.applicant)["profile"]
        self.assertEqual(profile["status"], "approved")
        self.assertEqual(profile["employee_status"], "pending")
        with self.service._connect() as db:
            self.service._approved(db, self.applicant.id, "applicant")
        self.service.review(self.admin, self.applicant.id, ReferralReviewInput(status="rejected", note="More employment evidence needed."))
        self.assertEqual(self.service.dashboard(self.applicant)["profile"]["status"], "approved")
        self.service.submit_employee(self.applicant, employee_input)
        self.service.review(self.admin, self.applicant.id, ReferralReviewInput(status="approved", note="Employment verified.", linked_account_id="acc_employee123"))
        self.assertEqual(self.service.dashboard(self.applicant)["profile"]["employee_status"], "approved")

    def test_phone_is_only_revealed_to_paid_participants(self):
        order = self.setup_wallet()
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET contact_phone='+919876543210' WHERE user_id=2")
        self.assertNotIn("contact_phone", self.service.listings()[0])
        self.assertNotIn("phone", self.service.dashboard(self.applicant)["requests"][0])
        self.assertEqual(self.service.contact(self.applicant, order["request_id"])["phone"], "+919876543210")
        self.assert_http(404, self.service.contact, self.stranger, order["request_id"])

    def test_legacy_direct_payment_does_not_create_wallet_credit(self):
        order = self.service.create_order(self.applicant, self.setup_listing())
        with self.service._connect() as db:
            db.execute("UPDATE referral_requests SET payout_mode='direct' WHERE id=?", (order["request_id"],))
        self.verify(order)
        self.assertEqual(self.service.wallet.summary(self.employee.id)["credits"], [])

    def test_job_id_is_required_and_preserved(self):
        listing = self.setup_listing()
        self.assertEqual(self.service.listings()[0]["job_id"], "JOB-123")
        with self.assertRaises(ValidationError):
            ReferralListingInput(title="Engineer", location="Remote", eligibility="both",
                job_url="https://example.com/job", description="Complete description of the engineering job.")

    def test_concurrent_withdrawals_never_reserve_same_earning_twice(self):
        from concurrent.futures import ThreadPoolExecutor
        order = self.setup_wallet()
        self.complete_referral(order)
        def withdraw():
            try:
                return self.service.wallet.withdraw(self.employee)
            except HTTPException as exc:
                self.assertEqual(exc.status_code, 409)
                return None
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: withdraw(), range(2)))
        wallet = self.service.wallet.summary(self.employee.id)
        self.assertEqual(len(wallet["withdrawals"]), 1)
        self.assertEqual(wallet["withdrawn"], 2500)
        self.assertEqual(wallet["available"], 0)
        self.assertTrue(any(results))

    def test_existing_employee_approval_migrates_to_both_modes(self):
        self.setup_listing()
        with self.service._connect() as db:
            db.execute("UPDATE referral_profiles SET role='employee' WHERE user_id=2")
            db.execute("ALTER TABLE referral_profiles DROP COLUMN employee_status")
        upgraded = ReferralService(self.settings)
        profile = upgraded.dashboard(self.employee)["profile"]
        self.assertEqual(profile["status"], "approved")
        self.assertEqual(profile["employee_status"], "approved")
        self.assertEqual(profile["role"], "both")
        self.assertEqual(len(upgraded.listings()), 1)

    def test_phone_normalisation_and_digit_limits(self):
        data = dict(role="applicant", experience="fresher", contact_email="person@example.com",
            profile_url="https://example.com/profile", evidence_url="https://example.com/evidence",
            verification_note="Identity evidence for review.", consent=True)
        self.assertEqual(ReferralProfileInput(**data, contact_phone="+91 98765 43210").contact_phone, "+919876543210")
        for phone in ("1234", "+12345678901234567890", "call-me"):
            with self.assertRaises(ValidationError):
                ReferralProfileInput(**data, contact_phone=phone)


if __name__ == "__main__":
    unittest.main()
