import { useEffect, useMemo, useRef, useState } from 'react';

const money = (amount) => `₹${(amount / 100).toLocaleString('en-IN')}`;
const price = { fresher: 2500, experienced: 5000 };
const walletLabels = { pending: 'Awaiting referral submission', funding: 'Confirming held funds', available: 'Available to withdraw', processing: 'Withdrawal processing', released: 'Released · bank settlement pending', settled: 'Bank settlement confirmed', refunded: 'Refunded', external_release: 'Released outside wallet', needs_attention: 'Needs reconciliation' };

function Field({ label, children }) {
  return <label className="ref-field"><span>{label}</span>{children}</label>;
}

export function VerificationSubmitted({ busy, onCheckStatus, onEdit }) {
  const confirmationRef = useRef(null);
  useEffect(() => {
    confirmationRef.current?.focus({ preventScroll: true });
    confirmationRef.current?.scrollIntoView({ block: 'center' });
  }, []);
  return <section className="ref-card ref-submitted" ref={confirmationRef} tabIndex={-1} aria-label="Verification submission confirmation">
    <div role="status" aria-live="polite" aria-atomic="true">
      <span className="ref-submitted-icon" aria-hidden="true">✓</span>
      <p className="ref-eyebrow">Submission received</p>
      <h3>Submitted successfully!</h3>
      <p>Thank you for submitting your details. We’ll verify them soon.</p>
      <span className="ref-badge ref-badge-pending">Awaiting verification</span>
    </div>
    <p>You can check your approval status here. No need to submit again while your details are being reviewed.</p>
    <div className="ref-actions">
      <button className="ref-button" type="button" disabled={busy} onClick={onCheckStatus}>{busy ? 'Checking…' : 'Check approval status'}</button>
      <button className="ref-button ref-secondary" type="button" disabled={busy} onClick={onEdit}>Edit submitted details</button>
    </div>
  </section>;
}

export function ReferralJobs({ listings, profile, userId, busy, requests, onRefer, onVerify, onRequests, onGive, onRefresh }) {
  const [query, setQuery] = useState('');
  const [level, setLevel] = useState('all');
  const [selectedId, setSelectedId] = useState(null);
  const filtered = useMemo(() => listings.filter((job) => `${job.title} ${job.company} ${job.job_id} ${job.location}`.toLowerCase().includes(query.trim().toLowerCase()) && (level === 'all' || job.eligibility === 'both' || job.eligibility === level)), [listings, query, level]);
  const selected = filtered.find((job) => job.id === selectedId);
  useEffect(() => {
    if (selectedId !== null && !filtered.some((job) => job.id === selectedId)) setSelectedId(null);
  }, [filtered, selectedId]);
  const approved = profile?.status === 'approved';
  const alreadyPaid = selected && requests.some((r) => r.listing_id === selected.id && ['paid', 'contacted', 'referred'].includes(r.status));
  const eligible = selected && (!approved || selected.eligibility === 'both' || selected.eligibility === profile.experience);
  const payoutPending = selected && !selected.sample_checkout_available && (selected.payout_ready === false || selected.sample_account);
  return <>
    {!approved && <div className="ref-banner"><div><strong>{profile?.status === 'pending' ? 'Your profile is awaiting approval.' : 'Explore jobs. Get verified to request a referral.'}</strong><p>Your contact details stay private until you pay for a specific connection.</p></div><button className="ref-button ref-secondary" onClick={onVerify}>Verification</button></div>}
    <div className="ref-toolbar"><Field label="Find your next opportunity"><input type="search" placeholder="Search job name, ID, company, or location" value={query} onChange={(e) => setQuery(e.target.value)} /></Field><Field label="Experience"><select value={level} onChange={(e) => setLevel(e.target.value)}><option value="all">All experience levels</option><option value="fresher">Fresher</option><option value="experienced">Experienced</option></select></Field><button className="ref-button ref-secondary" disabled={busy} onClick={onRefresh}>Refresh</button></div>
    <p className="ref-result-count">{filtered.length} {filtered.length === 1 ? 'job' : 'jobs'} with employee referrals</p>
    {filtered.length ? <div className="ref-job-browser">
      <div className="ref-job-list" aria-label="Available jobs">{filtered.map((job) => <button type="button" key={job.id} className={`ref-job-choice ${selected?.id === job.id ? 'is-selected' : ''}`} aria-pressed={selected?.id === job.id} aria-controls="ref-selected-job" onClick={() => setSelectedId(job.id)}>
        <span className="ref-company-mark" aria-hidden="true">{job.company.slice(0, 2).toUpperCase()}</span><span className="ref-job-choice-copy"><strong>{job.title}</strong><span>{job.company} · {job.location}</span><small>Job ID: {job.job_id || `Listing ${job.id}`}</small><small className="ref-job-choice-level">{job.eligibility === 'both' ? 'Freshers & experienced' : job.eligibility === 'fresher' ? 'Freshers' : 'Experienced'}</small></span><span aria-hidden="true">↗</span>
      </button>)}</div>
      {selected && <article id="ref-selected-job" className="ref-card ref-job-detail" aria-label="Selected job details">
        <div className="ref-row"><div><p className="ref-eyebrow">{selected.company}</p><h3>{selected.title}</h3></div><span className="ref-badge ref-badge-approved">✓ Verified employee</span></div>
        <div className="ref-job-meta"><span>Job ID: {selected.job_id || `Listing ${selected.id}`}</span><span>{selected.location}</span><span>{selected.eligibility === 'both' ? 'Freshers & experienced' : selected.eligibility}</span></div>
        <div className="ref-detail-actions"><div><strong>{approved ? money(price[profile.experience]) : '₹25 fresher · ₹50 experienced'}{selected.sample_checkout_available ? ' · Sample' : ''}</strong><p>{selected.sample_checkout_available ? 'No money charged · ' : ''}One connection with {selected.employee_name}</p></div><button className="ref-button" disabled={busy || selected.employee_id === userId || !eligible || (payoutPending && !alreadyPaid)} onClick={() => alreadyPaid ? onRequests() : approved ? onRefer(selected) : onVerify()}>{selected.employee_id === userId ? 'Your job post' : alreadyPaid ? 'View your referral request' : !eligible ? 'Different experience required' : payoutPending ? 'Payout verification pending' : 'Refer me ↗'}</button></div>
        {payoutPending && !alreadyPaid && <p className="ref-note">Payment will be available after the employee’s payout account is verified.</p>}
        <section className="ref-jd"><h4>Job description</h4><p>{selected.description}</p></section>
        <a href={selected.job_url} target="_blank" rel="noreferrer">View the company’s original job post ↗</a>
        <div className="ref-secure-note"><span aria-hidden="true">▣</span><div><strong>{selected.sample_checkout_available ? 'Private contact, unlocked with a local sample' : 'Private contact, unlocked after payment'}</strong><p>{selected.sample_checkout_available ? 'Complete the sample checkout to test sharing contact details between approved participants. No money is charged and no earnings are created.' : 'The employee’s email and optional phone number are shared only with paid, approved applicants. Your contact details are shared with this employee too.'}</p></div></div>
      </article>}
    </div> : <div className="ref-empty"><span aria-hidden="true">↗</span><h3>{listings.length ? 'No jobs match your search' : 'New opportunities start with people'}</h3><p>{listings.length ? 'Try another job ID, role, company, or experience filter.' : 'Verified employees can add jobs at their company. Their job posts will appear here.'}</p><button className="ref-button ref-secondary" onClick={onGive}>Switch to giving referrals</button></div>}
  </>;
}

