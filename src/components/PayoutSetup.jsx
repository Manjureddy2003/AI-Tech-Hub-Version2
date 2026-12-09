import { useEffect, useRef, useState } from 'react';

const statuses = {
  queued: 'Setting up your payout account',
  verification_pending: 'Bank verification pending',
  awaiting_admin: 'Bank verified · awaiting admin approval',
  approved: 'Payouts approved',
  rejected: 'Admin review needs changes',
  failed: 'Payout setup was not accepted',
  setup_blocked: 'Payout setup needs administrator action',
  needs_attention: 'Payout setup needs attention',
};

const mobileNumber = (value = '') => {
  const digits = value.replace(/[^0-9]/g, '');
  return /^[6-9][0-9]{9}$/.test(digits) ? `+91${digits}` : /^91[6-9][0-9]{9}$/.test(digits) ? `+${digits}` : '+91';
};

export default function PayoutSetup({ profile, payout, busy, onSubmit, onSync, onVerify, setupRequest }) {
  const [editing, setEditing] = useState(false);
  const confirmationRef = useRef(null);
  const syncRef = useRef(onSync);
  const busyRef = useRef(busy);
  syncRef.current = onSync;
  busyRef.current = busy;
  const [form, setForm] = useState({ account_holder_name: profile?.name || '', phone: mobileNumber(profile?.contact_phone), account_number: '', account_number_confirmation: '', ifsc: '', pan: '', consent: false });
  const eligible = profile && ['pending', 'approved'].includes(profile.status) && profile.employee_status !== 'not_submitted';
  const legacyLinked = profile?.linked_account_id && !profile.sample_account && !payout;
  const canEdit = eligible && !legacyLinked && (!payout || (payout.can_resubmit ?? payout.provider_status === 'failed'));
  const canRetry = payout && (payout.can_retry ?? payout.provider_status !== 'failed');
  const retrySetup = payout && !payout.provider_account_id && ['setup_blocked', 'needs_attention'].includes(payout.provider_status);
  useEffect(() => {
    if (setupRequest && canEdit) setEditing(true);
  }, [setupRequest, canEdit]);
  useEffect(() => {
    if (!payout || !['queued', 'verification_pending'].includes(payout.provider_status)) return;
    const timer = setInterval(() => { if (!busyRef.current) syncRef.current(); }, 30000);
    return () => clearInterval(timer);
  }, [payout?.provider_account_id, payout?.provider_status]);
  useEffect(() => {
    confirmationRef.current?.setCustomValidity(!form.account_number_confirmation || form.account_number_confirmation === form.account_number ? '' : 'Bank account numbers must match.');
  }, [form.account_number, form.account_number_confirmation, editing]);
  const update = (name) => (event) => setForm((current) => ({ ...current, [name]: ['ifsc', 'pan'].includes(name) ? event.target.value.toUpperCase() : event.target.value }));
  return <section className="ref-card ref-payout-setup" aria-label="Payout account setup">
    <div className="ref-row"><div><p className="ref-eyebrow">Bank details</p><h3>{payout ? statuses[payout.status] || 'Payout account' : legacyLinked ? 'Payout account linked' : 'Add your bank account'}</h3></div>{payout && <span className="ref-badge">{payout.provider_mode === 'test' ? 'Razorpay test mode' : 'Bank payouts'}</span>}</div>
    {payout ? <>
      {payout.status === 'approved' && <p>Earnings will go to your bank account ending {payout.bank_last4}.</p>}
      <details className="ref-bank-details" open={payout.status !== 'approved' || undefined}><summary>Bank details and status</summary>
      <dl className="ref-payout-details"><div><dt>Account holder</dt><dd>{payout.holder_name}</dd></div><div><dt>Bank account</dt><dd>•••• {payout.bank_last4}</dd></div><div><dt>IFSC</dt><dd>{payout.ifsc}</dd></div><div><dt>Bank verification</dt><dd>{payout.bank_verification || 'Not confirmed yet'}</dd></div></dl>
      {payout.note && <p className="ref-note">{payout.note}</p>}
      {payout.review_note && <p className="ref-note">Admin note: {payout.review_note}</p>}
      {payout.status === 'awaiting_admin' && <p className="ref-muted">Your bank is verified. An administrator will approve it under Verifications. No further bank details are needed.</p>}
      {payout.status === 'rejected' && <p className="ref-muted">Contact the administrator about the note above. Your bank details will not be changed by refreshing.</p>}
      {payout.provider_status === 'setup_blocked' && <p className="ref-muted">Ask the administrator to resolve the Razorpay configuration, then retry the saved setup below.</p>}
      {payout.provider_status === 'failed' && <p className="ref-muted">This attempt has no bank status to refresh. Use Correct bank details to submit a new setup after resolving the issue above.</p>}
      <div className="ref-actions">{canRetry && <button type="button" className="ref-button ref-secondary" disabled={busy} onClick={onSync}>{retrySetup ? 'Retry saved setup' : 'Check bank status'}</button>}{canEdit && <button type="button" className="ref-button" disabled={busy} onClick={() => setEditing(true)}>Correct bank details</button>}</div>
      </details>
    </> : legacyLinked ? <p>Your payout account is linked. Contact an administrator if the bank destination needs to change.</p> : eligible ? <><p>Add the bank account where you want to receive referral earnings. Bank verification and admin bank approval happen after submission.</p>{!editing && <button type="button" className="ref-button" disabled={busy} onClick={() => setEditing(true)}>Add bank details</button>}</> : <><p>Submit your employment details under Verification first, then add your bank account here.</p><button type="button" className="ref-button ref-secondary" onClick={onVerify}>Verify employment</button></>}
    {editing && canEdit && <form className="ref-form ref-payout-form" autoComplete="off" onSubmit={async (event) => {
      event.preventDefault();
      const submitted = await onSubmit(form);
      if (submitted) { setEditing(false); setForm((current) => ({ ...current, account_number: '', account_number_confirmation: '', pan: '', consent: false })); }
    }}>
      <div className="ref-payout-fields">
        <label className="ref-field"><span>Account holder’s full legal name</span><input name="account_holder_name" required minLength={4} maxLength={200} value={form.account_holder_name} onChange={update('account_holder_name')} placeholder="Name matching your PAN and bank account" /></label>
        <label className="ref-field"><span>Mobile number (include +91)</span><input name="phone" type="tel" required pattern="\+91[6-9][0-9]{9}" maxLength={13} value={form.phone} onChange={update('phone')} placeholder="+919876543210" /></label>
        <label className="ref-field"><span>Bank account number</span><input name="account_number" inputMode="numeric" required pattern="[0-9]{6,20}" minLength={6} maxLength={20} value={form.account_number} onChange={update('account_number')} autoComplete="off" /></label>
        <label className="ref-field"><span>Confirm bank account number</span><input ref={confirmationRef} name="account_number_confirmation" type="password" inputMode="numeric" required pattern="[0-9]{6,20}" minLength={6} maxLength={20} value={form.account_number_confirmation} onChange={update('account_number_confirmation')} autoComplete="new-password" /></label>
        <label className="ref-field"><span>IFSC code</span><input name="ifsc" required pattern="[A-Z]{4}0[A-Z0-9]{6}" maxLength={11} value={form.ifsc} onChange={update('ifsc')} placeholder="HDFC0001234" /></label>
        <label className="ref-field"><span>Individual PAN</span><input name="pan" type="password" required pattern="[A-Z]{3}P[A-Z][0-9]{4}[A-Z]" maxLength={10} value={form.pan} onChange={update('pan')} autoComplete="new-password" /></label>
      </div>
      <p className="ref-muted">Bank and PAN details are encrypted during setup. Admins see your account holder name, masked bank number, IFSC and verification status.</p>
      <label className="ref-consent"><input type="checkbox" required checked={form.consent} onChange={(event) => setForm((current) => ({ ...current, consent: event.target.checked }))} /><span>I confirm this is my bank account, authorize payout verification through Razorpay, and accept the <a href="https://razorpay.com/terms/" target="_blank" rel="noopener noreferrer">Razorpay terms</a>.</span></label>
      <div className="ref-actions"><button className="ref-button" disabled={busy || !form.consent}>{busy ? 'Submitting…' : 'Submit payout details'}</button><button type="button" className="ref-button ref-secondary" disabled={busy} onClick={() => { setEditing(false); setForm((current) => ({ ...current, account_number: '', account_number_confirmation: '', pan: '', consent: false })); }}>Cancel</button></div>
    </form>}
  </section>;
}
