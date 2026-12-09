from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.services.auth_service import AuthService
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID


class AdminService:
    def __init__(self, auth, referrals, payments):
        self.auth = auth
        self.referrals = referrals
        self.payments = payments

    def overview(self):
        with self.auth._connect() as db:
            scalar = lambda sql: db.execute(sql).fetchone()[0]
            return {
                "users": scalar("SELECT COUNT(*) FROM users WHERE role='user'"),
                "blocked_users": scalar("SELECT COUNT(*) FROM users WHERE role='user' AND blocked_at IS NOT NULL"),
                "pending_profiles": scalar("""SELECT COUNT(*) FROM referral_profiles p WHERE status='pending' OR employee_status='pending'
                    OR EXISTS (SELECT 1 FROM referral_payout_accounts b WHERE b.user_id=p.user_id AND b.review_status='pending')"""),
                "active_listings": scalar("SELECT COUNT(*) FROM referral_listings l JOIN users u ON u.id=l.employee_id WHERE l.active=1 AND u.blocked_at IS NULL"),
                "referral_requests": scalar("SELECT COUNT(*) FROM referral_requests"),
                "product_revenue": scalar("SELECT COALESCE(SUM(amount),0) FROM payment_orders WHERE status IN ('captured','paid')"),
                "referral_revenue": scalar("SELECT COALESCE(SUM(amount),0) FROM referral_requests WHERE status IN ('paid','contacted','referred') AND payout_mode!='sample'"),
            }

    def users(self, q, status, limit, offset):
        filters = ["u.role='user'"]
        params = []
        if q:
            filters.append("(u.name LIKE ? OR u.email LIKE ?)")
            params += [f"%{q}%"] * 2
        if status == "blocked":
            filters.append("u.blocked_at IS NOT NULL")
        elif status == "active":
            filters.append("u.blocked_at IS NULL")
        where = " AND ".join(filters)
        with self.auth._connect() as db:
            total = db.execute(f"SELECT COUNT(*) FROM users u WHERE {where}", params).fetchone()[0]
            rows = db.execute(f"""SELECT u.id,u.name,u.email,u.created_at,u.blocked_at,u.block_reason,
                p.status AS profile_status,p.employee_status,p.role AS referral_role,
                (SELECT MAX(created_at) FROM user_activity WHERE user_id=u.id) AS last_activity_at
                FROM users u LEFT JOIN referral_profiles p ON p.user_id=u.id
                WHERE {where} ORDER BY u.created_at DESC,u.id DESC LIMIT ? OFFSET ?""", [*params, limit, offset])
            return {"items": [dict(row) for row in rows], "total": total}

    def user_detail(self, user_id):
        with self.auth._connect() as db:
            user = db.execute("SELECT id,name,email,created_at,blocked_at,block_reason FROM users WHERE id=? AND role='user'", (user_id,)).fetchone()
            if not user:
                raise HTTPException(404, "User was not found.")
            profile = db.execute("SELECT * FROM referral_profiles WHERE user_id=?", (user_id,)).fetchone()
            return {
                "user": dict(user), "profile": dict(profile) if profile else None,
                "listings": [dict(row) for row in db.execute("SELECT * FROM referral_listings WHERE employee_id=? ORDER BY id DESC LIMIT 50", (user_id,))],
                "requests": [dict(row) for row in db.execute("""SELECT r.*,l.title,l.company FROM referral_requests r
                    JOIN referral_listings l ON l.id=r.listing_id WHERE r.applicant_id=? OR r.employee_id=? ORDER BY r.id DESC LIMIT 50""", (user_id, user_id))],
                "payments": [dict(row) for row in db.execute("SELECT * FROM payment_orders WHERE user_id=? ORDER BY created_at DESC LIMIT 50", (user_id,))],
                "activity": [dict(row) for row in db.execute("SELECT * FROM user_activity WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,))],
                "wallet": self.referrals.wallet.summary(user_id),
                "payout_account": self.referrals.payout.summary(user_id),
            }

    def set_block(self, admin, user_id, blocked, reason):
        with self.auth._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
            if not user:
                raise HTTPException(404, "User was not found.")
            if user["role"] == "admin" or admin.id == user_id:
                raise HTTPException(403, "Administrator accounts cannot be blocked here.")
            db.execute("UPDATE users SET blocked_at=?,block_reason=?,token_version=token_version+1 WHERE id=?",
                (datetime.now(UTC).isoformat() if blocked else None, reason if blocked else "", user_id))
            AuthService._record_activity(db, admin.id, "block_user" if blocked else "unblock_user",
                "PATCH", f"/admin/users/{user_id}/status", note=reason)
        return {"message": "User blocked. Existing sessions are revoked." if blocked else "User unblocked. They can log in again."}

    def profiles(self, admin, q, status, limit, offset):
        self.referrals.require_admin(admin)
        review_status = """CASE WHEN p.employee_status IN ('pending','rejected') THEN p.employee_status
            WHEN p.status!='approved' THEN p.status
            WHEN EXISTS (SELECT 1 FROM referral_payout_accounts b WHERE b.user_id=p.user_id AND b.review_status!='approved')
            THEN (SELECT CASE WHEN b.review_status='rejected' THEN 'rejected' ELSE 'pending' END
                  FROM referral_payout_accounts b WHERE b.user_id=p.user_id)
            ELSE p.status END"""
        filters, params = ["1=1"], []
        if q:
            filters.append("(p.name LIKE ? OR p.account_email LIKE ? OR p.company LIKE ?)")
            params += [f"%{q}%"] * 3
        if status:
            filters.append(f"({review_status})=?")
            params.append(status)
        where = " AND ".join(filters)
        with self.auth._connect() as db:
            total = db.execute(f"SELECT COUNT(*) FROM referral_profiles p WHERE {where}", params).fetchone()[0]
            rows = db.execute(f"""SELECT p.*,u.blocked_at,{review_status} AS review_status,
                (p.employee_status IN ('pending','rejected') OR p.linked_account_id='{SAMPLE_LINKED_ACCOUNT_ID}') AS employee_review,
                p.linked_account_id='{SAMPLE_LINKED_ACCOUNT_ID}' AS sample_account
                FROM referral_profiles p LEFT JOIN users u ON u.id=p.user_id WHERE {where}
                ORDER BY CASE WHEN p.status='pending' OR p.employee_status='pending' THEN 0 ELSE 1 END,
                p.created_at DESC,p.user_id DESC LIMIT ? OFFSET ?""", [*params, limit, offset])
            return {"items": [{**dict(row), 'payout_account': self.referrals.payout.summary(row['user_id'])} for row in rows], "total": total}

    def records(self, kind, q, status, limit, offset):
        sources = {
            "listings": ("referral_listings l LEFT JOIN users u ON u.id=l.employee_id", "l.*,u.name AS user_name,u.email AS user_email,u.blocked_at", "l.title || ' ' || l.company || ' ' || COALESCE(u.email,'')", "CASE WHEN l.active=1 THEN 'active' ELSE 'paused' END", "l.id"),
            "requests": ("referral_requests r JOIN referral_listings l ON l.id=r.listing_id LEFT JOIN users a ON a.id=r.applicant_id LEFT JOIN users e ON e.id=r.employee_id", "r.*,r.payout_mode='sample' AS sample_payment,l.title,l.company,a.name AS applicant_name,a.email AS applicant_email,e.name AS employee_name,e.email AS employee_email", "l.title || ' ' || COALESCE(a.email,'') || ' ' || COALESCE(e.email,'')", "r.status", "r.id"),
            "payments": ("payment_orders p LEFT JOIN users u ON u.id=p.user_id", "p.*,u.name AS user_name,u.email AS user_email", "p.razorpay_order_id || ' ' || COALESCE(u.email,'')", "p.status", "p.created_at"),
            "withdrawals": ("referral_wallet_withdrawals w LEFT JOIN users u ON u.id=w.user_id", "w.*,u.name AS user_name,u.email AS user_email", "w.id || ' ' || COALESCE(u.email,'')", "w.status", "w.created_at"),
            "activity": ("user_activity x LEFT JOIN users u ON u.id=x.user_id", "x.*,u.name AS user_name,u.email AS user_email,u.role AS actor_role", "x.action || ' ' || x.path || ' ' || COALESCE(u.email,'') || ' ' || x.note", "COALESCE(u.role,'user')", "x.id"),
        }
        sources['completions']=("referral_requests r JOIN referral_listings l ON l.id=r.listing_id LEFT JOIN referral_profiles a ON a.user_id=r.applicant_id LEFT JOIN referral_profiles e ON e.user_id=r.employee_id LEFT JOIN referral_wallet_credits c ON c.request_id=r.id",
            "r.*,l.title,l.company,a.name AS applicant_name,e.name AS employee_name,c.state AS earning_state",
            "l.title || ' ' || COALESCE(a.name,'') || ' ' || COALESCE(e.name,'')","r.completion_status","r.id")
        source, fields, search, status_column, order = sources[kind]
        filters, params = ["1=1"], []
        if kind=='completions': filters.append("r.completion_status!='not_submitted'")
        if q:
            filters.append(f"({search}) LIKE ?")
            params.append(f"%{q}%")
        if status:
            filters.append(f"({status_column})=?")
            params.append(status)
        where = " AND ".join(filters)
        with self.auth._connect() as db:
            total = db.execute(f"SELECT COUNT(*) FROM {source} WHERE {where}", params).fetchone()[0]
            rows = db.execute(f"SELECT {fields} FROM {source} WHERE {where} ORDER BY {order} DESC LIMIT ? OFFSET ?", [*params, limit, offset])
            return {"items": [dict(row) for row in rows], "total": total}

    def set_listing(self, admin, listing_id, active):
        with self.auth._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT l.id,u.blocked_at,p.status,p.employee_status FROM referral_listings l LEFT JOIN users u ON u.id=l.employee_id LEFT JOIN referral_profiles p ON p.user_id=l.employee_id WHERE l.id=?", (listing_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Listing was not found.")
            if active and (row["blocked_at"] or row["status"] != "approved" or row["employee_status"] != "approved"):
                raise HTTPException(409, "Only an approved, active employee can have an active listing.")
            db.execute("UPDATE referral_listings SET active=? WHERE id=?", (int(active), listing_id))
            AuthService._record_activity(db, admin.id, "resume_listing" if active else "pause_listing", "PATCH", f"/admin/listings/{listing_id}")
        return {"message": "Listing activated." if active else "Listing paused."}
