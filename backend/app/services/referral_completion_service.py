from datetime import UTC, datetime
from fastapi import HTTPException
from backend.app.services.auth_service import AuthService


class ReferralCompletionService:
    def __init__(self, referrals):
        self.referrals = referrals

    def decide(self, user, request_id, decision, note, *, admin=False, local_request=False):
        if admin:
            self.referrals.require_admin(user)
        with self.referrals._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM referral_requests WHERE id=?', (request_id,)).fetchone()
            if not row or (not admin and row['applicant_id'] != user.id):
                raise HTTPException(404, 'Your referral request was not found.')
            self.referrals._require_connection_payment(row, local_request)
            if admin and user.id in {row['employee_id'], row['applicant_id']}:
                raise HTTPException(403, 'Another administrator must review your own referral.')
            if row['status'] != 'referred' or not row['proof_url']:
                raise HTTPException(409, 'The employee must submit referral evidence first.')
            reserved = db.execute('SELECT withdrawal_id FROM referral_wallet_credits WHERE request_id=?', (request_id,)).fetchone()
            sample = db.execute('SELECT withdrawal_id FROM referral_sample_wallet_credits WHERE request_id=?', (request_id,)).fetchone()
            if (reserved and reserved['withdrawal_id']) or (sample and sample['withdrawal_id']):
                raise HTTPException(409, 'A withdrawal already includes this earning. Contact support for settlement or refund review.')
            target = {'confirm': 'confirmed', 'dispute': 'disputed', 'reject': 'rejected'}[decision]
            if not admin and decision == 'reject':
                raise HTTPException(403, 'Administrator review is required.')
            if row['completion_status'] == target:
                return {'message': f'Referral already {target}.'}
            if row['completion_status'] == 'disputed' and not admin:
                raise HTTPException(409, 'An administrator must resolve this dispute.')
            self.referrals._approved(db, row['applicant_id'], 'applicant')
            self.referrals._approved(db, row['employee_id'], 'employee')
            db.execute('''UPDATE referral_requests SET completion_status=?,completion_note=?,
                completion_by=?,completion_at=? WHERE id=?''', (target, note, user.id, datetime.now(UTC).isoformat(), request_id))
            confirmed = target == 'confirmed'
            db.execute("""UPDATE referral_wallet_credits SET submitted=?,state=CASE WHEN state='refunded' THEN state
                WHEN ? THEN 'funding' ELSE 'pending' END,updated_at=? WHERE request_id=? AND withdrawal_id IS NULL""",
                (int(confirmed), confirmed, datetime.now(UTC).isoformat(), request_id))
            db.execute("UPDATE referral_sample_wallet_credits SET state=?,updated_at=? WHERE request_id=? AND withdrawal_id IS NULL",
                ('available' if confirmed else 'pending', datetime.now(UTC).isoformat(), request_id))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='user_activity'").fetchone():
                AuthService._record_activity(db, user.id, f'referral_{target}', 'POST', f'/referrals/requests/{request_id}/completion', note=note)
        if confirmed and row['payout_mode'] != 'sample':
            try:
                self.referrals.wallet.sync_credit(request_id)
            except HTTPException:
                pass
        return {'message': 'Referral confirmed. Earnings become available when held funds are verified.' if confirmed else f'Referral {target}. Earnings remain on hold.'}
