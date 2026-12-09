import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import './ReferralsPanel.css';
import { EmployeeVerification, ReferralJobs, ReferralWallet, VerificationSubmitted } from './ReferralsWorkspaces';

const API = `${(import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')}/api/v1/referrals`;
const prices = { fresher: 2500, experienced: 5000 };
const money = (paise) => `₹${(paise / 100).toLocaleString('en-IN')}`;
const labels = { pending: 'Awaiting review', approved: 'Admin approved', rejected: 'Changes requested', awaiting_payment: 'Payment pending', paid: 'Ready to connect', contacted: 'In progress', referred: 'Referral submitted', refunded: 'Payment refunded' };
const emptyProfile = { role: 'applicant', experience: 'fresher', contact_email: '', contact_phone: '', profile_url: '', company: '', company_email: '', evidence_url: '', verification_note: '', consent: false };
const emptyListing = { title: '', job_id: '', location: '', eligibility: 'both', job_url: '', description: '' };
let checkoutPromise;

function loadCheckout() {
  if (window.Razorpay) return Promise.resolve();
  if (!checkoutPromise) {
    checkoutPromise = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.async = true;
      script.onload = () => window.Razorpay ? resolve() : reject(new Error('Checkout did not load. Please retry.'));
      script.onerror = () => { script.remove(); reject(new Error('Could not load checkout. Check your connection and retry.')); };
      document.body.appendChild(script);
    }).catch((error) => { checkoutPromise = null; throw error; });
  }
  return checkoutPromise;
}

function Badge({ status }) {
  return <span className={`ref-badge ref-badge-${status}`}>{labels[status] || status}</span>;
}

function EmptyState({ title, children, action }) {
  return <div className="ref-empty"><span aria-hidden="true">↗</span><h3>{title}</h3><p>{children}</p>{action}</div>;
}

function Field({ label, children }) {
  return <label className="ref-field"><span>{label}</span>{children}</label>;
}

