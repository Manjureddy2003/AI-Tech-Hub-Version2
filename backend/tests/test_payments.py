from __future__ import annotations

import hmac
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from backend.app.models.payments import VerifyPaymentRequest
from backend.app.services.auth_service import AuthenticatedUser
from backend.app.services.payment_service import PaymentService, calculate_cart, payment_signature
from fastapi import HTTPException


class PaymentPricingTests(unittest.TestCase):
    def test_server_calculates_paid_cart_in_paise(self) -> None:
        products, amount = calculate_cart(["roadmaps", "resume-builder", "ai-job-agent"])
        self.assertEqual([product.id for product in products], ["roadmaps", "resume-builder", "ai-job-agent"])
        self.assertEqual(amount, 14700)

    def test_free_products_do_not_increase_total(self) -> None:
        _, amount = calculate_cart(["ai-chatbot", "ai-products", "mentor-agent"])
        self.assertEqual(amount, 0)

    def test_duplicate_product_is_only_charged_once(self) -> None:
        _, amount = calculate_cart(["roadmaps", "roadmaps"])
        self.assertEqual(amount, 4900)

    def test_unknown_product_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_cart(["roadmaps", "not-a-product"])

    def test_signature_is_sha256_hmac(self) -> None:
        generated = payment_signature("order_123", "pay_456", "secret")
        expected = hmac.new(b"secret", b"order_123|pay_456", "sha256").hexdigest()
        self.assertEqual(generated, expected)

    def test_missing_verification_fields_can_be_reported_as_bad_request(self) -> None:
        payload = VerifyPaymentRequest()
        self.assertIsNone(payload.razorpay_order_id)
        self.assertIsNone(payload.razorpay_payment_id)
        self.assertIsNone(payload.razorpay_signature)

    def test_only_captured_purchases_unlock_paid_products(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = SimpleNamespace(
                auth_db_path=Path(temp_dir) / "auth.db",
                razorpay_key_id=None,
                razorpay_key_secret=None,
                razorpay_webhook_secret=None,
                payment_voucher_code="Shri1702",
            )
            service = PaymentService(settings)
            with service._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO payment_orders
                        (razorpay_order_id, user_id, item_ids, amount, currency, status, receipt, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("order_authorized", 7, json.dumps(["roadmaps"]), 4900, "INR", "authorized", "receipt-1", "now"),
                )
            self.assertFalse(service.has_access(7, "roadmaps"))

            with service._connect() as connection:
                connection.execute(
                    "UPDATE payment_orders SET status = 'captured' WHERE razorpay_order_id = ?",
                    ("order_authorized",),
                )
            self.assertTrue(service.has_access(7, "roadmaps"))
            self.assertFalse(service.has_access(7, "resume-builder"))
            self.assertTrue(service.has_access(7, "ai-chatbot"))

    def test_valid_voucher_sets_zero_bill_and_unlocks_selected_products(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = SimpleNamespace(
                auth_db_path=Path(temp_dir) / "auth.db",
                razorpay_key_id=None,
                razorpay_key_secret=None,
                razorpay_webhook_secret=None,
                payment_voucher_code="Shri1702",
            )
            service = PaymentService(settings)
            quote = service.voucher_quote(["roadmaps", "resume-builder"], "Shri1702")
            self.assertEqual(quote["subtotal"], 9800)
            self.assertEqual(quote["discount"], 9800)
            self.assertEqual(quote["amount"], 0)

            user = AuthenticatedUser(id=12, name="Voucher User", email="voucher@example.com")
            payment = service.redeem_voucher(user, ["roadmaps", "resume-builder"], "Shri1702")
            self.assertEqual(payment.status, "paid")
            self.assertEqual(payment.amount, 0)
            self.assertTrue(service.has_access(user.id, "roadmaps"))
            self.assertTrue(service.has_access(user.id, "resume-builder"))

    def test_invalid_voucher_does_not_unlock_access(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = SimpleNamespace(
                auth_db_path=Path(temp_dir) / "auth.db",
                razorpay_key_id=None,
                razorpay_key_secret=None,
                razorpay_webhook_secret=None,
                payment_voucher_code="Shri1702",
            )
            service = PaymentService(settings)
            with self.assertRaises(HTTPException) as raised:
                service.voucher_quote(["roadmaps"], "wrong-code")
            self.assertEqual(raised.exception.status_code, 400)
            self.assertFalse(service.has_access(13, "roadmaps"))


if __name__ == "__main__":
    unittest.main()
