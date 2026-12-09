from datetime import UTC, datetime
from uuid import uuid4
from fastapi import HTTPException


class SampleReferralWallet:
    def __init__(self, referrals):
        self.referrals = referrals
        with referrals._connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS referral_sample_wallet_credits (
                    request_id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL,amount INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending',withdrawal_id TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS referral_sample_wallet_withdrawals (
                    id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,amount INTEGER NOT NULL,status TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS referral_sample_withdrawal_items (
                    withdrawal_id TEXT NOT NULL,request_id INTEGER NOT NULL,PRIMARY KEY(withdrawal_id,request_id));
            ''')
            db.execute('''INSERT OR IGNORE INTO referral_sample_wallet_credits
                (request_id,user_id,amount,state,created_at,updated_at)
                SELECT id,employee_id,amount,CASE WHEN completion_status='confirmed' THEN 'available' ELSE 'pending' END,
                    created_at,created_at FROM referral_requests WHERE payout_mode='sample' ''')

    def record(self, db, request_id, user_id, amount):
        now = datetime.now(UTC).isoformat()
        db.execute('''INSERT OR IGNORE INTO referral_sample_wallet_credits
            (request_id,user_id,amount,created_at,updated_at) VALUES (?,?,?,?,?)''', (request_id,user_id,amount,now,now))

    def summary(self, user_id):
        with self.referrals._connect() as db:
            credits = [dict(r) for r in db.execute('''SELECT c.*,l.title,l.company,l.job_id,
                r.applicant_id,r.proof_url,r.completion_status,r.completion_note,r.order_id,r.payment_id,
                r.amount AS gross_amount,0 AS deductions FROM referral_sample_wallet_credits c
                JOIN referral_requests r ON r.id=c.request_id JOIN referral_listings l ON l.id=r.listing_id
                WHERE c.user_id=? ORDER BY c.created_at DESC''', (user_id,))]
            withdrawals = [dict(r) for r in db.execute('SELECT * FROM referral_sample_wallet_withdrawals WHERE user_id=? ORDER BY created_at DESC', (user_id,))]
        total = lambda states: sum(c['amount'] for c in credits if c['state'] in states)
        return {'currency':'INR','sample':True,'available':total({'available'}),'pending':total({'pending'}),
            'processing':total({'processing'}),'released':total({'released'}),'settled':total({'settled'}),
            'withdrawn':total({'released','settled'}),'total_earned':sum(c['amount'] for c in credits),
            'destination':'Sample bank ending 0000','credits':credits,'withdrawals':withdrawals,'warnings':[]}

    def withdraw(self, user, expected_amount=None):
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self.referrals._approved(db,user.id,'employee')
            credits = db.execute("SELECT * FROM referral_sample_wallet_credits WHERE user_id=? AND state='available' AND withdrawal_id IS NULL", (user.id,)).fetchall()
            amount = sum(c['amount'] for c in credits)
            if not amount:
                raise HTTPException(409,'No sample earnings are available. Submit and confirm a sample referral first.')
            if expected_amount is not None and expected_amount != amount:
                raise HTTPException(409,'Sample balance changed. Review the amount again.')
            withdrawal_id, now = f'sample_wd_{uuid4().hex}', datetime.now(UTC).isoformat()
            db.execute("INSERT INTO referral_sample_wallet_withdrawals VALUES (?,?,?,'processing',?,?,?)",
                (withdrawal_id,user.id,amount,'Simulation only. No bank transfer.',now,now))
            for c in credits:
                db.execute("UPDATE referral_sample_wallet_credits SET state='processing',withdrawal_id=?,updated_at=? WHERE request_id=?", (withdrawal_id,now,c['request_id']))
                db.execute('INSERT INTO referral_sample_withdrawal_items VALUES (?,?)',(withdrawal_id,c['request_id']))
        return {'message':'Sample withdrawal is processing. Simulate its next status below.','wallet':self.summary(user.id)}

    def advance(self,user,withdrawal_id,action):
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self.referrals._approved(db,user.id,'employee')
            row=db.execute('SELECT * FROM referral_sample_wallet_withdrawals WHERE id=? AND user_id=?',(withdrawal_id,user.id)).fetchone()
            if not row: raise HTTPException(404,'Your sample withdrawal was not found.')
            transitions={('processing','release'):'released',('released','settle'):'settled',('processing','fail'):'failed',('failed','retry'):'processing'}
            target=transitions.get((row['status'],action))
            if not target: raise HTTPException(409,'This sample withdrawal cannot make that transition.')
            ids=[r[0] for r in db.execute('SELECT request_id FROM referral_sample_withdrawal_items WHERE withdrawal_id=?',(withdrawal_id,))]
            if action=='retry':
                for rid in ids:
                    c=db.execute('SELECT * FROM referral_sample_wallet_credits WHERE request_id=?',(rid,)).fetchone()
                    if c['state']!='available' or c['withdrawal_id']:
                        raise HTTPException(409,'These sample earnings are already in another withdrawal.')
            now=datetime.now(UTC).isoformat()
            for rid in ids:
                db.execute('UPDATE referral_sample_wallet_credits SET state=?,withdrawal_id=?,updated_at=? WHERE request_id=?',
                    ('available' if target=='failed' else target,None if target=='failed' else withdrawal_id,now,rid))
            db.execute('UPDATE referral_sample_wallet_withdrawals SET status=?,note=?,updated_at=? WHERE id=?',
                (target,'Simulation only. No money moved.',now,withdrawal_id))
        return {'message':f'Sample withdrawal {target}. No money moved.','wallet':self.summary(user.id)}