export default function ReferralsPanel() {
  const { user, authorizedFetch } = useAuth();
  const [mode, setMode] = useState(() => localStorage.getItem(`referral-mode-${user?.id}`) === 'giving' ? 'giving' : 'looking');
  const [tab, setTab] = useState(() => mode === 'giving' ? 'employee' : 'browse');
  const switchMode = (nextMode) => { setMode(nextMode); setTab(nextMode === 'giving' ? 'employee' : 'browse'); setSelected(null); localStorage.setItem(`referral-mode-${user?.id}`, nextMode); };
  const [dashboard, setDashboard] = useState(null);
  const [listings, setListings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [profileForm, setProfileForm] = useState(emptyProfile);
  const [editingVerification, setEditingVerification] = useState(false);
  const [listingForm, setListingForm] = useState(emptyListing);
  const [selected, setSelected] = useState(null);
  const [walletSetupRequest, setWalletSetupRequest] = useState(0);
  const walletPanelRef = useRef(null);
  const checkoutRef = useRef(null);
  useEffect(() => {
    if (selected) {
      checkoutRef.current?.focus({ preventScroll: true });
      checkoutRef.current?.scrollIntoView({ block: 'center' });
    }
  }, [selected]);
  const [paymentConsent, setPaymentConsent] = useState(false);
  const [contacts, setContacts] = useState({});
  const [requestNotes, setRequestNotes] = useState({});
  const [proofs,setProofs]=useState({});
  const [confirmationNotes,setConfirmationNotes]=useState({});
  const profile = dashboard?.profile;
  const approved = profile?.status === 'approved';
  const canApply = approved;
  const canPost = approved && profile.employee_status === 'approved';
  const payout = dashboard?.payout_account;
  const legacyBank = profile?.linked_account_id && !profile.sample_account && !payout;
  const needsBankDetails = (!payout && !legacyBank) || payout?.provider_status === 'failed';
  const walletAction = needsBankDetails ? 'Set up wallet' : dashboard?.payout_ready ? 'Open wallet' : 'View wallet status';
  const walletStatus = payout?.provider_status === 'failed' ? 'Bank setup needs attention' : needsBankDetails ? 'Bank details not added' : dashboard?.payout_ready ? 'Bank account ready'
    : payout?.provider_status === 'setup_blocked' ? 'Administrator action required'
    : payout?.status === 'awaiting_admin' ? 'Awaiting bank approval' : payout?.status === 'rejected' ? 'Bank approval declined'
    : legacyBank ? 'Employment approval pending' : 'Bank verification in progress';
  const openWallet = () => { setTab('wallet'); setWalletSetupRequest((value) => value + 1); };
  useEffect(() => {
    if (tab !== 'wallet' || !walletSetupRequest) return;
    walletPanelRef.current?.focus({ preventScroll: true });
    walletPanelRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }, [tab, walletSetupRequest]);

  const api = useCallback(async (path, method = 'GET', body) => {
    const response = await authorizedFetch(`${API}${path}`, { method, ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg;
      throw new Error(detail || 'Could not complete this request. Please try again.');
    }
    return data;
  }, [authorizedFetch]);

  const refresh = useCallback(async () => {
    const [nextDashboard, nextListings] = await Promise.all([api('/dashboard'), api('/listings')]);
    setDashboard(nextDashboard);
    setListings(nextListings.listings || []);
    setSelected((current) => current ? (nextListings.listings || []).find((job) => job.id === current.id) || null : null);
    return nextDashboard;
  }, [api]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const data = await refresh();
        if (!cancelled) setProfileForm(data.profile ? { ...emptyProfile, ...data.profile, consent: true } : { ...emptyProfile, contact_email: user?.email || '' });
      } catch (error) {
        if (!cancelled) setNotice({ type: 'error', text: error.message });
      } finally { if (!cancelled) setLoading(false); }
    };
    load();
    return () => { cancelled = true; };
  }, [refresh, user?.email]);

  const run = async (work, message) => {
    setBusy(true); setNotice(null);
    try { await work(); await refresh(); if (message) setNotice({ type: 'success', text: message }); return true; }
    catch (error) { setNotice({ type: 'error', text: error.message }); return false; }
    finally { setBusy(false); }
  };

  const checkout = async (listing) => {
    setBusy(true); setNotice(null);
    try {
      if (listing.sample_checkout_available) {
        const result = await api('/sample-payments', 'POST', { listing_id: listing.id, consent: paymentConsent });
        await refresh(); setSelected(null); setTab('requests');
        setNotice({ type: 'success', text: result.message });
        const contact = await api(`/requests/${result.request_id}/contact`);
        setContacts((current) => ({ ...current, [result.request_id]: contact }));
        setBusy(false);
        return;
      }
      await loadCheckout();
      const order = await api('/orders', 'POST', { listing_id: listing.id });
      const razorpay = new window.Razorpay({
        key: order.key_id, order_id: order.order_id, amount: order.amount, currency: order.currency,
        name: 'AI Tech Hub Referrals', description: `${order.title} · referral contact`,
        prefill: { name: user?.name || '', email: user?.email || '' },
        theme: { color: '#416ee5' },
        modal: { ondismiss: () => { setBusy(false); setNotice({ type: 'info', text: 'Checkout closed. Your request is saved in My requests; retry or check payment there.' }); refresh().catch(() => {}); } },
        handler: async (payment) => {
          try {
            const result = await api('/verify', 'POST', { razorpay_order_id: payment.razorpay_order_id, razorpay_payment_id: payment.razorpay_payment_id, razorpay_signature: payment.razorpay_signature });
            await refresh(); setSelected(null); setTab('requests');
            setNotice({ type: result.captured ? 'success' : 'info', text: result.message });
            if (result.captured) {
              const contact = await api(`/requests/${result.request_id}/contact`);
              setContacts((current) => ({ ...current, [result.request_id]: contact }));
            }
          } catch (error) { setNotice({ type: 'error', text: `${error.message} Use Check payment in My requests to recover a completed payment.` }); setTab('requests'); await refresh().catch(() => {}); }
          finally { setBusy(false); }
        },
      });
      razorpay.on('payment.failed', () => { setBusy(false); setNotice({ type: 'error', text: 'Payment failed. Retry from My requests when you are ready.' }); refresh().catch(() => {}); });
      razorpay.open();
    } catch (error) { setBusy(false); setNotice({ type: 'error', text: error.message }); }
  };

  const requests = dashboard?.requests || [];
  const myRequests = requests.filter((item) => item.applicant_id === user?.id);
  const incoming = requests.filter((item) => item.employee_id === user?.id);
  const tabs = [...(mode === 'looking' ? [['browse', 'Find jobs'], ['requests', 'My requests']] : [['employee', 'My job posts'], ['incoming', 'Referral requests']]), ['wallet', 'Wallet'], ['verification', 'Verification']];

  const requestCard = (item, employee = false) => <article className="ref-card" key={item.id}>
    <div className="ref-row"><div><p className="ref-eyebrow">{item.company}</p><h3>{item.title}</h3><p>Job ID: {item.job_id || '—'} · {employee ? item.applicant_name : `Shared by ${item.employee_name}`}</p></div><Badge status={item.status} /></div>
    <div className="ref-request-meta"><span>{money(item.amount)} · {item.sample_payment ? 'Sample payment · no money charged' : item.payment_status === 'refunded' ? 'Payment refunded' : item.payment_status === 'captured' ? 'Payment confirmed' : 'Not paid yet'}</span><span>{new Date(item.created_at).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })}</span></div>
    {item.sample_payment && <p className="ref-note">This is a local sample connection. It creates no wallet earnings or bank payout.</p>}
    {item.note && <p className="ref-note">{item.note}</p>}
    {item.status==='referred'&&<div className="ref-note"><strong>Completion: {(item.completion_status||'submitted').replaceAll('_',' ')}</strong>{item.proof_url&&<p><a href={item.proof_url} target="_blank" rel="noopener noreferrer">View referral confirmation ↗</a></p>}{item.completion_note&&<p>{item.completion_note}</p>}</div>}
    {!employee&&item.status==='referred'&&item.completion_status==='submitted'&&<div className="ref-status-form"><Field label="Confirmation or dispute note"><textarea minLength={5} maxLength={1500} value={confirmationNotes[item.id]||''} onChange={e=>setConfirmationNotes(current=>({...current,[item.id]:e.target.value}))} placeholder="Confirm that you received the referral, or explain the issue."/></Field><div className="ref-actions"><button className="ref-button" disabled={busy||(confirmationNotes[item.id]||'').trim().length<5} onClick={()=>run(()=>api(`/requests/${item.id}/completion`,'POST',{decision:'confirm',note:confirmationNotes[item.id]}),'Referral completion confirmed.')}>Confirm referral received</button><button className="ref-button ref-secondary" disabled={busy||(confirmationNotes[item.id]||'').trim().length<5} onClick={()=>run(()=>api(`/requests/${item.id}/completion`,'POST',{decision:'dispute',note:confirmationNotes[item.id]}),'Dispute sent for admin review. Earnings remain on hold.')}>Raise an issue</button></div></div>}
    {item.status === 'refunded' ? <p className="ref-muted">This payment was refunded. Contact access has closed.</p> : item.status === 'awaiting_payment' ? <div className="ref-actions">
      <button className="ref-button ref-secondary" disabled={busy} onClick={() => run(async () => { const result = await api(`/requests/${item.id}/sync`, 'POST'); setNotice({ type: result.captured ? 'success' : 'info', text: result.message }); })}>Check payment</button>
      <button className="ref-button" disabled={busy} onClick={() => { const listing = listings.find((entry) => entry.id === item.listing_id); if (listing) { setSelected(listing); setPaymentConsent(false); setTab('browse'); } else setNotice({ type: 'info', text: 'This listing has closed. Check payment if you already completed checkout.' }); }}>Retry checkout</button>
    </div> : <div className="ref-actions"><button className="ref-button ref-secondary" disabled={busy} onClick={() => run(async () => { const contact = await api(`/requests/${item.id}/contact`); setContacts((current) => ({ ...current, [item.id]: contact })); })}>Contact {employee ? 'applicant' : 'employee'}</button></div>}
    {contacts[item.id] && ['paid', 'contacted', 'referred'].includes(item.status) && <div className="ref-contact"><strong>{contacts[item.id].name}</strong><a href={`mailto:${contacts[item.id].email}?subject=${encodeURIComponent(`Referral request: ${item.title} at ${item.company}`)}`}>{contacts[item.id].email} ↗</a><a href={contacts[item.id].profile_url} target="_blank" rel="noreferrer">View profile ↗</a>{contacts[item.id].phone && <a href={`tel:${contacts[item.id].phone.replace(/[^+\d]/g, '')}`}>{contacts[item.id].phone} ? Call</a>}<p>{item.sample_payment ? 'These details are private to the two participants in this local sample connection.' : 'These details are private to this paid referral connection.'}</p></div>}
    {employee && (['paid', 'contacted'].includes(item.status)||(item.status==='referred'&&item.completion_status==='rejected')) && <div className="ref-status-form">
      <Field label="Update for the applicant"><textarea maxLength={1500} placeholder="Add a progress update or referral confirmation." value={requestNotes[item.id] || ''} onChange={(e) => setRequestNotes((current) => ({ ...current, [item.id]: e.target.value }))} /></Field>
      <Field label="Referral confirmation URL or screenshot link"><input type="url" value={proofs[item.id]||''} onChange={e=>setProofs(current=>({...current,[item.id]:e.target.value}))} placeholder="https://…"/></Field>
      <div className="ref-actions"><button className="ref-button ref-secondary" disabled={busy||item.status==='referred'} onClick={() => run(() => api(`/requests/${item.id}`, 'PATCH', { status: 'contacted', note: requestNotes[item.id] || '' }), 'Progress updated.')}>Mark in progress</button><button className="ref-button" disabled={busy || (requestNotes[item.id] || '').trim().length < 5||!/^https?:\/\//i.test(proofs[item.id]||'')} onClick={() => run(() => api(`/requests/${item.id}`, 'PATCH', { status: 'referred', note: requestNotes[item.id],proof_url:proofs[item.id] }), 'Referral proof submitted. Awaiting applicant confirmation.')}>Submit referral proof</button></div>
    </div>}
  </article>;

  return <section className="referrals-panel" aria-label="Referrals dashboard" aria-busy={loading || busy}>
    <div className="ref-mode-switch" role="group" aria-label="Choose your referral role">
      <button type="button" aria-pressed={mode === 'looking'} onClick={() => switchMode('looking')}><span className="ref-mode-icon" aria-hidden="true">↗</span><span><strong>Looking for a referral</strong><small>Find a job and connect with an employee</small></span><span className="ref-mode-check" aria-hidden="true">{mode === 'looking' ? '✓' : '→'}</span></button>
      <button type="button" aria-pressed={mode === 'giving'} onClick={() => switchMode('giving')}><span className="ref-mode-icon" aria-hidden="true">＋</span><span><strong>Giving referrals</strong><small>Post jobs, refer applicants, and earn</small></span><span className="ref-mode-check" aria-hidden="true">{mode === 'giving' ? '✓' : '→'}</span></button>
    </div>
    <div className="ref-hero ref-market-hero"><div><p className="ref-eyebrow">{mode === 'looking' ? 'Your next opportunity starts here' : 'Help someone take their next step'}</p><h2>{mode === 'looking' ? 'Find the job. Meet the referrer.' : 'Share a job. Make a referral.'}</h2><p>{mode === 'looking' ? 'Browse job names, IDs, and descriptions. Request a referral, pay securely, and unlock private contact details.' : 'Manage your job posts and applicant requests. Completed referrals earn fees in your wallet, ready for withdrawal.'}</p></div><div className="ref-market-price"><span>Per referral connection</span><div><strong>₹25 <small>Fresher</small></strong><strong>₹50 <small>Experienced</small></strong></div><p>One account can look for and give referrals.</p></div></div>
    <div className="ref-stats"><div><strong>{loading ? '…' : listings.length}</strong><span>Open opportunities</span></div><div><strong>{loading ? '…' : myRequests.length}</strong><span>Your requests</span></div><button type="button" className="ref-wallet-shortcut" disabled={loading || busy || !dashboard} aria-controls="ref-panel-wallet" onClick={openWallet}><strong>{loading ? '...' : money(dashboard?.wallet?.available || 0)}</strong><span>Wallet available</span>{!loading && <><span className="ref-wallet-card-status">{walletStatus}</span><span className="ref-wallet-card-action">{walletAction} <span aria-hidden="true">&rarr;</span></span></>}</button><div><strong className="ref-stat-status">{loading ? '…' : labels[profile?.status] || 'Get verified'}</strong><span>Your verification</span></div></div>
    <div className="ref-tabs" role="tablist" aria-label="Referral sections">{tabs.map(([id, label]) => <button key={id} id={`ref-tab-${id}`} type="button" role="tab" aria-selected={tab === id} aria-controls={`ref-panel-${id}`} onClick={() => setTab(id)}>{label}</button>)}</div>
    {notice && <div className={`ref-notice ref-notice-${notice.type}`} role={notice.type === 'error' ? 'alert' : 'status'}>{notice.text}<button aria-label="Dismiss notification" type="button" onClick={() => setNotice(null)}>×</button></div>}
    {loading ? <div className="ref-empty" role="status">Loading your referral dashboard…</div> : !dashboard ? <EmptyState title="Could not load referrals" action={<button className="ref-button" disabled={busy} onClick={() => run(refresh)}>Try again</button>}>Check that the backend is running and retry.</EmptyState> : <div ref={tab === 'wallet' ? walletPanelRef : null} tabIndex={-1} className="ref-workspace-panel" role="tabpanel" id={`ref-panel-${tab}`} aria-labelledby={`ref-tab-${tab}`}>
      {tab === 'browse' && <>
        {selected && <div className="ref-checkout" ref={checkoutRef} tabIndex={-1}><div className="ref-row"><div><p className="ref-eyebrow">{selected.sample_checkout_available ? 'Local sample checkout' : 'Secure referral checkout'}</p><h3>{selected.title} · {selected.company}</h3><p>Job ID: {selected.job_id || '—'}</p></div><button className="ref-button ref-secondary" disabled={busy} onClick={() => setSelected(null)}>Cancel</button></div><p>{selected.sample_checkout_available ? <>Sample amount: <strong>{money(prices[profile?.experience] || 2500)}</strong>. No money will be charged. Complete the sample to unlock {selected.employee_name}’s contact details for local testing.</> : <>Final price: <strong>{money(prices[profile?.experience] || 2500)}</strong>. Payment unlocks {selected.employee_name}’s private contact details for this job.</>}</p>{selected.sample_checkout_available && <p className="ref-note">Sample payments create no wallet earnings or bank payouts.</p>}<label className="ref-consent"><input type="checkbox" checked={paymentConsent} onChange={(e) => setPaymentConsent(e.target.checked)} />{selected.sample_checkout_available ? 'I agree to share my contact details with this employee for this local sample connection.' : 'I agree to share my contact details with this employee after payment. The fee covers a referral connection; it does not guarantee an interview or job.'}</label><button className="ref-button" disabled={busy || !paymentConsent || !canApply} onClick={() => checkout(selected)}>{busy ? 'Processing…' : selected.sample_checkout_available ? 'Complete sample payment & unlock contact' : `Pay ${money(prices[profile?.experience] || 2500)} & unlock contact`}</button></div>}
        <ReferralJobs listings={listings} profile={profile} userId={user?.id} busy={busy} requests={myRequests} onRefer={(job) => { setSelected(job); setPaymentConsent(false); }} onVerify={() => setTab('verification')} onRequests={() => setTab('requests')} onGive={() => switchMode('giving')} onRefresh={() => run(refresh)} />
      </>}
      {tab === 'wallet' && <ReferralWallet setupRequest={walletSetupRequest} wallet={dashboard.wallet} sampleWallet={dashboard.sample_wallet} profile={profile} payoutAccount={dashboard.payout_account} payoutReady={dashboard.payout_ready} onPayoutSubmit={(body) => run(async () => { const result = await api('/payout-account', 'POST', body); setNotice({ type: 'info', text: result.message }); })} onPayoutSync={() => run(async () => { const result = await api('/payout-account/sync', 'POST'); setNotice({ type: 'info', text: result.message }); })} busy={busy} approvedEmployee={canPost} onVerify={() => { setMode('giving'); setTab('verification'); }} onSync={() => run(async () => { const result = await api('/wallet/sync', 'POST'); setNotice({ type: result.warnings?.length ? 'info' : 'success', text: result.warnings?.join(' ') || 'Wallet balance refreshed.' }); })} onWithdraw={(amount) => run(async () => { const result = await api('/wallet/withdraw', 'POST', { consent: true, expected_amount:amount }); setNotice({ type: 'info', text: result.message }); })} onSampleWithdraw={(amount) => run(async () => { const result = await api('/wallet/sample/withdraw','POST',{consent:true,expected_amount:amount}); setNotice({type:'info',text:result.message}); })} onSampleAdvance={(id,action) => run(async () => { const result=await api(`/wallet/sample/withdrawals/${id}`,'POST',{action}); setNotice({type:'info',text:result.message}); })} onRetry={(id) => run(async () => { const result = await api(`/wallet/withdrawals/${id}/retry`, 'POST', { consent: true }); setNotice({ type: 'info', text: result.message }); })} />}
      {tab === 'incoming' && <><div className="ref-section-heading"><div><h3>Applicant referral requests</h3><p>Contact approved applicants after payment and mark completed referrals as submitted to unlock your earnings.</p></div><button className="ref-button ref-secondary" disabled={busy} onClick={() => run(refresh)}>Refresh</button></div>{incoming.length ? <div className="ref-stack">{incoming.map((item) => requestCard(item, true))}</div> : <EmptyState title="No paid referral requests yet">Post jobs in Giving mode to receive applicant requests.</EmptyState>}</>}
      {tab === 'requests' && <><div className="ref-section-heading"><div><h3>Your referral requests</h3><p>Check payment, contact employees, and follow referral progress.</p></div><button className="ref-button ref-secondary" disabled={busy} onClick={() => run(refresh)}>Refresh</button></div>{myRequests.length ? <div className="ref-stack">{myRequests.map((item) => requestCard(item))}</div> : <EmptyState title="No referral requests yet" action={<button className="ref-button" onClick={() => setTab('browse')}>Explore opportunities</button>}>Find a role that fits you and request a connection with the employee.</EmptyState>}</>}
      {tab === 'employee' && <>
        {!canPost ? <EmptyState title="Open a door for someone" action={<button className="ref-button" onClick={() => { setProfileForm((current) => ({ ...current, role: 'both' })); setTab('verification'); }}>Verify as an employee</button>}>Get employment approval to publish jobs. Add bank details in Wallet to enable paid referral requests.</EmptyState> : <>
          <div className="ref-banner"><div><strong>Referring for {profile.company}</strong><p>{profile.sample_account ? 'Local sample connections create no earnings or bank payouts. You can test contact sharing and referral progress.' : 'Post jobs after employment approval. To receive paid requests, add and verify your bank details in Wallet.'}</p></div><Badge status="approved" /></div>
          <div className="ref-employee-layout"><form className="ref-card ref-form" onSubmit={(event) => { event.preventDefault(); run(async () => { await api('/listings', 'POST', listingForm); setListingForm(emptyListing); }, 'Opportunity published.'); }}><h3>Post an opportunity</h3><p>Share an open role at {profile.company} that you can refer for.</p><Field label="Job title"><input required minLength={3} maxLength={160} value={listingForm.title} onChange={(e) => setListingForm((current) => ({ ...current, title: e.target.value }))} placeholder="e.g. Software Engineer" /></Field><Field label="Job ID"><input required minLength={1} maxLength={100} value={listingForm.job_id} onChange={(e) => setListingForm((current) => ({ ...current, job_id: e.target.value }))} placeholder="e.g. CAP-2026-1042" /></Field><Field label="Location"><input required minLength={2} maxLength={160} value={listingForm.location} onChange={(e) => setListingForm((current) => ({ ...current, location: e.target.value }))} placeholder="e.g. Bengaluru · Hybrid" /></Field><Field label="Who can apply?"><select value={listingForm.eligibility} onChange={(e) => setListingForm((current) => ({ ...current, eligibility: e.target.value }))}><option value="both">Freshers & experienced</option><option value="fresher">Freshers</option><option value="experienced">Experienced</option></select></Field><Field label="Original job link"><input type="url" required maxLength={2000} value={listingForm.job_url} onChange={(e) => setListingForm((current) => ({ ...current, job_url: e.target.value }))} placeholder="https://company.com/careers/…" /></Field><Field label="Job description (JD)"><textarea required minLength={20} maxLength={5000} value={listingForm.description} onChange={(e) => setListingForm((current) => ({ ...current, description: e.target.value }))} placeholder="Skills, experience, job ID, and what applicants should know." /></Field><button className="ref-button" disabled={busy}>Publish opportunity</button></form>
            <div className="ref-stack"><div className="ref-section-heading"><div><h3>Your opportunities</h3><p>Close listings when the role is filled.</p></div></div>{dashboard.my_listings.length ? dashboard.my_listings.map((item) => <article className="ref-card" key={item.id}><div className="ref-row"><div><h3>{item.title}</h3><p>{item.location} · {item.active ? 'Open' : 'Closed'}</p></div><button className="ref-button ref-secondary" disabled={busy} onClick={() => run(() => api(`/listings/${item.id}`, 'PATCH', { active: !item.active }), 'Listing updated.')}>{item.active ? 'Close' : 'Reopen'}</button></div></article>) : <EmptyState title="No roles posted yet">Publish your first opportunity using the form.</EmptyState>}</div>
          </div>
        </>}
      </>}
      {tab === 'verification' && <><div className="ref-verification-layout"><div className="ref-card ref-guide"><p className="ref-eyebrow">Trust comes first</p><h3>Real people. Reviewed profiles.</h3><ol><li><strong>Tell us who you are</strong><p>Submit your profile, contact email, and evidence for an admin to review.</p></li><li><strong>Get admin approval</strong><p>Applicants are reviewed for identity and experience. Employees need employment approval to post jobs. Add bank details separately in Wallet to receive payments.</p></li><li><strong>Make the connection</strong><p>Approved applicants pay ₹25 or ₹50 for a specific role, then both parties can access each other’s contact details.</p></li></ol><p>Share evidence that the admin can access. Use a resume or professional profile for applicants, and employment evidence for employees. Avoid including passwords or bank details.</p></div>
        {profile?.status === 'pending' && !editingVerification ? <VerificationSubmitted busy={busy} onCheckStatus={() => run(refresh)} onEdit={() => setEditingVerification(true)} /> : <form className="ref-card ref-form" onSubmit={(event) => { event.preventDefault(); const body = Object.fromEntries(Object.keys(emptyProfile).map((key) => [key, profileForm[key]])); run(async () => { const saved = await api('/profile', 'PUT', body); setDashboard(saved); setEditingVerification(false); }); }}><div className="ref-row"><h3>{approved ? 'Your approved profile' : 'Submit for verification'}</h3>{profile && <Badge status={profile.status} />}</div>{profile?.review_note && <p className="ref-note">Admin note: {profile.review_note}</p>}<fieldset disabled={busy || approved}>
          <Field label="I want to"><select value={profileForm.role} onChange={(e) => setProfileForm((current) => ({ ...current, role: e.target.value }))}><option value="applicant">Request referrals</option><option value="employee">Give referrals (includes looking access)</option><option value="both">Look for and give referrals</option></select></Field><Field label="Experience level"><select value={profileForm.experience} onChange={(e) => setProfileForm((current) => ({ ...current, experience: e.target.value }))}><option value="fresher">Fresher · ₹25 per request</option><option value="experienced">Experienced · ₹50 per request</option></select></Field>
          <Field label="Contact email"><input type="email" required maxLength={200} value={profileForm.contact_email} onChange={(e) => setProfileForm((current) => ({ ...current, contact_email: e.target.value }))} /></Field><Field label="Contact phone (optional, private until payment)"><input type="tel" maxLength={24} pattern={"\\+?[0-9][0-9 \\(\\)\\-]{7,23}"} value={profileForm.contact_phone} onChange={(e) => setProfileForm((current) => ({ ...current, contact_phone: e.target.value }))} placeholder="+91 98765 43210" /></Field><Field label="Professional profile URL"><input type="url" required value={profileForm.profile_url} onChange={(e) => setProfileForm((current) => ({ ...current, profile_url: e.target.value }))} placeholder="https://linkedin.com/in/…" /></Field>
          {['employee', 'both'].includes(profileForm.role) && <><Field label="Company"><input required maxLength={120} value={profileForm.company} onChange={(e) => setProfileForm((current) => ({ ...current, company: e.target.value }))} placeholder="e.g. Capco" /></Field><Field label="Work email"><input type="email" required maxLength={200} value={profileForm.company_email} onChange={(e) => setProfileForm((current) => ({ ...current, company_email: e.target.value }))} placeholder="you@company.com" /></Field></>}
          <Field label="Verification evidence URL (visible only to admins)"><input type="url" required value={profileForm.evidence_url} onChange={(e) => setProfileForm((current) => ({ ...current, evidence_url: e.target.value }))} placeholder="Link to your resume or employment evidence" /></Field><Field label="Verification details"><textarea required minLength={10} maxLength={1500} value={profileForm.verification_note} onChange={(e) => setProfileForm((current) => ({ ...current, verification_note: e.target.value }))} placeholder="Explain your experience and the evidence provided." /></Field><label className="ref-consent"><input type="checkbox" required checked={profileForm.consent} onChange={(e) => setProfileForm((current) => ({ ...current, consent: e.target.checked }))} />I agree to admin review of this information and sharing my contact email and optional phone with the other party after a confirmed referral payment.</label>
        </fieldset>{approved ? <p className="ref-muted">Verified details are locked. Contact an administrator if they need to change.</p> : <button className="ref-button" disabled={busy}>{busy ? 'Submitting…' : profile ? 'Resubmit for review' : 'Submit for admin approval'}</button>}{profile?.status === 'pending' && <button className="ref-button ref-secondary" type="button" disabled={busy} onClick={() => setEditingVerification(false)}>Back to submission status</button>}</form>}
      </div>{approved && mode === 'giving' && <div className="ref-add-employee"><EmployeeVerification profile={profile} busy={busy} onCheckStatus={() => run(refresh)} onSubmit={(body) => run(() => api('/employee-profile', 'POST', body))} /></div>}</>}
    </div>}
  </section>;
}
