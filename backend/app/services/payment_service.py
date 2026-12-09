from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import httpx
from fastapi import Depends, HTTPException

from backend.app.core.config import Settings, get_settings
from backend.app.models.payments import PaymentProduct, PaymentRecord
from backend.app.services.auth_service import AuthenticatedUser, get_current_user


logger = logging.getLogger(__name__)
RAZORPAY_API_URL = "https://api.razorpay.com/v1"

PRODUCT_CATALOG: tuple[PaymentProduct, ...] = (
    PaymentProduct(
        id="roadmaps",
        name="Roadmaps",
        description="Role-focused AI learning roadmaps.",
        price_paise=4900,
        target_view="roadmaps",
    ),
    PaymentProduct(
        id="resume-builder",
        name="Resume Builder",
        description="Build and export an ATS-ready resume.",
        price_paise=4900,
        target_view="resume",
    ),
    PaymentProduct(
        id="ai-chatbot",
        name="AI Chatbot",
        description="Career questions and guided support.",
        price_paise=0,
        target_view="chatbot",
    ),
    PaymentProduct(
        id="ai-products",
        name="AI Products",
        description="Explore packaged AI solutions.",
        price_paise=0,
        target_view="products",
    ),
    PaymentProduct(
        id="ai-job-agent",
        name="AI Job Agent",
        description="Search, match, and track relevant jobs.",
        price_paise=4900,
        target_view="job-agent",
    ),
    PaymentProduct(
        id="mentor-agent",
        name="Mentor Agent",
        description="Personalised career mentorship.",
        price_paise=0,
        target_view="mentor-agent",
    ),
)
PRODUCTS_BY_ID = {product.id: product for product in PRODUCT_CATALOG}
PAID_PRODUCT_IDS = tuple(product.id for product in PRODUCT_CATALOG if product.price_paise > 0)


def calculate_cart(item_ids: list[str]) -> tuple[list[PaymentProduct], int]:
    unique_ids = list(dict.fromkeys(item_ids))
    unknown_ids = [item_id for item_id in unique_ids if item_id not in PRODUCTS_BY_ID]
    if unknown_ids:
        raise ValueError(f"Unknown product: {unknown_ids[0]}")
    products = [PRODUCTS_BY_ID[item_id] for item_id in unique_ids]
    return products, sum(product.price_paise for product in products)


def payment_signature(order_id: str, payment_id: str, secret: str) -> str:
    message = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


class PaymentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db_path = Path(settings.auth_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def catalog(self) -> list[PaymentProduct]:
        return list(PRODUCT_CATALOG)

    def create_order(self, user: AuthenticatedUser, item_ids: list[str]) -> dict:
        products, amount = calculate_cart(item_ids)
        if amount <= 0:
            raise HTTPException(status_code=400, detail="Your cart contains only free products. No payment is required.")

        key_id, key_secret = self._credentials()
        receipt = f"ath-{user.id}-{uuid4().hex[:20]}"
        payload = {
            "amount": amount,
            "currency": "INR",
            "receipt": receipt,
            "notes": {
                "user_id": str(user.id),
                "user_email": user.email[:256],
                "products": ",".join(product.id for product in products)[:256],
            },
        }
        try:
            response = httpx.post(
                f"{RAZORPAY_API_URL}/orders",
                auth=(key_id, key_secret),
                json=payload,
                timeout=15.0,
            )
            response.raise_for_status()
            order = response.json()
        except httpx.HTTPStatusError as exc:
            logger.error("Razorpay order creation failed: %s", exc)
            if exc.response.status_code == 401:
                raise HTTPException(status_code=401, detail="Razorpay authentication failed.") from exc
            raise HTTPException(status_code=502, detail="Payment checkout is temporarily unavailable.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            logger.error("Razorpay order creation failed: %s", exc)
            raise HTTPException(status_code=502, detail="Payment checkout is temporarily unavailable.") from exc

        if order.get("amount") != amount or order.get("currency") != "INR" or not order.get("id"):
            logger.error("Razorpay returned an invalid order response.")
            raise HTTPException(status_code=502, detail="Payment checkout returned an invalid order.")

        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO payment_orders
                    (razorpay_order_id, user_id, item_ids, amount, currency, status, receipt, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order["id"],
                    user.id,
                    json.dumps([product.id for product in products]),
                    amount,
                    "INR",
                    "created",
                    receipt,
                    now,
                ),
            )

        return {
            "order_id": order["id"],
            "key_id": key_id,
            "amount": amount,
            "currency": "INR",
            "item_ids": [product.id for product in products],
            "item_names": [product.name for product in products],
        }

    def verify_payment(
        self,
        user: AuthenticatedUser,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> PaymentRecord:
        _, key_secret = self._credentials()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM payment_orders WHERE razorpay_order_id = ? AND user_id = ?",
                (razorpay_order_id, user.id),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Payment order was not found.")

        expected = payment_signature(row["razorpay_order_id"], razorpay_payment_id, key_secret)
        if not hmac.compare_digest(expected, razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment verification failed.")

        key_id, key_secret = self._credentials()
        try:
            response = httpx.get(
                f"{RAZORPAY_API_URL}/payments/{razorpay_payment_id}",
                auth=(key_id, key_secret),
                timeout=15.0,
            )
            response.raise_for_status()
            payment = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.error("Razorpay payment lookup failed: %s", exc)
            raise HTTPException(status_code=502, detail="Payment status could not be confirmed.") from exc

        if (
            payment.get("order_id") != row["razorpay_order_id"]
            or payment.get("amount") != row["amount"]
            or payment.get("currency") != row["currency"]
            or payment.get("status") not in {"authorized", "captured"}
        ):
            raise HTTPException(status_code=400, detail="Payment details did not match the order.")

        status = payment["status"]
        paid_at = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE payment_orders
                SET razorpay_payment_id = ?, status = ?, paid_at = ?
                WHERE razorpay_order_id = ? AND user_id = ?
                """,
                (razorpay_payment_id, status, paid_at, row["razorpay_order_id"], user.id),
            )
        return self._get_record(row["razorpay_order_id"], user.id)

    def history(self, user_id: int) -> list[PaymentRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM payment_orders
                WHERE user_id = ? AND status IN ('authorized', 'captured', 'paid')
                ORDER BY created_at DESC LIMIT 20
                """,
                (user_id,),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def access(self, user_id: int) -> dict[str, bool]:
        access = {product_id: False for product_id in PAID_PRODUCT_IDS}
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT item_ids FROM payment_orders
                WHERE user_id = ? AND status IN ('captured', 'paid')
                """,
                (user_id,),
            ).fetchall()
        for row in rows:
            try:
                purchased_ids = json.loads(row["item_ids"])
            except (TypeError, ValueError):
                continue
            for product_id in purchased_ids:
                if product_id in access:
                    access[product_id] = True
        return access

    def has_access(self, user_id: int, product_id: str) -> bool:
        if product_id not in PAID_PRODUCT_IDS:
            return True
        return self.access(user_id).get(product_id, False)

    def voucher_quote(self, item_ids: list[str], voucher_code: str) -> dict[str, int | str | bool]:
        _, subtotal = calculate_cart(item_ids)
        if subtotal <= 0:
            raise HTTPException(status_code=400, detail="No voucher is required for free products.")
        self._validate_voucher(voucher_code)
        return {
            "valid": True,
            "subtotal": subtotal,
            "discount": subtotal,
            "amount": 0,
            "currency": "INR",
        }

    def redeem_voucher(
        self,
        user: AuthenticatedUser,
        item_ids: list[str],
        voucher_code: str,
    ) -> PaymentRecord:
        products, subtotal = calculate_cart(item_ids)
        if subtotal <= 0:
            raise HTTPException(status_code=400, detail="No voucher is required for free products.")
        self._validate_voucher(voucher_code)

        order_id = f"voucher_order_{uuid4().hex[:20]}"
        payment_id = f"voucher_{uuid4().hex[:20]}"
        receipt = f"ath-voucher-{user.id}-{uuid4().hex[:14]}"
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO payment_orders
                    (razorpay_order_id, user_id, item_ids, amount, currency, status, receipt,
                     razorpay_payment_id, created_at, paid_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    user.id,
                    json.dumps([product.id for product in products]),
                    0,
                    "INR",
                    "paid",
                    receipt,
                    payment_id,
                    now,
                    now,
                ),
            )
        return self._get_record(order_id, user.id)

    def process_webhook(self, raw_body: bytes, signature: str | None) -> None:
        webhook_secret = (self.settings.razorpay_webhook_secret or "").strip()
        if not webhook_secret:
            raise HTTPException(status_code=503, detail="Payment webhook is not configured.")
        expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            raise HTTPException(status_code=400, detail="Invalid webhook signature.")

        try:
            event = json.loads(raw_body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid webhook payload.") from exc
        if event.get("event") not in {"payment.captured", "order.paid"}:
            return

        payload = event.get("payload") or {}
        payment_entity = ((payload.get("payment") or {}).get("entity") or {})
        order_entity = ((payload.get("order") or {}).get("entity") or {})
        order_id = payment_entity.get("order_id") or order_entity.get("id")
        payment_id = payment_entity.get("id")
        if not order_id:
            return
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE payment_orders
                SET razorpay_payment_id = COALESCE(?, razorpay_payment_id),
                    status = 'captured',
                    paid_at = COALESCE(paid_at, ?)
                WHERE razorpay_order_id = ?
                """,
                (payment_id, datetime.now(UTC).isoformat(), order_id),
            )

    def _get_record(self, order_id: str, user_id: int) -> PaymentRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM payment_orders WHERE razorpay_order_id = ? AND user_id = ?",
                (order_id, user_id),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Payment order was not found.")
        return self._row_to_record(row)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> PaymentRecord:
        item_ids = json.loads(row["item_ids"])
        return PaymentRecord(
            order_id=row["razorpay_order_id"],
            payment_id=row["razorpay_payment_id"],
            item_ids=item_ids,
            item_names=[PRODUCTS_BY_ID[item_id].name for item_id in item_ids if item_id in PRODUCTS_BY_ID],
            amount=row["amount"],
            currency=row["currency"],
            status=row["status"],
            created_at=row["created_at"],
            paid_at=row["paid_at"],
        )

    def _credentials(self) -> tuple[str, str]:
        key_id = (self.settings.razorpay_key_id or "").strip()
        key_secret = (self.settings.razorpay_key_secret or "").strip()
        if not key_id or not key_secret:
            raise HTTPException(status_code=503, detail="Razorpay payments are not configured yet.")
        return key_id, key_secret

    def _validate_voucher(self, voucher_code: str) -> None:
        configured_code = (self.settings.payment_voucher_code or "").strip()
        supplied_code = voucher_code.strip()
        if not configured_code or not hmac.compare_digest(configured_code, supplied_code):
            raise HTTPException(status_code=400, detail="Voucher code is invalid.")

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS payment_orders (
                    razorpay_order_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    item_ids TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    receipt TEXT NOT NULL UNIQUE,
                    razorpay_payment_id TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    paid_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_payment_orders_user ON payment_orders(user_id, created_at)"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        except Exception:
            connection.rollback()
            raise
        else:
            connection.commit()
        finally:
            connection.close()


_payment_service: PaymentService | None = None


def get_payment_service(settings: Settings = Depends(get_settings)) -> PaymentService:
    global _payment_service
    if _payment_service is None or _payment_service.settings.auth_db_path != settings.auth_db_path:
        _payment_service = PaymentService(settings)
    return _payment_service


def require_product_access(product_id: str):
    def dependency(
        user: AuthenticatedUser = Depends(get_current_user),
        service: PaymentService = Depends(get_payment_service),
    ) -> AuthenticatedUser:
        if not service.has_access(user.id, product_id):
            raise HTTPException(
                status_code=402,
                detail={
                    "message": "Payment is required to use this product.",
                    "product_id": product_id,
                },
            )
        return user

    return dependency