export { default as ReferralWallet } from './ReferralWallet';

export function EmployeeVerification({ profile, busy, onSubmit, onCheckStatus }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ company: profile?.company || '', company_email: profile?.company_email || '', evidence_url: profile?.employee_evidence_url || '', verification_note: profile?.employee_verification_note || '', consent: false });
  const update = (key) => (e) => setForm((current) => ({ ...current, [key]: e.target.value }));
  if (profile?.employee_status === 'approved') return <div className="ref-banner"><div><strong>Giving referrals is approved for {profile.company}.</strong><p>{profile.sample_account ? 'Your local sample account can receive sample requests. These create no earnings or bank payouts.' : 'You can post jobs. Set up your bank account in Wallet to receive paid requests and withdraw earnings.'}</p></div><span className="ref-badge ref-badge-approved">✓ Giving access approved</span></div>;
  if (profile?.employee_status === 'pending' && !editing) return <VerificationSubmitted busy={busy} onCheckStatus={onCheckStatus} onEdit={() => setEditing(true)} />;
  return <form className="ref-card ref-form" onSubmit={async (e) => { e.preventDefault(); if (await onSubmit(form)) setEditing(false); }}><div><p className="ref-eyebrow">One account. Both roles.</p><h3>Add giving referrals access</h3><p>Your approved applicant access stays active while your employment and payout account are reviewed.</p></div>{profile?.employee_status === 'pending' && <p className="ref-note">Employment verification is awaiting admin review.</p>}{profile?.employee_review_note && <p className="ref-note">Admin note: {profile.employee_review_note}</p>}<Field label="Company"><input required minLength={2} maxLength={120} value={form.company} onChange={update('company')} placeholder="e.g. Capco" /></Field><Field label="Work email"><input required type="email" maxLength={200} value={form.company_email} onChange={update('company_email')} /></Field><Field label="Employment evidence URL (private to admins)"><input required type="url" value={form.evidence_url} onChange={update('evidence_url')} /></Field><Field label="Employment verification details"><textarea required minLength={10} maxLength={1500} value={form.verification_note} onChange={update('verification_note')} /></Field><label className="ref-consent"><input type="checkbox" required checked={form.consent} onChange={(e) => setForm((current) => ({ ...current, consent: e.target.checked }))} />I agree to employment and payout account verification by an admin.</label><button className="ref-button" disabled={busy}>Submit giving access for approval</button>{profile?.employee_status === 'pending' && <button type="button" className="ref-button ref-secondary" disabled={busy} onClick={() => setEditing(false)}>Back to submission status</button>}</form>;
}
