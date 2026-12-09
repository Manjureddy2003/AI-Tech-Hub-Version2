import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '../api';
import './AdminDashboard.css';

const SESSION_KEY = 'ai-tech-hub-admin-session';
const API = `${API_BASE_URL}/api/v1/admin`;
const pageSize = 25;
const sections = [
  ['overview', 'Overview', 'grid'], ['users', 'Users', 'users'],
  ['profiles', 'Verifications', 'check'], ['listings', 'Job listings', 'briefcase'],
  ['completions','Referral completion','check'],
  ['requests', 'Referral requests', 'link'], ['payments', 'Payments', 'card'],
  ['withdrawals', 'Withdrawals', 'card'], ['activity', 'Activity & audit', 'activity'],
];
const descriptions = {
  overview: 'A clear view of your community and the work waiting for you.',
  users: 'Review account history and manage who can access AI Tech Hub.',
  profiles: 'Check identity and evidence before approving referral access.',
  listings: 'Review opportunities posted by employees and pause listings when needed.',
  requests: 'Follow each referral from payment to submission.',
  payments: 'View product orders and their recorded payment status.',
  withdrawals: 'Monitor referral earnings released for bank settlement.',
  activity: 'Follow user actions and review administrator decisions.',
  completions:'Review referral evidence and resolve disputes before earnings become withdrawable.',
};
const filters = {
  users: ['active', 'blocked'], profiles: ['pending', 'approved', 'rejected'], listings: ['active', 'paused'],
  requests: ['awaiting_payment', 'paid', 'contacted', 'referred', 'refunded'],
  payments: ['created', 'authorized', 'captured', 'paid'],
  withdrawals: ['processing', 'released', 'settled', 'failed'], activity: ['user', 'admin'],
  completions:['submitted','disputed','confirmed','rejected'],
};
const label = (value) => (value || 'Not submitted').replaceAll('_', ' ');
const money = (value) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format((value || 0) / 100);
const date = (value) => value ? new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—';

function Icon({ name }) {
  const paths = {
    grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M20 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',
    check: 'M12 3 3 7v5c0 5 9 9 9 9s9-4 9-9V7z M8 12l3 3 5-6',
    briefcase: 'M3 7h18v14H3z M8 7V3h8v4 M3 12h18 M10 12v3h4v-3',
    link: 'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2 M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2',
    card: 'M2 4h20v16H2z M2 9h20 M6 15h4',
    activity: 'M3 12h4l3-8 4 16 3-8h4',
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name] || paths.check} /></svg>;
}

function Badge({ value }) { return <span className={`admin-badge admin-badge-${value || 'none'}`}>{label(value)}</span>; }
function Empty({ children = 'No records match your filters.' }) { return <div className="admin-empty"><Icon name="check" /><h3>All clear here</h3><p>{children}</p></div>; }
function ExternalLink({ href, children }) {
  if (!/^https?:\/\//i.test(href || '')) return null;
  return <a href={href} target="_blank" rel="noopener noreferrer">{children} ↗</a>;
}

function Dialog({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = ref.current;
    const focusable = () => [...dialog.querySelectorAll('button, input, textarea, a[href], select, [tabindex="0"]')].filter((element) => !element.disabled);
    focusable()[0]?.focus();
    const keydown = (event) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'Tab') {
        const items = focusable();
        if (!items.length) return;
        const first = items[0], last = items.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    dialog.addEventListener('keydown', keydown);
    return () => { dialog.removeEventListener('keydown', keydown); document.body.style.overflow = previousOverflow; previous?.focus(); };
  }, [onClose]);
  return <div className="admin-dialog-backdrop" onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}><section ref={ref} role="dialog" aria-modal="true" aria-labelledby="admin-dialog-title" className="admin-dialog"><div className="admin-dialog-heading"><h2 id="admin-dialog-title">{title}</h2><button type="button" className="admin-icon-button" aria-label="Close dialog" onClick={onClose}>×</button></div>{children}</section></div>;
}

