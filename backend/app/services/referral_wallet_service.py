from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from backend.app.services.referral_sample_wallet import SampleReferralWallet


class ReferralWalletService:
    """Track earned fees backed by held Route transfers; release only those transfers."""

    def __init__(self, referrals):
        self.referrals = referrals
        with referrals._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS referral_wallet_withdrawals (
                    id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, amount INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'processing', note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS referral_wallet_credits (
                    request_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, amount INTEGER NOT NULL,
                    submitted INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'pending',
                    transfer_id TEXT UNIQUE, withdrawal_id TEXT,
                    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS referral_wallet_owner
                    ON referral_wallet_credits(user_id,state);
            """)
            referrals._add_column(db,'referral_wallet_withdrawals','processing_token','TEXT')
            referrals._add_column(db,'referral_wallet_withdrawals','processing_until','TEXT')
            referrals._add_column(db,'referral_wallet_withdrawals','destination','TEXT NOT NULL DEFAULT \'Verified linked account\'')
        self.sample=SampleReferralWallet(referrals)

    def record_credit(self, db, request):
        if request["payout_mode"] == "sample":
            return
        now = datetime.now(UTC).isoformat()
        submitted = request['completion_status']=='confirmed'
        db.execute("""INSERT OR IGNORE INTO referral_wallet_credits
            (request_id,user_id,amount,submitted,state,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?)""", (request["id"], request["employee_id"], request["amount"],
                int(submitted), "funding" if submitted else "pending", now, now))

    def summary(self, user_id):
        with self.referrals._connect() as db:
            credits = [dict(row) for row in db.execute("""SELECT c.*, l.title,l.company,l.job_id,
                r.proof_url,r.completion_status,r.completion_note,r.order_id,r.payment_id,
                r.linked_account_id AS payout_account_id,r.amount AS gross_amount,0 AS deductions,
                a.name AS applicant_name,
                CASE WHEN p.linked_account_id=r.linked_account_id THEN p.payout_last4 ELSE '' END AS payout_last4
                FROM referral_wallet_credits c JOIN referral_requests r ON r.id=c.request_id
                LEFT JOIN referral_profiles a ON a.user_id=r.applicant_id
                LEFT JOIN referral_profiles p ON p.user_id=r.employee_id
                JOIN referral_listings l ON l.id=r.listing_id WHERE c.user_id=? AND r.payout_mode!='sample'
                ORDER BY c.created_at DESC""", (user_id,))]
            withdrawals = [dict(row) for row in db.execute(
                "SELECT * FROM referral_wallet_withdrawals WHERE user_id=? ORDER BY created_at DESC", (user_id,))]
        total = lambda states: sum(c["amount"] for c in credits if c["state"] in states)
        eligible=[c for c in reversed(credits) if c['state']=='available' and c['submitted'] and not c['withdrawal_id']][:100]
        destinations=sorted({f"Bank ending {c['payout_last4']}" if c['payout_last4'] else f"Verified account ending {c['payout_account_id'][-6:]}" for c in eligible})
        return {"currency": "INR", "available": total({"available"}),
                "pending": total({"pending", "funding"}), "processing": total({"processing"}),
                "withdrawn": total({"released", "settled"}),
                "released":total({'released'}),"settled":total({'settled'}),
                "withdrawable_amount":sum(c['amount'] for c in eligible),
                "destination":', '.join(destinations) or 'Your verified linked account',
                "total_earned": sum(c["amount"] for c in credits if c["state"] != "refunded"),
                "credits": credits, "withdrawals": withdrawals}

    def _credit(self, db, request_id):
        return db.execute("""SELECT c.*, r.order_id,r.payment_id,r.linked_account_id,
                r.payment_status,r.payout_mode,r.completion_status,r.status AS request_status FROM referral_wallet_credits c
                JOIN referral_requests r ON r.id=c.request_id WHERE c.request_id=?""", (request_id,)).fetchone()

    @staticmethod
    def _validate_transfer(credit, transfer):
        import re
        if (not re.fullmatch(r"trf_[A-Za-z0-9]+", str(transfer.get("id", "")))
                or transfer.get("recipient") != credit["linked_account_id"]
                or transfer.get("source") not in {credit["order_id"], credit["payment_id"]}
                or transfer.get("amount") != credit["amount"] or transfer.get("currency") != "INR"
                or transfer.get("amount_reversed", 0)):
            raise HTTPException(409, "The provider transfer does not match this wallet earning.")

    def sync_credit(self, request_id):
        with self.referrals._connect() as db:
            credit = self._credit(db, request_id)
        if not credit or credit["payout_mode"] == "sample" or credit["state"] in {"refunded", "processing"}:
            return
        payment=self.referrals._gateway('GET',f"/payments/{credit['payment_id']}")
        if payment.get('id')!=credit['payment_id'] or payment.get('order_id')!=credit['order_id'] or payment.get('amount')!=credit['amount'] or payment.get('currency')!='INR':
            raise HTTPException(409,'The provider payment does not match this earning.')
        if payment.get('amount_refunded',0):
            with self.referrals._connect() as db:
                db.execute("UPDATE referral_wallet_credits SET state='refunded',updated_at=? WHERE request_id=?",(datetime.now(UTC).isoformat(),request_id))
                db.execute("UPDATE referral_requests SET status='refunded',payment_status='refunded' WHERE id=?",(request_id,))
            return
        if payment.get('status')!='captured': raise HTTPException(409,'The provider has not confirmed capture.')
        if credit["transfer_id"]:
            transfer = self.referrals._gateway("GET", f"/transfers/{credit['transfer_id']}")
        else:
            order = self.referrals._gateway("GET", f"/orders/{credit['order_id']}?expand[]=transfers")
            candidates = [t for t in (order.get("transfers") or {}).get("items", [])
                          if t.get("recipient") == credit["linked_account_id"] and t.get("amount") == credit["amount"]]
            if len(candidates) != 1:
                return  # Transfers can still be processing after capture.
            transfer = candidates[0]
        self._validate_transfer(credit, transfer)
        if transfer.get("status") != "processed":
            return
        if transfer.get("on_hold") is True or transfer.get("on_hold") == 1:
            state = "available" if credit["submitted"] and credit['completion_status']=='confirmed' else "pending"
            if credit['withdrawal_id']: state='processing'
        elif credit["withdrawal_id"]:
            state = "settled" if transfer.get("settlement_status") == "settled" else "released"
        else:
            state = "external_release"
        with self.referrals._connect() as db:
            db.execute("""UPDATE referral_wallet_credits SET transfer_id=?,state=?,note='',updated_at=?
                WHERE request_id=? AND state=? AND withdrawal_id IS ?""",
                (transfer["id"], state, datetime.now(UTC).isoformat(), request_id, credit["state"], credit["withdrawal_id"]))
            if state=='settled' and credit['withdrawal_id']:
                db.execute("""UPDATE referral_wallet_withdrawals SET status='settled',note='Bank settlement confirmed.',updated_at=?
                    WHERE id=? AND NOT EXISTS (SELECT 1 FROM referral_wallet_credits WHERE withdrawal_id=? AND state!='settled')""",
                    (datetime.now(UTC).isoformat(),credit['withdrawal_id'],credit['withdrawal_id']))

    def refresh(self, user):
        with self.referrals._connect() as db:
            request_ids = [r[0] for r in db.execute("""SELECT request_id FROM referral_wallet_credits
                WHERE user_id=? AND state IN ('pending','funding','available','released')""", (user.id,))]
        warnings = []
        for request_id in request_ids:
            try:
                self.sync_credit(request_id)
            except HTTPException as exc:
                warnings.append(str(exc.detail))
                # A stale available credit must not survive failed provider reconciliation.
                with self.referrals._connect() as db:
                    db.execute("""UPDATE referral_wallet_credits SET state=CASE WHEN state='available'
                        THEN 'funding' ELSE state END,note=? WHERE request_id=? AND state!='refunded'""",
                        (str(exc.detail), request_id))
        with self.referrals._connect() as db:
            db.execute("""UPDATE referral_wallet_withdrawals SET status='settled',
                note='Bank settlement confirmed.',updated_at=? WHERE user_id=? AND status='released'
                AND NOT EXISTS (SELECT 1 FROM referral_wallet_credits c WHERE c.withdrawal_id=referral_wallet_withdrawals.id
                    AND c.state!='settled')""", (datetime.now(UTC).isoformat(), user.id))
        return {**self.summary(user.id), "warnings": list(dict.fromkeys(warnings))}

    def withdraw(self, user, expected_amount=None, *, process=True):
        if self.referrals.payout.summary(user.id):
            self.referrals.payout.process(user)
        self.refresh(user)
        with self.referrals._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.referrals._approved(db, user.id, "employee")
            self.referrals.payout.require_ready(db, user.id)
            existing = db.execute("SELECT id FROM referral_wallet_withdrawals WHERE user_id=? AND status='processing' LIMIT 1", (user.id,)).fetchone()
            if existing:
                withdrawal_id = existing["id"]
            else:
                credits = db.execute("""SELECT c.* FROM referral_wallet_credits c
                    JOIN referral_requests r ON r.id=c.request_id WHERE c.user_id=?
                    AND c.state='available' AND c.submitted=1 AND c.withdrawal_id IS NULL
                    AND c.transfer_id IS NOT NULL AND r.status='referred' AND r.completion_status='confirmed' AND r.payment_status='captured' AND r.payout_mode!='sample'
                    ORDER BY c.created_at LIMIT 100""", (user.id,)).fetchall()
                if not credits:
                    raise HTTPException(409, "No verified earnings are available to withdraw yet.")
                amount=sum(c['amount'] for c in credits)
                if expected_amount is not None and expected_amount!=amount:
                    raise HTTPException(409,'The withdrawable amount changed. Refresh and confirm the amount again.')
                withdrawal_id = f"wd_{uuid4().hex}"
                now = datetime.now(UTC).isoformat()
                db.execute("INSERT INTO referral_wallet_withdrawals(id,user_id,amount,created_at,updated_at) VALUES(?,?,?,?,?)",
                           (withdrawal_id, user.id, amount, now, now))
                db.executemany("UPDATE referral_wallet_credits SET state='processing',withdrawal_id=?,updated_at=? WHERE request_id=?",
                               [(withdrawal_id, now, c["request_id"]) for c in credits])
                db.execute('UPDATE referral_wallet_withdrawals SET destination=? WHERE id=?',(self.summary(user.id)['destination'],withdrawal_id))
        if not process:
            return {'message':'Withdrawal queued. Your funds are reserved while the original transfers are released.',
                'withdrawal_id':withdrawal_id,'wallet':self.summary(user.id)}
        return self.process_withdrawal(user, withdrawal_id)

    def process_withdrawal(self, user, withdrawal_id):
        token=uuid4().hex
        busy=False
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self.referrals._approved(db, user.id, "employee")
            self.referrals.payout.require_ready(db, user.id)
            withdrawal = db.execute("SELECT * FROM referral_wallet_withdrawals WHERE id=? AND user_id=?", (withdrawal_id, user.id)).fetchone()
            if not withdrawal:
                raise HTTPException(404, "Your withdrawal was not found.")
            now=datetime.now(UTC)
            busy=bool(withdrawal['processing_until'] and withdrawal['processing_until']>now.isoformat())
            if not busy:
                db.execute('UPDATE referral_wallet_withdrawals SET processing_token=?,processing_until=? WHERE id=?',
                    (token,(now+timedelta(minutes=2)).isoformat(),withdrawal_id))
            request_ids = [r[0] for r in db.execute("SELECT request_id FROM referral_wallet_credits WHERE withdrawal_id=? AND state='processing'", (withdrawal_id,))]
        if busy:
            return {'message':'This withdrawal is already processing. Refresh its status shortly.','withdrawal_id':withdrawal_id,'wallet':self.summary(user.id)}
        for request_id in request_ids:
            try:
                with self.referrals._connect() as db:
                    claim=db.execute('UPDATE referral_wallet_withdrawals SET processing_until=? WHERE id=? AND processing_token=?',
                        ((datetime.now(UTC)+timedelta(minutes=2)).isoformat(),withdrawal_id,token))
                    if claim.rowcount!=1: break
                    credit = self._credit(db, request_id)
                if credit["state"] != "processing":
                    continue
                if credit["payout_mode"] == "sample":
                    raise HTTPException(409, "Sample payments cannot fund withdrawals.")
                if credit["payment_status"] != "captured" or credit["request_status"] != "referred" or credit['completion_status']!='confirmed':
                    raise HTTPException(409, "This earning is no longer eligible for withdrawal.")
                # Confirm capture and any refund immediately before releasing the original held transfer.
                payment = self.referrals._gateway("GET", f"/payments/{credit['payment_id']}")
                if (payment.get("id") == credit["payment_id"] and payment.get("order_id") == credit["order_id"]
                        and payment.get("amount_refunded", 0)):
                    with self.referrals._connect() as db:
                        db.execute("UPDATE referral_wallet_credits SET state='refunded' WHERE request_id=?", (request_id,))
                        db.execute("UPDATE referral_requests SET status='refunded',payment_status='refunded' WHERE id=?", (request_id,))
                    raise HTTPException(409, "This earning was refunded and cannot be withdrawn.")
                if (payment.get("id") != credit["payment_id"] or payment.get("order_id") != credit["order_id"]
                        or payment.get("status") != "captured" or payment.get("amount_refunded", 0)
                        or payment.get("amount") != credit["amount"] or payment.get("currency") != "INR"):
                    raise HTTPException(409, "This payment cannot fund a withdrawal.")
                transfer = self.referrals._gateway("GET", f"/transfers/{credit['transfer_id']}")
                self._validate_transfer(credit, transfer)
                if transfer.get("id") != credit["transfer_id"] or transfer.get("status") != "processed":
                    raise HTTPException(409, "The provider transfer is not ready for withdrawal.")
                if transfer.get("on_hold") is True or transfer.get("on_hold") == 1:
                    transfer = self.referrals._gateway("PATCH", f"/transfers/{credit['transfer_id']}", {"on_hold": False})
                    self._validate_transfer(credit, transfer)
                if (transfer.get("id") != credit["transfer_id"] or transfer.get("status") != "processed"
                        or transfer.get("on_hold") not in {False, 0}):
                    raise HTTPException(502, "Withdrawal release could not be confirmed. Retry to check its status.")
                state = "settled" if transfer.get("settlement_status") == "settled" else "released"
                with self.referrals._connect() as db:
                    db.execute("""UPDATE referral_wallet_credits SET state=?,note='',updated_at=?
                        WHERE request_id=? AND state='processing'""", (state, datetime.now(UTC).isoformat(), request_id))
            except HTTPException as exc:
                with self.referrals._connect() as db:
                    db.execute("UPDATE referral_wallet_credits SET note=? WHERE request_id=?", (str(exc.detail), request_id))
        with self.referrals._connect() as db:
            states = [r[0] for r in db.execute("SELECT state FROM referral_wallet_credits WHERE withdrawal_id=?", (withdrawal_id,))]
            if not states:
                raise HTTPException(409,'No earnings are attached to this withdrawal.')
            state = "processing" if "processing" in states else "needs_attention" if any(s not in {"released", "settled"} for s in states) else "settled" if all(s == "settled" for s in states) else "released"
            note = "Released to your verified account; bank settlement follows the provider schedule." if state == "released" else "Bank settlement confirmed." if state == "settled" else "Some earnings need provider reconciliation. Retry to check the same withdrawal; funds remain reserved."
            db.execute("UPDATE referral_wallet_withdrawals SET status=?,note=?,updated_at=? WHERE id=?", (state, note, datetime.now(UTC).isoformat(), withdrawal_id))
            db.execute('UPDATE referral_wallet_withdrawals SET processing_token=NULL,processing_until=NULL WHERE id=? AND processing_token=?',(withdrawal_id,token))
        return {"message": note, "withdrawal_id": withdrawal_id, "wallet": self.summary(user.id)}

    def reconcile_event(self,event):
        entity=(event.get('payload',{}).get('transfer') or {}).get('entity') or {}
        with self.referrals._connect() as db:
            if entity.get('id'):
                ids=[r[0] for r in db.execute('''SELECT c.request_id FROM referral_wallet_credits c JOIN referral_requests r ON r.id=c.request_id
                    WHERE c.transfer_id=? OR r.order_id=? OR r.payment_id=?''',(entity['id'],entity.get('source'),entity.get('source')))]
            else:
                ids=[r[0] for r in db.execute("SELECT request_id FROM referral_wallet_credits WHERE state='released' ORDER BY updated_at LIMIT 100")]
        for rid in ids:
            self.sync_credit(rid)

    def admin_retry(self,admin,withdrawal_id):
        self.referrals.require_admin(admin)
        with self.referrals._connect() as db:
            row=db.execute('SELECT w.user_id,p.name,p.account_email FROM referral_wallet_withdrawals w JOIN referral_profiles p ON p.user_id=w.user_id WHERE w.id=?',(withdrawal_id,)).fetchone()
        if not row: raise HTTPException(404,'Withdrawal was not found.')
        from backend.app.services.auth_service import AuthenticatedUser,AuthService
        result=self.process_withdrawal(AuthenticatedUser(row['user_id'],row['name'],row['account_email']),withdrawal_id)
        self.referrals.wallet.refresh(AuthenticatedUser(row['user_id'],row['name'],row['account_email']))
        with self.referrals._connect() as db:
            AuthService._record_activity(db,admin.id,'withdrawal_reconciled','POST',f'/admin/withdrawals/{withdrawal_id}/retry')
        return result