function ProfileReview({ profile, busy, onReview, onUser, onPayoutSync, onPayoutReview }) {
  const [note, setNote] = useState('');
  const [bankNote, setBankNote] = useState('');
  const employee = profile.employee_status !== 'not_submitted';
  const payout = profile.payout_account;
  const employmentApproved = profile.status === 'approved' && profile.employee_status === 'approved';
  const reviewable = (profile.status !== 'approved' || (employee && !employmentApproved)) && !profile.blocked_at;
  const canApproveBank = employmentApproved && payout?.provider_status === 'verified' && payout.review_status !== 'approved';
  const canRetryBank = payout && (payout.can_retry ?? payout.provider_status !== 'failed');
  const retryBankSetup = payout && !payout.provider_account_id && ['setup_blocked', 'needs_attention'].includes(payout.provider_status);
  return <article className="admin-review-card">
    <div className="admin-review-heading"><div className="admin-avatar">{profile.name.slice(0, 1).toUpperCase()}</div><div><h3>{profile.name}</h3><p>{profile.account_email}</p></div><Badge value={profile.blocked_at ? 'blocked' : employee ? profile.employee_status : profile.status} /></div>
    <h4>{employee ? '1. Employment approval' : 'Applicant identity'}</h4>
    <div className="admin-review-facts"><div><span>Reviewing</span><strong>{employee ? 'Employment evidence' : 'Applicant identity'}</strong></div><div><span>Experience</span><strong>{label(profile.experience)}</strong></div><div><span>Contact</span><strong>{profile.contact_email}</strong>{profile.contact_phone && <small>{profile.contact_phone}</small>}</div>{employee && <div><span>Company</span><strong>{profile.company}</strong><small>{profile.company_email}</small></div>}</div>
    <p className="admin-evidence-note">{employee ? profile.employee_verification_note || profile.verification_note : profile.verification_note}</p>
    <div className="admin-inline-actions"><ExternalLink href={profile.profile_url}>Professional profile</ExternalLink><ExternalLink href={employee ? profile.employee_evidence_url || profile.evidence_url : profile.evidence_url}>Verification evidence</ExternalLink><button type="button" className="admin-text-button" onClick={() => onUser(profile.user_id)}>Account history</button></div>
    {(employee ? profile.employee_review_note : profile.review_note) && <p className="admin-review-note">Previous decision: {employee ? profile.employee_review_note : profile.review_note}</p>}
    {profile.blocked_at && <p className="admin-review-note">This account is blocked. Unblock it before reviewing access.</p>}
    {reviewable && <form className="admin-employment-review" onSubmit={async (event) => { event.preventDefault(); if (await onReview(profile.user_id, { status: 'approved', note: note.trim() })) setNote(''); }}>
      {employee && <p>Approve employment using the evidence above. Bank details are collected separately in the employee's Wallet.</p>}
      <label>Review note<textarea required minLength={5} maxLength={1500} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Record what you verified or explain your decision." /></label>
      <div className="admin-inline-actions"><button className="admin-button" disabled={busy || note.trim().length < 5}>Approve {employee ? 'employment' : 'profile'}</button><button type="button" className="admin-button admin-danger" disabled={busy || note.trim().length < 5} onClick={() => onReview(profile.user_id, { status: 'rejected', note: note.trim() })}>Reject {employee ? 'employment' : 'profile'}</button></div>
    </form>}
    {employee && <section className="admin-bank-section" aria-label="Bank approval"><h4>2. Bank account approval</h4>
      {payout ? <>
        <div className="admin-review-facts"><div><span>Account holder</span><strong>{payout.holder_name}</strong></div><div><span>Bank account</span><strong>•••• {payout.bank_last4}</strong><small>{payout.ifsc}</small></div><div><span>Bank status</span><strong>{payout.provider_status === 'verified' ? 'Bank verified' : payout.provider_status === 'setup_blocked' ? 'Setup blocked by configuration' : label(payout.status)}</strong><small>{payout.review_status === 'approved' ? 'Admin approved' : payout.review_status === 'rejected' ? 'Admin approval declined' : payout.provider_status === 'verified' ? 'Admin approval required' : 'Bank verification required before approval'}</small></div></div>
        <p className="admin-review-note">{payout.note}</p>{payout.review_note && <p>Bank review note: {payout.review_note}</p>}
        {!profile.blocked_at && <>{canRetryBank && <button type="button" className="admin-button admin-secondary" disabled={busy} onClick={() => onPayoutSync(profile.user_id)}>{retryBankSetup ? 'Retry saved setup' : 'Check bank status'}</button>}
          {payout.provider_status === 'setup_blocked' && <p>Resolve the Razorpay configuration described above, then retry the saved setup. Bank approval becomes available after successful verification.</p>}
          {payout.provider_status === 'failed' && <p>This attempt cannot be refreshed because its saved bank/PAN details were removed. Resolve the issue above, then ask the employee to open Referrals → Wallet → Correct bank details and submit again.</p>}
          {!employmentApproved && <p>Approve employment first. Bank verification does not block employment approval.</p>}
          <form className="admin-bank-review" onSubmit={(event) => { event.preventDefault(); onPayoutReview(profile.user_id, { status: 'approved', note: bankNote.trim() }); }}>
            <label>Bank review note<textarea required minLength={5} maxLength={1500} value={bankNote} onChange={(event) => setBankNote(event.target.value)} placeholder="Confirm the account holder or explain why approval was declined." /></label>
            <div className="admin-inline-actions"><button className="admin-button" disabled={busy || !canApproveBank || bankNote.trim().length < 5}>{payout.review_status === 'approved' ? 'Bank account approved' : 'Approve bank account'}</button><button type="button" className="admin-button admin-danger" disabled={busy || bankNote.trim().length < 5 || payout.review_status === 'rejected'} onClick={() => onPayoutReview(profile.user_id, { status: 'rejected', note: bankNote.trim() })}>Decline bank approval</button></div>
          </form></>}
      </> : <p>{profile.linked_account_id && !profile.sample_account ? 'A bank account is already linked.' : 'Bank details have not been added yet. Ask the employee to open Referrals → Wallet → Add bank details. The account is created automatically; there is no account ID to enter here.'}</p>}
    </section>}
  </article>;
}

function ActivityTable({ items }) {
  return <div className="admin-table-scroll"><table><thead><tr><th>Person</th><th>Action</th><th>Details</th><th>Time</th></tr></thead><tbody>{items.map((item) => <tr key={item.id}><td><strong>{item.user_name || 'Account'}</strong><small>{item.user_email}</small>{item.actor_role === 'admin' && <Badge value="admin" />}</td><td><strong>{label(item.action)}</strong><small>{item.method} {item.status_code}</small></td><td><span className="admin-path">{item.path}</span>{item.note && <small>{item.note}</small>}</td><td>{date(item.created_at)}</td></tr>)}</tbody></table></div>;
}

function CompletionReview({item,busy,onDecision}){
  const [note,setNote]=useState('');
  return <article className="admin-review-card"><div className="admin-review-heading"><div><h3>{item.title} · {item.company}</h3><p>{item.employee_name} → {item.applicant_name} · Request #{item.id}</p></div><Badge value={item.completion_status}/></div><p className="admin-evidence-note">{item.note}</p><ExternalLink href={item.proof_url}>Referral evidence</ExternalLink>{item.completion_note&&<p className="admin-review-note">{item.completion_note}</p>}<p>{money(item.amount)} · {item.payout_mode==='sample'?'Sample earning':`Earning: ${label(item.earning_state)}`}</p>{['submitted','disputed','rejected'].includes(item.completion_status)&&<form onSubmit={e=>{e.preventDefault();onDecision(item.id,'confirm',note);}}><label>Review decision<textarea required minLength={5} maxLength={1500} value={note} onChange={e=>setNote(e.target.value)} placeholder="Explain the evidence checked or the dispute resolution."/></label><div className="admin-inline-actions"><button className="admin-button" disabled={busy||note.trim().length<5}>Confirm completion</button><button type="button" className="admin-button admin-danger" disabled={busy||note.trim().length<5} onClick={()=>onDecision(item.id,'reject',note)}>Reject evidence</button></div></form>}</article>;
}

function UserDetail({ detail }) {
  const { user, profile, wallet } = detail;
  return <div className="admin-user-detail"><p>{user.email} · Joined {date(user.created_at)}</p><Badge value={user.blocked_at ? 'blocked' : 'active'} />{user.block_reason && <p className="admin-review-note">Block reason: {user.block_reason}</p>}
    <div className="admin-detail-stats"><div><span>Available earnings</span><strong>{money(wallet.available)}</strong></div><div><span>Pending earnings</span><strong>{money(wallet.pending)}</strong></div><div><span>Withdrawn</span><strong>{money(wallet.withdrawn)}</strong></div></div>
    {profile && <section><h3>Referral profile</h3><div className="admin-inline-actions"><Badge value={profile.status} /><span>{label(profile.experience)} · {label(profile.role)}</span><ExternalLink href={profile.profile_url}>Profile</ExternalLink><ExternalLink href={profile.evidence_url}>Evidence</ExternalLink></div><p>{profile.verification_note}</p><p>{profile.contact_email}{profile.contact_phone ? ` · ${profile.contact_phone}` : ''}</p>{profile.company && <p>{profile.company} · {profile.company_email} · Employee access: {label(profile.employee_status)}</p>}</section>}
    <section><h3>Recent referral requests</h3>{detail.requests.length ? <ul className="admin-detail-list">{detail.requests.map((item) => <li key={item.id}><strong>{item.title} · {item.company}</strong><span>{money(item.amount)} · {item.payout_mode === 'sample' ? 'Sample · no money charged · ' : ''}{label(item.status)} · {date(item.created_at)}</span></li>)}</ul> : <p>No referral requests yet.</p>}</section>
    <section><h3>Recent job listings</h3>{detail.listings.length ? <ul className="admin-detail-list">{detail.listings.map((item) => <li key={item.id}><strong>{item.title} · {item.job_id}</strong><span>{item.active ? 'Active' : 'Paused'} · {date(item.created_at)}</span><ExternalLink href={item.job_url}>Original job</ExternalLink><p>{item.description}</p></li>)}</ul> : <p>No listings yet.</p>}</section>
    <section><h3>Recent product orders</h3>{detail.payments.length ? <ul className="admin-detail-list">{detail.payments.map((item) => <li key={item.razorpay_order_id}><strong>{item.razorpay_order_id}</strong><span>{money(item.amount)} · {label(item.status)}</span></li>)}</ul> : <p>No product orders yet.</p>}</section>
    <section><h3>Recent withdrawals</h3>{wallet.withdrawals.length ? <ul className="admin-detail-list">{wallet.withdrawals.slice(0, 50).map((item) => <li key={item.id}><strong>{money(item.amount)} · {label(item.status)}</strong><span>{date(item.created_at)} · {item.note}</span></li>)}</ul> : <p>No withdrawals yet.</p>}</section>
    <section><h3>Recent activity</h3>{detail.activity.length ? <ActivityTable items={detail.activity.map((item) => ({ ...item, user_name: user.name }))} /> : <p>No recorded activity yet.</p>}</section>
    <p className="admin-muted">History shows up to 50 recent records per section. Activity recording starts when the admin feature is enabled.</p>
  </div>;
}

export default function AdminDashboard() {
  const [token, setToken] = useState(() => sessionStorage.getItem(SESSION_KEY) || '');
  const [admin, setAdmin] = useState(null);
  const [checking, setChecking] = useState(Boolean(token));
  const [login, setLogin] = useState({ email: '', password: '' });
  const [section, setSection] = useState('overview');
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [revision, setRevision] = useState(0);
  const [detail, setDetail] = useState(null);
  const [blockTarget, setBlockTarget] = useState(null);
  const [reason, setReason] = useState('');
  const [mobileMenu, setMobileMenu] = useState(false);
  const clearSession = useCallback(() => { sessionStorage.removeItem(SESSION_KEY); setToken(''); setAdmin(null); setDetail(null); setBlockTarget(null); setData(null); setOverview(null); }, []);
  const closeDetail = useCallback(() => setDetail(null), []);
  const closeBlock = useCallback(() => setBlockTarget(null), []);

  const request = useCallback(async (path, options = {}) => {
    const response = await fetch(`${API}${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(options.headers || {}) } });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 && path !== '/login') clearSession();
      throw new Error(typeof result.detail === 'string' ? result.detail : result.detail?.[0]?.msg || 'Could not complete the request. Try again.');
    }
    return result;
  }, [token, clearSession]);

  useEffect(() => {
    if (!token) { setChecking(false); return; }
    let cancelled = false;
    setChecking(true);
    request('/me').then((user) => { if (!cancelled) setAdmin(user); }).catch((error) => { if (!cancelled) { clearSession(); setNotice({ error: true, text: error.message }); } }).finally(() => { if (!cancelled) setChecking(false); });
    return () => { cancelled = true; };
  }, [token, request, clearSession]);

  useEffect(() => {
    if (!admin) return;
    const controller = new AbortController();
    setLoading(true);
    setData(null);
    const timer = setTimeout(async () => {
      const params = new URLSearchParams({ q: query, status, limit: String(section === 'overview' ? 8 : pageSize), offset: String(offset) });
      const path = section === 'overview' ? '/records/activity?limit=8' : `/${['users', 'profiles'].includes(section) ? section : `records/${section}`}?${params}`;
      try {
        const [summary, records] = await Promise.all([request('/overview', { signal: controller.signal }), request(path, { signal: controller.signal })]);
        if (!controller.signal.aborted) { setOverview(summary); setData(records); }
      } catch (error) { if (!controller.signal.aborted) setNotice({ error: true, text: error.message }); }
      finally { if (!controller.signal.aborted) setLoading(false); }
    }, query ? 250 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [admin, section, query, status, offset, revision, request]);

  const navigate = (next) => {
    setMobileMenu(false);
    if (next === section) return;
    setData(null); setLoading(true); setSection(next); setQuery(''); setStatus(''); setOffset(0);
  };
  const mutate = async (path, body,method='PATCH') => {
    setBusy(true); setNotice(null);
    try { const result = await request(path, { method, body: JSON.stringify(body) }); setNotice({ text: result.message }); setRevision((value) => value + 1); return true; }
    catch (error) { setNotice({ error: true, text: error.message }); return false; }
    finally { setBusy(false); }
  };
  const inspectUser = async (id) => {
    setBusy(true);
    try { setDetail(await request(`/users/${id}`)); }
    catch (error) { setNotice({ error: true, text: error.message }); }
    finally { setBusy(false); }
  };
  const items = data?.items || [];
  const total = data?.total || 0;
  const title = sections.find(([id]) => id === section)?.[1];

  if (checking) return <main className="admin-shell admin-login-shell"><div className="admin-loading" role="status">Checking admin session…</div></main>;
  if (!admin) return <main className="admin-shell admin-login-shell">
    <div className="admin-login-brand"><span className="admin-brand-icon"><Icon name="check" /></span><span>AI Tech Hub <small>Administration</small></span></div>
    <section className="admin-login-card"><div className="admin-login-emblem"><Icon name="check" /></div><p className="admin-eyebrow">ADMINISTRATOR ACCESS</p><h1>Your community.<br />One control center.</h1><p>Sign in with your administrator account to review profiles and manage the platform.</p>
      {notice && <div className={`admin-notice ${notice.error ? 'is-error' : ''}`} role="alert">{notice.text}</div>}
      <form onSubmit={async (event) => {
        event.preventDefault(); setBusy(true); setNotice(null);
        try { const result = await request('/login', { method: 'POST', body: JSON.stringify(login) }); sessionStorage.setItem(SESSION_KEY, result.access_token); setToken(result.access_token); setLogin({ email: '', password: '' }); }
        catch (error) { setNotice({ error: true, text: error.message }); }
        finally { setBusy(false); }
      }}><label>Admin email<input type="email" autoComplete="username" required maxLength={200} value={login.email} onChange={(event) => setLogin((current) => ({ ...current, email: event.target.value }))} placeholder="admin@yourcompany.com" /></label><label>Password<input type="password" autoComplete="current-password" required minLength={8} maxLength={128} value={login.password} onChange={(event) => setLogin((current) => ({ ...current, password: event.target.value }))} placeholder="Enter your admin password" /></label><button className="admin-button" disabled={busy}>{busy ? 'Signing in…' : 'Sign in to admin'}<span aria-hidden="true">→</span></button></form>
      <p className="admin-login-help">Administrator accounts are created by the platform owner. Contact the owner if you need access or a password reset.</p>
    </section><a className="admin-back-link" href="/">← Back to AI Tech Hub</a>
  </main>;

  return <div className="admin-shell admin-dashboard-shell">
    <aside className={`admin-sidebar ${mobileMenu ? 'is-open' : ''}`}><a className="admin-brand" href="/admin"><span className="admin-brand-icon"><Icon name="check" /></span><span>AI Tech Hub<small>Admin workspace</small></span></a><p className="admin-nav-label">MANAGE YOUR PLATFORM</p><nav aria-label="Admin navigation">{sections.map(([id, text, icon]) => <button key={id} type="button" aria-current={section === id ? 'page' : undefined} onClick={() => navigate(id)}><Icon name={icon} /><span>{text}</span>{id === 'profiles' && overview?.pending_profiles > 0 && <b>{overview.pending_profiles}</b>}</button>)}</nav><div className="admin-sidebar-bottom"><span className="admin-access-pill"><i /> Administrator access</span><a href="/">Visit main website ↗</a><p>AI Tech Hub · Control center</p></div></aside>
    <div className="admin-workspace"><header className="admin-topbar"><button className="admin-menu-toggle admin-icon-button" aria-label="Toggle admin navigation" aria-expanded={mobileMenu} onClick={() => setMobileMenu((value) => !value)}>☰</button><span className="admin-breadcrumb">Admin <span>/</span> <strong>{title}</strong></span><div className="admin-topbar-account"><span className="admin-avatar">{admin.name.slice(0, 1)}</span><span>{admin.name}<small>Administrator</small></span><button className="admin-button admin-secondary" disabled={busy} onClick={async () => { setBusy(true); try { await request('/logout', { method: 'POST' }); clearSession(); } catch (error) { setNotice({ error: true, text: error.message }); } finally { setBusy(false); } }}>Sign out</button></div></header>
      <main className="admin-main"><div className="admin-page-heading"><div><p className="admin-eyebrow">AI TECH HUB ADMINISTRATION</p><h1>{title}</h1><p>{descriptions[section]}</p></div><button className="admin-button admin-secondary" disabled={loading || busy} onClick={() => setRevision((value) => value + 1)}>↻ Refresh</button></div>
        {notice && <div className={`admin-notice ${notice.error ? 'is-error' : ''}`} role={notice.error ? 'alert' : 'status'}>{notice.text}<button type="button" aria-label="Dismiss notice" onClick={() => setNotice(null)}>×</button></div>}
        {section === 'overview' && overview && <><div className="admin-stats">{[
          ['Total users', overview.users, 'users', 'users'], ['Awaiting review', overview.pending_profiles, 'check', 'profiles'],
          ['Blocked accounts', overview.blocked_users, 'users', 'users'], ['Active listings', overview.active_listings, 'briefcase', 'listings'],
        ].map(([text, value, icon, target]) => <button className="admin-stat" key={text} onClick={() => navigate(target)}><span>{text}<Icon name={icon} /></span><strong>{value.toLocaleString('en-IN')}</strong><small>View {target === 'profiles' ? 'verification queue' : target} →</small></button>)}</div>
          <div className="admin-overview-row"><section className="admin-panel admin-review-callout"><div className="admin-callout-icon"><Icon name="check" /></div><div><p className="admin-eyebrow">TRUST COMES FIRST</p><h2>{overview.pending_profiles ? `${overview.pending_profiles} profile${overview.pending_profiles === 1 ? '' : 's'} waiting for your review` : 'Your verification queue is clear'}</h2><p>Review submitted evidence, contact details, and employment before granting referral access.</p><button className="admin-button" onClick={() => { navigate('profiles'); setStatus('pending'); }}>Open verification queue →</button></div></section><section className="admin-panel admin-finance-summary"><h2>Platform transactions</h2><div><span>Captured product payments</span><strong>{money(overview.product_revenue)}</strong></div><div><span>Paid referral connections</span><strong>{money(overview.referral_revenue)}</strong></div><div><span>Referral requests</span><strong>{overview.referral_requests}</strong></div><small>Recorded gross amounts before fees and settlement.</small></section></div></>}
        <section className="admin-panel admin-records"><div className="admin-panel-heading"><h2>{section === 'overview' ? 'Recent activity' : `${title}${data ? ` (${total})` : ''}`}</h2>{section === 'overview' && <button className="admin-text-button" onClick={() => navigate('activity')}>View all activity →</button>}</div>
          {section !== 'overview' && <div className="admin-filters"><label className="admin-search"><span className="sr-only">Search {title}</span><input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setOffset(0); }} placeholder={`Search ${title.toLowerCase()}…`} /></label><label><span className="sr-only">Filter by status</span><select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}><option value="">All {section === 'activity' ? 'people' : 'statuses'}</option>{(filters[section] || []).map((value) => <option key={value} value={value}>{label(value)}</option>)}</select></label></div>}
          {loading ? <div className="admin-loading" role="status">Loading {title.toLowerCase()}…</div> : !data ? <div className="admin-empty"><p>Could not load records. Use Refresh to try again.</p></div> : !items.length ? <Empty>{section === 'activity' || section === 'overview' ? 'User actions and admin decisions will appear here as people use the platform.' : undefined}</Empty> : <>
            {section === 'completions' ? <div className="admin-review-list">{items.map(item=><CompletionReview key={`${item.id}-${item.completion_status}`} item={item} busy={busy} onDecision={(id,decision,note)=>mutate(`/completions/${id}`,{decision,note},'POST')}/>)}</div> : section === 'profiles' ? <div className="admin-review-list">{items.map((profile) => <ProfileReview key={`${profile.user_id}-${profile.review_status}-${profile.reviewed_at}`} profile={profile} busy={busy} onPayoutReview={(id, body) => mutate(`/profiles/${id}/payout`, body)} onPayoutSync={(id) => mutate(`/profiles/${id}/payout/sync`, {}, 'POST')} onUser={inspectUser} onReview={(id, body) => mutate(`/profiles/${id}`, body)} />)}</div> : ['overview', 'activity'].includes(section) ? <ActivityTable items={items} /> : <div className="admin-table-scroll"><table>
              <thead><tr>{(section === 'users' ? ['User', 'Verification', 'Account', 'Last activity', 'Actions'] : section === 'listings' ? ['Job opportunity', 'Posted by', 'Status', 'Created', 'Actions'] : section === 'requests' ? ['Job / Request', 'Applicant', 'Employee', 'Amount / Status', 'Created'] : section === 'payments' ? ['Order', 'User', 'Amount', 'Status', 'Created'] : ['Withdrawal', 'Employee', 'Amount', 'Status', 'Updated']).map((heading) => <th key={heading}>{heading}</th>)}</tr></thead>
              <tbody>{items.map((item) => <tr key={item.id || item.razorpay_order_id}>
                {section === 'users' && <><td><strong>{item.name}</strong><small>{item.email}</small><small>Joined {date(item.created_at)}</small></td><td><Badge value={item.profile_status} />{item.employee_status !== 'not_submitted' && item.employee_status && <small>Employee: {label(item.employee_status)}</small>}</td><td><Badge value={item.blocked_at ? 'blocked' : 'active'} /></td><td>{date(item.last_activity_at)}</td><td><div className="admin-row-actions"><button className="admin-button admin-secondary" disabled={busy} onClick={() => inspectUser(item.id)}>View history</button><button className={`admin-button ${item.blocked_at ? 'admin-secondary' : 'admin-danger'}`} disabled={busy} onClick={() => { setBlockTarget(item); setReason(''); }}>{item.blocked_at ? 'Unblock' : 'Block'}</button></div></td></>}
                {section === 'listings' && <><td><strong>{item.title}</strong><small>{item.company} · {item.location}</small><small>Job ID: {item.job_id || item.id}</small><ExternalLink href={item.job_url}>Original job</ExternalLink><details><summary>Job description</summary><p>{item.description}</p></details></td><td><strong>{item.user_name}</strong><small>{item.user_email}</small>{item.blocked_at && <Badge value="blocked" />}</td><td><Badge value={item.active ? 'active' : 'paused'} /></td><td>{date(item.created_at)}</td><td><button className="admin-button admin-secondary" disabled={busy || Boolean(item.blocked_at && !item.active)} onClick={() => mutate(`/listings/${item.id}`, { active: !item.active })}>{item.active ? 'Pause listing' : 'Activate'}</button></td></>}
                {section === 'requests' && <><td><strong>{item.title}</strong><small>{item.company} · #{item.id}</small><small>{item.order_id}</small>{item.note && <details><summary>Referral note</summary><p>{item.note}</p></details>}</td><td><strong>{item.applicant_name}</strong><small>{item.applicant_email}</small></td><td><strong>{item.employee_name}</strong><small>{item.employee_email}</small></td><td><strong>{money(item.amount)}</strong>{item.payout_mode === 'sample' && <small>Sample · no money charged</small>}<Badge value={item.status} /></td><td>{date(item.created_at)}</td></>}
                {section === 'payments' && <><td><strong>{item.razorpay_order_id}</strong><small>{item.item_ids}</small><small>{item.razorpay_payment_id || 'Awaiting payment'}</small></td><td><strong>{item.user_name}</strong><small>{item.user_email}</small></td><td>{money(item.amount)}</td><td><Badge value={item.status} /></td><td>{date(item.created_at)}</td></>}
                {section === 'withdrawals' && <><td><strong>{item.id}</strong>{item.note && <small>{item.note}</small>}</td><td><strong>{item.user_name}</strong><small>{item.user_email}</small></td><td>{money(item.amount)}</td><td><Badge value={item.status} /></td><td>{date(item.updated_at)}{['processing','released','needs_attention'].includes(item.status)&&<button className="admin-button admin-secondary" disabled={busy} onClick={()=>mutate(`/withdrawals/${item.id}/retry`,{},'POST')}>Check / retry</button>}</td></>}
              </tr>)}</tbody></table></div>}
          </>}
          {section !== 'overview' && data && <div className="admin-pagination"><span>{total ? `${offset + 1}–${Math.min(offset + pageSize, total)} of ${total}` : '0 records'}</span><div><button className="admin-button admin-secondary" disabled={offset === 0 || loading} onClick={() => setOffset((value) => Math.max(0, value - pageSize))}>Previous</button><button className="admin-button admin-secondary" disabled={offset + pageSize >= total || loading} onClick={() => setOffset((value) => value + pageSize)}>Next</button></div></div>}
        </section>{section === 'activity' && <p className="admin-muted">Activity includes recorded sign-ins and authenticated API actions. Historical actions from before this feature was enabled are unavailable.</p>}
      </main>
    </div>
    {detail && <Dialog title={detail.user.name} onClose={closeDetail}><UserDetail detail={detail} /></Dialog>}
    {blockTarget && <Dialog title={`${blockTarget.blocked_at ? 'Unblock' : 'Block'} ${blockTarget.name}`} onClose={closeBlock}><p>{blockTarget.blocked_at ? 'This user will be able to sign in again. Their previous sessions stay revoked.' : 'This user will lose access immediately and their active referral listings will be hidden.'}</p><form onSubmit={async (event) => { event.preventDefault(); if (await mutate(`/users/${blockTarget.id}/status`, { blocked: !blockTarget.blocked_at, reason: reason.trim() })) setBlockTarget(null); }}><label>Reason for this decision<textarea required minLength={5} maxLength={1500} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Record the reason in the admin audit trail." /></label><div className="admin-inline-actions"><button className={`admin-button ${blockTarget.blocked_at ? '' : 'admin-danger'}`} disabled={busy || reason.trim().length < 5}>{busy ? 'Saving…' : blockTarget.blocked_at ? 'Unblock account' : 'Block account'}</button><button className="admin-button admin-secondary" type="button" disabled={busy} onClick={closeBlock}>Cancel</button></div></form></Dialog>}
  </div>;
}
