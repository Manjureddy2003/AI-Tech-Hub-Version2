import { useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { buildJobExportRow, restoreJobSearchState, selectedVerifiedJobs } from '../utils/jobResults';

const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const MAX_FILE_SIZE = 10 * 1024 * 1024;
const STEPS = ['Upload', 'Verify', 'Target', 'Review Changes', 'Generate', 'Find Jobs'];
const EMPTY_TARGET = { mode: 'general', target_role: '', experience_level: '', preferred_industry: '', job_description: '', job_url: '', target_company: '', target_job_title: '' };
const EMPTY_JOB_FILTERS = { role: '', location: '', work_mode: '', experience: '', salary: '', company: '', job_type: '', date_posted: '', skills: '', portals: '' };

const button = (primary = true) => primary
  ? 'inline-flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-50'
  : 'inline-flex items-center justify-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-5 py-2.5 text-sm font-semibold text-slate-200 transition hover:border-cyan-400/40 hover:text-cyan-200 disabled:cursor-not-allowed disabled:opacity-50';
const input = 'w-full rounded-2xl border border-slate-700 bg-slate-950/60 px-4 py-3 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-cyan-400 focus:ring-4 focus:ring-cyan-500/10';

function Card({ title, subtitle, children }) {
  return <section className="rounded-[26px] border border-slate-700/60 bg-slate-900/65 p-5 shadow-lg">
    <h3 className="text-base font-semibold text-white">{title}</h3>
    {subtitle ? <p className="mt-1 text-xs leading-6 text-slate-400">{subtitle}</p> : null}
    <div className="mt-4">{children}</div>
  </section>;
}

function Stepper({ stage }) {
  return <div className="grid grid-cols-3 gap-2 md:grid-cols-6">
    {STEPS.map((label, index) => <div key={label} className={`rounded-2xl border px-2 py-2 text-center text-[11px] font-semibold ${index < stage ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : index === stage ? 'border-cyan-400/40 bg-cyan-500/10 text-cyan-200' : 'border-slate-700 text-slate-500'}`}>
      <span className="mr-1">{index < stage ? '✓' : index + 1}.</span>{label}
    </div>)}
  </div>;
}

function confidenceStyle(value) {
  if (value >= 0.85) return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200';
  if (value >= 0.65) return 'border-amber-500/30 bg-amber-500/10 text-amber-200';
  return 'border-rose-500/30 bg-rose-500/10 text-rose-200';
}

function Field({ label, value, onChange, evidence, multiline = false, placeholder = '' }) {
  const Element = multiline ? 'textarea' : 'input';
  return <label className="block">
    <span className="flex items-center justify-between gap-2 text-sm font-semibold text-slate-200">
      {label}
      {evidence ? <span className={`rounded-full border px-2 py-0.5 text-[10px] ${confidenceStyle(evidence.confidence)}`}>{Math.round(evidence.confidence * 100)}% {evidence.verified ? 'verified' : 'confidence'}</span> : null}
    </span>
    <Element rows={multiline ? 4 : undefined} value={value || ''} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} className={`${input} mt-2`} />
    {evidence?.source_text ? <details className="mt-1 text-xs text-slate-500"><summary className="cursor-pointer">View source evidence</summary><p className="mt-1 rounded-xl bg-slate-950/50 p-2 text-slate-400">{evidence.source_text}</p></details> : null}
  </label>;
}

function Alert({ tone = 'rose', children }) {
  const styles = tone === 'cyan' ? 'border-cyan-500/30 bg-cyan-500/10 text-cyan-100' : tone === 'amber' ? 'border-amber-500/30 bg-amber-500/10 text-amber-100' : 'border-rose-500/30 bg-rose-500/10 text-rose-100';
  return <div className={`rounded-2xl border px-4 py-3 text-sm ${styles}`}>{children}</div>;
}

function downloadUrl(url) {
  if (!url) return '';
  return /^https?:\/\//i.test(url) ? url : `${API}${url.startsWith('/') ? '' : '/'}${url}`;
}

function pathEvidence(items, path) {
  return (items || []).find((item) => item.field_path === path);
}

function clone(value) { return JSON.parse(JSON.stringify(value)); }

function valueAtPath(value, path) {
  return path.split('.').reduce((current, part) => current?.[Number.isInteger(Number(part)) ? Number(part) : part], value);
}

function hasValue(value) {
  if (Array.isArray(value)) return value.length > 0;
  return String(value || '').trim().length > 0;
}

function friendlyPath(path) {
  return path
    .replace(/\.(\d+)\./g, ' $1 · ')
    .replaceAll('.', ' · ')
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function suggestionHasContent(value) {
  return Array.isArray(value) ? value.some(hasValue) : hasValue(value);
}

export default function AIJobAgentSection() {
  const { isAuthenticated, user, requireLogin, authorizedFetch } = useAuth();
  const fileRef = useRef(null);
  const [stage, setStage] = useState(0);
  const [busy, setBusy] = useState('');
  const [uploadStatus, setUploadStatus] = useState('Waiting for a resume…');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [ingest, setIngest] = useState(null);
  const [resume, setResume] = useState(null);
  const [evidence, setEvidence] = useState([]);
  const [target, setTarget] = useState(EMPTY_TARGET);
  const [suggestionResult, setSuggestionResult] = useState(null);
  const [decisions, setDecisions] = useState({});
  const [finalized, setFinalized] = useState(null);
  const [artifacts, setArtifacts] = useState(null);
  const [showPreview, setShowPreview] = useState(false);
  const [showAllFields, setShowAllFields] = useState(false);
  const [jobFilters, setJobFilters] = useState(EMPTY_JOB_FILTERS);
  const [jobs, setJobs] = useState(null);
  const [jobSort, setJobSort] = useState('best_match');
  const [selectedJobs, setSelectedJobs] = useState({});
  const [jobReport, setJobReport] = useState(null);
  const userStorageId = user?.id || user?.email || 'anonymous';
  const workflowStorageKey = `ai-job-agent-workflow-v2:${userStorageId}`;
  const appliedStorageKey = `ai-job-agent-applied-v1:${userStorageId}`;
  const resetPendingStorageKey = `ai-job-agent-reset-pending-v1:${userStorageId}`;

  const workflowId = ingest?.workflow_id || '';
  const suggestions = suggestionResult?.suggestions || [];
  const approvedCount = Object.values(decisions).filter((item) => ['accepted', 'edited'].includes(item.status)).length;
  const verifiedResume = finalized?.final_resume || resume;
  const recommendedRoles = ingest?.profile_analysis?.recommended_roles || [];
  const parsingScore = Math.round((ingest?.extraction_quality || 0) * 100);
  const verificationIssues = useMemo(() => {
    if (!resume) return [];
    const issues = [];
    const seen = new Set();
    const addIssue = (path, label, reason, fieldEvidence = null) => {
      if (seen.has(path)) return;
      seen.add(path);
      issues.push({ path, label, reason, evidence: fieldEvidence || pathEvidence(evidence, path) });
    };

    [
      ['name', 'Name', 'Required for resume generation'],
      ['email', 'Email', 'Recommended contact detail'],
      ['phone', 'Phone', 'Recommended contact detail'],
      ['title', 'Professional title', 'Recommended for a clear target role'],
      ['summary', 'Professional summary', 'Recommended for resume quality'],
      ['skills', 'Skills', 'Add at least one relevant skill'],
    ].forEach(([path, label, reason]) => {
      if (!hasValue(valueAtPath(resume, path))) addIssue(path, label, reason);
    });

    evidence.forEach((item) => {
      const looksMissing = !hasValue(item.value) || /\b(?:not specified|unknown|n\/a)\b/i.test(item.value || '');
      const needsRequiredReview = item.required && item.confidence < 0.75 && !item.verified;
      if (looksMissing || needsRequiredReview) {
        addIssue(
          item.field_path,
          friendlyPath(item.field_path),
          looksMissing ? 'Missing information' : 'Required field needs confirmation',
          item,
        );
      }
    });
    return issues;
  }, [resume, evidence]);
  const displayedJobs = useMemo(() => {
    const items = [...(jobs?.jobs || [])];
    const number = (value) => Number(String(value || '').match(/\d+(?:\.\d+)?/)?.[0] || 0);
    const recency = (value) => /today|hour|just/i.test(value || '') ? 3 : /day/i.test(value || '') ? 2 : /week/i.test(value || '') ? 1 : 0;
    if (jobSort === 'newest') items.sort((a, b) => recency(b.posted_at) - recency(a.posted_at));
    else if (jobSort === 'salary') items.sort((a, b) => number(b.salary) - number(a.salary));
    else if (jobSort === 'experience') items.sort((a, b) => number(a.experience) - number(b.experience));
    else if (jobSort === 'company') items.sort((a, b) => (a.company || '').localeCompare(b.company || ''));
    else items.sort((a, b) => (b.resume_match_score || 0) - (a.resume_match_score || 0));
    return items;
  }, [jobs, jobSort]);
  const verifiedActiveCount = (jobs?.jobs || []).filter((job) => job.verification_status === 'verified_active').length;
  const recentlyListedCount = (jobs?.jobs || []).filter((job) => job.verification_status === 'recently_active').length;

  useEffect(() => {
    if (!isAuthenticated) return;
    // A browser reset is authoritative. Do not restore stale server state if
    // cleanup was interrupted while the backend was waking or redeploying.
    if (localStorage.getItem(resetPendingStorageKey)) {
      authorizedFetch(`${API}/api/v1/job-agent/reset`, { method: 'POST' })
        .then((response) => {
          if (response.ok) localStorage.removeItem(resetPendingStorageKey);
        })
        .catch(() => { /* retry on the next visit */ });
      return;
    }
    let restoredLocally = false;
    try {
      const appliedUrls = JSON.parse(localStorage.getItem(appliedStorageKey) || '[]');
      const saved = restoreJobSearchState(localStorage.getItem(workflowStorageKey), appliedUrls);
      if (saved?.resume) {
        restoredLocally = true;
        setStage(saved.stage || 1); setIngest(saved.ingest); setResume(saved.resume); setEvidence(saved.evidence || []);
        setTarget(saved.target || EMPTY_TARGET); setSuggestionResult(saved.suggestionResult); setDecisions(saved.decisions || {});
        setFinalized(saved.finalized); setArtifacts(saved.artifacts); setJobFilters(saved.jobFilters || jobFilters); setJobs(saved.jobs);
      }
    } catch { /* ignore corrupt browser state */ }
    if (restoredLocally) return;
    const restoreServerState = async () => {
      try {
        const response = await authorizedFetch(`${API}/api/v1/job-agent/state`);
        if (!response.ok) return;
        const state = await response.json();
        const row = state.workflow;
        const saved = row?.workflow_json;
        if (!saved) return;
        const baseIngest = {
          workflow_id: row.id,
          resume_upload_id: row.resume_upload_id || '',
          candidate_profile_id: row.candidate_profile_id || '',
          profile_analysis: { recommended_roles: [] },
        };
        if (row.stage === 'verify' && saved.parsed_resume) {
          setIngest({ ...baseIngest, ...saved }); setResume(saved.parsed_resume); setEvidence(saved.evidence_fields || []); setStage(1);
        } else if (row.stage === 'target' && saved.verified_resume) {
          setIngest(baseIngest); setResume(saved.verified_resume); setEvidence(saved.evidence_fields || []); setStage(2);
        } else if (row.stage === 'review' && saved.request && saved.response) {
          setIngest(baseIngest); setResume(saved.request.verified_resume); setEvidence(saved.request.evidence_fields || []); setTarget(saved.request.target || EMPTY_TARGET); setSuggestionResult(saved.response); setStage(3);
        } else if (row.stage === 'generate' && saved.request && saved.response) {
          setIngest(baseIngest); setResume(saved.request.verified_resume); setTarget(saved.request.target || EMPTY_TARGET); setSuggestionResult({ suggestions: saved.request.suggestions || [], ai_available: true });
          setDecisions((saved.request.decisions || []).reduce((result, item) => ({ ...result, [item.change_id]: item }), {})); setFinalized(saved.response); setStage(4);
        }
      } catch { /* server restoration is best-effort */ }
    };
    restoreServerState();
  }, [isAuthenticated, userStorageId, resetPendingStorageKey]);

  useEffect(() => {
    if (!resume) return;
    localStorage.setItem(workflowStorageKey, JSON.stringify({ stage, ingest, resume, evidence, target, suggestionResult, decisions, finalized, artifacts, jobFilters, jobs }));
  }, [stage, ingest, resume, evidence, target, suggestionResult, decisions, finalized, artifacts, jobFilters, jobs, workflowStorageKey]);

  const auth = () => {
    if (isAuthenticated) return true;
    requireLogin('Please login to use the AI Job Agent.');
    return false;
  };

  const call = async (path, options) => {
    const response = await authorizedFetch(`${API}/api/v1${path}`, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'The request could not be completed.');
    return data;
  };

  const reset = async () => {
    setBusy('reset');
    localStorage.removeItem(workflowStorageKey);
    localStorage.removeItem(appliedStorageKey);
    localStorage.setItem(resetPendingStorageKey, new Date().toISOString());
    setStage(0); setIngest(null); setResume(null); setEvidence([]); setTarget(EMPTY_TARGET); setSuggestionResult(null);
    setDecisions({}); setFinalized(null); setArtifacts(null); setJobs(null); setSelectedJobs({}); setError(''); setNotice('');
    setJobFilters(EMPTY_JOB_FILTERS); setJobSort('best_match'); setJobReport(null);
    setShowAllFields(false); setShowPreview(false); setUploadStatus('Waiting for a resume…');
    if (fileRef.current) fileRef.current.value = '';
    if (!isAuthenticated) {
      localStorage.removeItem(resetPendingStorageKey);
      setBusy('');
      setNotice('Everything has been reset.');
      return;
    }
    let cleaned = false;
    for (let attempt = 0; attempt < 2 && !cleaned; attempt += 1) {
      try {
        await call('/job-agent/reset', { method: 'POST' });
        cleaned = true;
      } catch {
        // Retry once for brief backend wake-up or deployment windows.
      }
    }
    if (cleaned) localStorage.removeItem(resetPendingStorageKey);
    setBusy('');
    setNotice(cleaned
      ? 'Everything has been reset.'
      : 'Everything was reset in this browser. Server cleanup will retry automatically.');
  };

  const upload = async (file) => {
    if (!file || !auth()) return;
    if (file.size > MAX_FILE_SIZE) { setError('Upload a resume up to 10 MB.'); return; }
    if (!['pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg'].includes(file.name.split('.').pop()?.toLowerCase())) { setError('Use PDF, DOCX, TXT, PNG, JPG or JPEG.'); return; }
    const progressMessages = [
      'Uploading resume securely…',
      'Extracting text and document layout…',
      'Parsing resume fields into a structured profile…',
      'Mapping source evidence and confidence…',
      'Preparing the verification screen…',
    ];
    let progressIndex = 0;
    setUploadStatus(progressMessages[0]);
    const progressTimer = window.setInterval(() => {
      progressIndex = Math.min(progressIndex + 1, progressMessages.length - 1);
      setUploadStatus(progressMessages[progressIndex]);
    }, 1400);
    setBusy('upload'); setError(''); setNotice('');
    try {
      const form = new FormData(); form.append('file', file);
      const data = await call('/job-agent/ingest-resume', { method: 'POST', body: form });
      localStorage.removeItem(resetPendingStorageKey);
      setIngest(data); setResume(data.parsed_resume); setEvidence(data.evidence_fields || []); setStage(1);
      setSuggestionResult(null); setDecisions({}); setFinalized(null); setArtifacts(null);
      setJobs(null); setSelectedJobs({}); setJobReport(null);
      setShowAllFields(false);
      setJobFilters((current) => ({ ...current, role: data.profile_analysis?.recommended_roles?.[0] || data.parsed_resume?.title || '', location: data.parsed_resume?.location || '', skills: (data.parsed_resume?.skills || []).join(', ') }));
      setUploadStatus('Resume parsing completed.');
      setNotice(data.ai_available
        ? `Resume parsing completed with Azure OpenAI. Extraction quality: ${Math.round((data.extraction_quality || 0) * 100)}%. Verify uncertain fields before optimizing.`
        : `Resume parsing completed using the fallback extractor. Extraction quality: ${Math.round((data.extraction_quality || 0) * 100)}%. Azure evidence analysis was unavailable, so verify the fields manually.`);
    } catch (err) {
      setUploadStatus('Resume parsing failed.');
      setError(err.message);
    } finally {
      window.clearInterval(progressTimer);
      setBusy('');
    }
  };

  const update = (key, value) => setResume((current) => ({ ...current, [key]: value }));
  const updatePath = (path, value) => setResume((current) => {
    const next = clone(current);
    const parts = path.split('.');
    let cursor = next;
    parts.slice(0, -1).forEach((part) => { cursor = cursor[Number.isInteger(Number(part)) ? Number(part) : part]; });
    const last = parts.at(-1);
    cursor[Number.isInteger(Number(last)) ? Number(last) : last] = value;
    return next;
  });
  const updateListItem = (section, index, key, value) => setResume((current) => ({ ...current, [section]: current[section].map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item) }));
  const removeListItem = (section, index) => setResume((current) => ({ ...current, [section]: current[section].filter((_, itemIndex) => itemIndex !== index) }));
  const addListItem = (section) => {
    const defaults = { experience: { company: '', role: '', description: '', location: '', dates: '' }, projects: { name: '', description: '', technologies: [], dates: '' }, education: { degree: '', university: '', location: '', dates: '' }, certifications: { name: '', issuer: '', dates: '' } };
    setResume((current) => ({ ...current, [section]: [...(current[section] || []), defaults[section]] }));
  };
  const confirmField = (fieldPath) => setEvidence((current) => current.map((item) => item.field_path === fieldPath ? { ...item, verified: true, confidence: 1, extraction_method: 'user_confirmed' } : item));

  const verify = async () => {
    setBusy('verify'); setError('');
    try {
      const data = await call('/job-agent/verify-resume', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ workflow_id: workflowId, resume_upload_id: ingest.resume_upload_id, candidate_profile_id: ingest.candidate_profile_id, verified_resume: resume, evidence_fields: evidence }) });
      setResume(data.verified_resume); setEvidence(data.evidence_fields);
      if (!data.can_continue) throw new Error(`Verify or correct required fields: ${data.unresolved_required_fields.join(', ')}`);
      setStage(2); setNotice('Verified resume saved. Choose how Azure OpenAI should optimize it.');
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };

  const generateSuggestions = async () => {
    if (!target.target_role.trim() && !target.target_job_title.trim()) { setError('Enter a target role or target job title.'); return; }
    if (target.mode === 'specific_job' && !target.job_description.trim() && !target.job_url.trim()) { setError('Paste a job description or public job URL.'); return; }
    setBusy('suggest'); setError('');
    try {
      const data = await call('/job-agent/generate-suggestions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ workflow_id: workflowId, verified_resume: resume, evidence_fields: evidence, target }) });
      setSuggestionResult(data); setDecisions({}); setStage(3); setNotice(data.message);
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };

  const decide = (suggestion, status, editedAfter = null) => setDecisions((current) => ({ ...current, [suggestion.change_id]: { change_id: suggestion.change_id, status, edited_after: editedAfter } }));
  const acceptHigh = () => setDecisions((current) => suggestions.reduce((result, item) => item.confidence >= 0.85 && !item.requires_user_input ? { ...result, [item.change_id]: { change_id: item.change_id, status: 'accepted', edited_after: null } } : result, current));
  const rejectAll = () => setDecisions(suggestions.reduce((result, item) => ({ ...result, [item.change_id]: { change_id: item.change_id, status: 'rejected', edited_after: null } }), {}));

  const finalize = async () => {
    setBusy('finalize'); setError('');
    try {
      const data = await call('/job-agent/finalize-resume', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ workflow_id: workflowId, verified_resume: resume, suggestions, decisions: Object.values(decisions), target }) });
      setFinalized(data); setArtifacts(null); setShowPreview(false); setStage(4);
      if (!data.can_generate) setError(`Generation is blocked: ${data.validation.unsupported_claims.join('; ') || 'candidate name is missing'}`);
      else setNotice(`${data.approved_change_ids.length} approved changes applied to the canonical final resume.`);
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };

  const skipChanges = () => { setFinalized({ final_resume: resume, approved_change_ids: [], can_generate: true, validation: null }); setStage(4); };

  const generateResume = async () => {
    if (!finalized?.can_generate) return;
    setBusy('generate'); setError('');
    try {
      const data = await call('/resumes/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...finalized.final_resume,
          template_id: 'classic-ats',
          output_format: 'both',
          verify_ats: true,
          content_locked: true,
        }),
      });
      setArtifacts(data);
      const warning = data.warnings?.filter(Boolean).join(' ');
      setNotice(
        warning
          ? `Your ${data.selected_template_name || 'ATS'} resume is ready. ${warning}`
          : `Your ${data.selected_template_name || 'ATS'} resume is ready. Preview or download it, then continue when you choose.`,
      );
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };

  const goJobs = () => { setStage(5); setNotice('Set your preferences and find evidence-ranked jobs.'); };
  const backToReview = () => { setStage(3); setError(''); setNotice('Review or change your decisions, then generate the resume again.'); };
  const backToGenerate = () => { setStage(4); setError(''); setNotice('Your generated resume and quality score are available here.'); };

  const searchJobs = async () => {
    if (!jobFilters.role.trim()) { setError('Enter or select a job role.'); return false; }
    setBusy('jobs'); setError('');
    try {
      const data = await call('/job-agent/search-jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          parsed_resume: verifiedResume,
          role: jobFilters.role,
          location: jobFilters.location,
          experience: jobFilters.experience,
          salary_range: jobFilters.salary,
          company_category: jobFilters.company,
          work_mode: jobFilters.work_mode,
          job_type: jobFilters.job_type,
          date_posted: jobFilters.date_posted,
          preferred_portals: jobFilters.portals.split(',').map((value) => value.trim()).filter(Boolean),
        }),
      });
      setJobs(data);
      setSelectedJobs(selectedVerifiedJobs(data.jobs || []));
      if (data.verified_count) {
        const verifiedCount = (data.jobs || []).filter((job) => job.verification_status === 'verified_active').length;
        const recentlyListed = (data.jobs || []).filter((job) => job.verification_status === 'recently_active').length;
        setNotice(
          `${verifiedCount} jobs independently verified and ${recentlyListed} recently listed direct jobs matched. `
          + `${data.discarded_count || 0} inaccurate or stale candidates were removed. `
          + (data.persistence_status === 'saved' ? 'The verified jobs were saved automatically.' : ''),
        );
      }
      return true;
    } catch (err) { setError(err.message); return false; } finally { setBusy(''); }
  };

  const toggleJob = (job) => setSelectedJobs((current) => ({ ...current, [job.url]: current[job.url] ? null : job }));
  const markApplied = async (job) => {
    setBusy(`applied:${job.url}`); setError('');
    try {
      await call('/job-agent/mark-applied', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_url: job.url }),
      });
      const appliedUrls = new Set(JSON.parse(localStorage.getItem(appliedStorageKey) || '[]'));
      appliedUrls.add(job.url);
      localStorage.setItem(appliedStorageKey, JSON.stringify([...appliedUrls]));
      setJobs((current) => {
        if (!current) return current;
        const nextJobs = current.jobs.filter((item) => item.url !== job.url);
        return { ...current, jobs: nextJobs, total: nextJobs.length, verified_count: nextJobs.length };
      });
      setSelectedJobs((current) => {
        const next = { ...current };
        delete next[job.url];
        return next;
      });
      const refreshed = await searchJobs();
      setNotice(
        refreshed
          ? 'Job marked as applied and removed. The top matching list was refreshed.'
          : 'Job marked as applied and removed. It will be excluded from future searches.',
      );
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };
  const exportJobs = async () => {
    const chosen = Object.values(selectedJobs).filter(Boolean);
    if (!chosen.length) { setError('Select at least one real job to export.'); return; }
    setBusy('excel'); setError('');
    try {
      const data = await call('/job-agent/export-job-report', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ report_name: 'job_agent_selected_jobs', rows: chosen.map(buildJobExportRow) }) });
      setJobReport(data); setNotice('The formatted XLSX tracker is ready.');
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  };

  const evidenceFor = (path) => pathEvidence(evidence, path);

  return <div className="space-y-6 p-1">
    <div className="rounded-[28px] border border-slate-700/60 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.12),transparent_32%),linear-gradient(180deg,rgba(9,14,30,.97),rgba(8,18,36,.94))] p-6 shadow-xl">
      <div className="flex flex-wrap items-start justify-between gap-4"><div><div className="text-xs font-semibold uppercase tracking-[.22em] text-cyan-300">AI Job Agent</div><h2 className="mt-2 text-2xl font-bold text-white">Evidence-Verified Resume and Job Workflow</h2><p className="mt-2 max-w-3xl text-sm leading-7 text-slate-300">Azure OpenAI creates structured, evidence-linked changes. You control every correction and every final edit.</p></div>{resume ? <button className={button(false)} onClick={reset}>Start Over</button> : null}</div>
      <div className="mt-5"><Stepper stage={stage} /></div>
    </div>

    {error ? <Alert>{error}</Alert> : null}
    {notice ? <Alert tone="cyan">{notice}</Alert> : null}

    {stage === 0 ? <Card title="Upload Resume" subtitle="PDF, DOCX, TXT, PNG and JPEG are supported. Scanned documents use configured Azure OpenAI document vision.">
      {busy !== 'upload' ? <><button type="button" onClick={() => auth() && fileRef.current?.click()} className="flex min-h-[250px] w-full flex-col items-center justify-center rounded-[24px] border-2 border-dashed border-slate-700 bg-slate-950/30 text-center transition hover:border-cyan-400/50">
        <span className="text-4xl text-cyan-300">↑</span><span className="mt-3 font-semibold text-white">Choose or drop a resume</span><span className="mt-1 text-sm text-slate-400">Maximum 10 MB</span>
      </button><input ref={fileRef} className="hidden" type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" onChange={(event) => upload(event.target.files?.[0])} /></> : null}
      {busy === 'upload' ? <div className="flex min-h-[300px] flex-col justify-center rounded-2xl border border-cyan-500/25 bg-cyan-500/10 px-6 py-8 text-center"><div className="mx-auto mb-4 h-1.5 w-full max-w-md overflow-hidden rounded-full bg-slate-800"><div className="h-full w-2/3 animate-pulse rounded-full bg-gradient-to-r from-cyan-400 to-indigo-500" /></div><p className="text-base font-semibold text-cyan-100">{uploadStatus}</p><p className="mt-2 text-sm text-slate-400">Please keep this page open while the resume is processed.</p></div> : null}
    </Card> : null}

    {stage === 1 && resume ? <div className="space-y-4">
      {ingest?.warnings?.map((warning) => <Alert key={warning} tone="amber">{warning}</Alert>)}
      <div><h3 className="text-xl font-bold text-white">Resume Parsing Result</h3><p className="text-sm text-slate-400">Review only missing or uncertain information before continuing.</p></div>
      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        <Card title="Total Parsing Score"><div className="text-5xl font-bold text-cyan-200">{parsingScore}<span className="text-xl text-slate-400">/100</span></div><p className="mt-3 text-xs text-slate-400">Based on extracted section coverage and source-text quality.</p></Card>
        <Card title={verificationIssues.length ? `${verificationIssues.length} item${verificationIssues.length === 1 ? '' : 's'} need attention` : 'No missing required information'} subtitle={verificationIssues.length ? 'Complete or confirm these items. Everything else remains saved without filling the page.' : 'The parsed resume has enough information to continue.'}>
          {verificationIssues.length ? <div className="grid gap-4 md:grid-cols-2">{verificationIssues.map((item) => {
            const currentValue = valueAtPath(resume, item.path);
            const isList = Array.isArray(currentValue) || item.path === 'skills';
            return <div key={item.path} className="rounded-2xl border border-amber-500/25 bg-amber-500/5 p-3"><Field label={item.label} value={isList ? (currentValue || []).join(', ') : currentValue} onChange={(value) => updatePath(item.path, isList ? value.split(',').map((entry) => entry.trim()).filter(Boolean) : value)} evidence={item.evidence} multiline={item.path.endsWith('.description') || item.path === 'summary'} placeholder="Add the missing information" /><p className="mt-2 text-xs text-amber-200">{item.reason}</p>{item.evidence ? <button className="mt-2 text-xs text-cyan-300" onClick={() => confirmField(item.path)}>Confirm this value</button> : null}</div>;
          })}</div> : <div className="rounded-2xl border border-emerald-500/25 bg-emerald-500/10 p-4 text-sm text-emerald-100">All required resume information was parsed successfully.</div>}
        </Card>
      </div>
      <div className="flex justify-end"><button className={button(false)} onClick={() => setShowAllFields((value) => !value)}>{showAllFields ? 'Hide Full Parsed Resume' : 'Edit Full Parsed Resume (Optional)'}</button></div>
      {showAllFields ? <><Card title="Personal information"><div className="grid gap-4 md:grid-cols-2">
        {['name','email','phone','location','title'].map((key) => <div key={key}><Field label={key.replace('_',' ').replace(/^./, (v) => v.toUpperCase())} value={resume[key]} onChange={(value) => update(key, value)} evidence={evidenceFor(key)} /><button className="mt-2 text-xs text-cyan-300" onClick={() => confirmField(key)}>Confirm field</button></div>)}
        <div className="md:col-span-2"><Field label="Professional summary" value={resume.summary} onChange={(value) => update('summary', value)} evidence={evidenceFor('summary')} multiline /></div>
        <div className="md:col-span-2"><Field label="Skills (comma separated)" value={(resume.skills || []).join(', ')} onChange={(value) => update('skills', value.split(',').map((item) => item.trim()).filter(Boolean))} evidence={evidenceFor('skills.0')} /></div>
      </div></Card>
      {[['experience','Experience'],['projects','Projects'],['education','Education'],['certifications','Certifications']].map(([section,label]) => <Card key={section} title={label}><div className="space-y-4">
        {(resume[section] || []).map((item, index) => <div key={`${section}-${index}`} className="rounded-2xl border border-slate-700 bg-slate-950/40 p-4"><div className="grid gap-3 md:grid-cols-2">
          {Object.keys(item).map((key) => <Field key={key} label={key.replace('_',' ')} value={Array.isArray(item[key]) ? item[key].join(', ') : item[key]} onChange={(value) => updateListItem(section,index,key,Array.isArray(item[key]) ? value.split(',').map((entry) => entry.trim()).filter(Boolean) : value)} evidence={evidenceFor(`${section}.${index}.${key}`)} multiline={key === 'description'} />)}
        </div><button className="mt-3 text-xs font-semibold text-rose-300" onClick={() => removeListItem(section,index)}>Remove incorrect entry</button></div>)}
        <button className={button(false)} onClick={() => addListItem(section)}>Add {label.replace(/s$/, '')}</button>
      </div></Card>)}</> : null}
      <div className="flex justify-end"><button className={button()} disabled={busy === 'verify'} onClick={verify}>{busy === 'verify' ? 'Validating…' : 'Save Verified Resume and Continue'}</button></div>
    </div> : null}

    {stage === 2 ? <Card title="Choose Optimization Target" subtitle="A complete job description gives the most accurate, role-specific result."><div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">{[['general','General Resume Improvement'],['specific_job','Optimize for a Specific Job']].map(([mode,label]) => <button key={mode} onClick={() => setTarget((current) => ({ ...current, mode }))} className={`rounded-2xl border p-4 text-left text-sm font-semibold ${target.mode === mode ? 'border-cyan-400 bg-cyan-500/10 text-cyan-100' : 'border-slate-700 text-slate-300'}`}>{label}</button>)}</div>
      <div className="grid gap-4 md:grid-cols-2"><Field label="Target role" value={target.target_role} onChange={(value) => setTarget((current) => ({ ...current, target_role: value }))} /><Field label="Experience level" value={target.experience_level} onChange={(value) => setTarget((current) => ({ ...current, experience_level: value }))} /><Field label="Preferred industry" value={target.preferred_industry} onChange={(value) => setTarget((current) => ({ ...current, preferred_industry: value }))} />
      {target.mode === 'specific_job' ? <><Field label="Target company" value={target.target_company} onChange={(value) => setTarget((current) => ({ ...current, target_company: value }))} /><Field label="Target job title" value={target.target_job_title} onChange={(value) => setTarget((current) => ({ ...current, target_job_title: value }))} /><Field label="Public job URL" value={target.job_url} onChange={(value) => setTarget((current) => ({ ...current, job_url: value }))} /><div className="md:col-span-2"><Field label="Job description" value={target.job_description} onChange={(value) => setTarget((current) => ({ ...current, job_description: value }))} multiline /></div></> : null}</div>
      <div className="flex flex-wrap justify-end gap-3"><button className={button(false)} onClick={() => { setFinalized({ final_resume: resume, approved_change_ids: [], can_generate: true, validation: null }); goJobs(); }}>Skip Resume Generation and Continue to Job Search</button><button className={button()} disabled={busy === 'suggest'} onClick={generateSuggestions}>{busy === 'suggest' ? 'Azure OpenAI is analyzing…' : 'Generate Evidence-Based Changes'}</button></div>
    </div></Card> : null}

    {stage === 3 ? <div className="space-y-4">
      {!suggestionResult?.ai_available ? <Alert tone="amber">{suggestionResult?.message} No generic recommendations were substituted.</Alert> : null}
      {suggestionResult?.requirements?.required_skills?.length ? <Card title="Extracted Job Requirements"><div className="flex flex-wrap gap-2">{suggestionResult.requirements.required_skills.map((skill) => <span key={skill} className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs text-cyan-100">{skill}</span>)}</div>{suggestionResult.gaps?.length ? <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-amber-200">{suggestionResult.gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul> : null}</Card> : null}
      <div className="flex flex-wrap items-center justify-between gap-3"><div className="text-sm font-semibold text-white">{approvedCount} of {suggestions.length} changes approved</div><div className="flex gap-2"><button className={button(false)} onClick={acceptHigh}>Accept all high-confidence</button><button className={button(false)} onClick={rejectAll}>Reject all</button><button className={button(false)} onClick={() => setDecisions({})}>Reset</button></div></div>
      {suggestions.map((item) => { const decision = decisions[item.change_id]; const hasSuggestedAfter = suggestionHasContent(item.after); const baseEditValue = hasSuggestedAfter ? item.after : item.before; const listValue = Array.isArray(baseEditValue); const editedValue = decision?.status === 'edited' ? decision.edited_after : baseEditValue; return <Card key={item.change_id} title={`${item.section}: ${item.field_path}`} subtitle={`${Math.round(item.confidence * 100)}% confidence · ${item.reason}`}>{!hasSuggestedAfter ? <Alert tone="amber">{item.user_question || 'Additional verified information is needed for this change.'} The original resume text will be kept unless you edit it yourself.</Alert> : null}<div className="mt-3 grid gap-3 md:grid-cols-2"><div className="rounded-2xl border border-rose-500/20 bg-rose-500/5 p-3"><div className="text-xs uppercase text-rose-300">Current resume</div><pre className="mt-2 whitespace-pre-wrap font-sans text-sm text-slate-300">{JSON.stringify(item.before, null, 2)}</pre></div><div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-3"><div className="text-xs uppercase text-emerald-300">{hasSuggestedAfter ? 'Suggested change' : 'Edit with your verified information'}</div><textarea className={`${input} mt-2 min-h-24`} value={listValue ? (editedValue || []).join(', ') : (editedValue || '')} onChange={(event) => decide(item, 'edited', listValue ? event.target.value.split(',').map((value) => value.trim()).filter(Boolean) : event.target.value)} /></div></div>
        <details className="mt-3 text-sm text-slate-300"><summary className="cursor-pointer text-cyan-300">View evidence</summary><ul className="mt-2 list-disc pl-5">{item.evidence.map((entry) => <li key={entry}>{entry}</li>)}</ul>{item.user_question ? <p className="mt-2 text-amber-200">Needs confirmation: {item.user_question}</p> : null}</details>
        <div className="mt-4 flex gap-2">{hasSuggestedAfter ? <button className={button(decision?.status === 'accepted')} onClick={() => decide(item,'accepted')}>Accept</button> : null}<button className={button(false)} onClick={() => decide(item,'edited',baseEditValue)}>Edit</button><button className={button(false)} onClick={() => decide(item,'rejected')}>{hasSuggestedAfter ? 'Reject' : 'Keep Original'}</button></div></Card>; })}
      <div className="flex flex-wrap justify-end gap-3"><button className={button(false)} onClick={skipChanges}>Continue Without Changes</button><button className={button()} disabled={busy === 'finalize'} onClick={finalize}>{busy === 'finalize' ? 'Validating…' : `Generate Resume with ${approvedCount} Approved Changes`}</button></div>
    </div> : null}

    {stage === 4 && finalized ? <div className="space-y-4">
      <div className="flex flex-wrap justify-start gap-3"><button className={button(false)} onClick={backToReview}>← Back to Review Changes</button></div>
      {finalized.validation ? <Card title={`Resume Quality Score: ${finalized.validation.score}/100`} subtitle={`Factual verification: ${finalized.validation.factual_status}`}><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{finalized.validation.categories.map((item) => <div key={item.key} className="rounded-2xl border border-slate-700 p-3"><div className="text-xs text-slate-400">{item.label}</div><div className="mt-1 text-xl font-bold text-white">{item.score}/{item.maximum}</div><p className="mt-1 text-xs text-slate-500">{item.explanation}</p></div>)}</div>{finalized.validation.job_match_score != null ? <p className="mt-4 text-sm text-cyan-200">Job-match score: {finalized.validation.job_match_score}/100</p> : null}{finalized.validation.unsupported_claims?.length ? <Alert>{finalized.validation.unsupported_claims.join(' · ')}</Alert> : null}</Card> : null}
      <Card title={artifacts ? 'Your resume is ready.' : 'Generate Approved Resume'} subtitle="Your approved resume is generated by the existing Resume Builder using its Classic ATS template, without rewriting the canonical final content.">
        {!artifacts ? <button className={button()} disabled={!finalized.can_generate || busy === 'generate'} onClick={generateResume}>{busy === 'generate' ? 'Generating with Resume Builder and verifying ATS…' : 'Generate ATS PDF and DOCX'}</button> : <div className="space-y-4">{artifacts.selected_template_name ? <p className="text-sm text-cyan-200">Template: {artifacts.selected_template_name}</p> : null}<div className="flex flex-wrap gap-3"><button className={button(false)} onClick={() => setShowPreview((value) => !value)}>Preview Resume</button>{artifacts.pdf_url ? <a className={button()} href={downloadUrl(artifacts.pdf_url)} target="_blank" rel="noreferrer">Download PDF</a> : null}{artifacts.docx_url ? <a className={button(false)} href={downloadUrl(artifacts.docx_url)}>Download DOCX</a> : null}<button className={button(false)} onClick={() => { setStage(2); setArtifacts(null); }}>Create Another Version</button><button className={button()} onClick={goJobs}>Next: Find Matching Jobs</button></div>{artifacts.ats_report ? <p className="text-sm text-slate-300">Generated PDF ATS extraction: {artifacts.ats_report.score}/100 · {artifacts.ats_report.summary}</p> : null}{showPreview && artifacts.pdf_url ? <iframe title="Resume PDF preview" src={downloadUrl(artifacts.pdf_url)} className="h-[720px] w-full rounded-2xl border border-slate-700 bg-white" /> : null}</div>}
        {!artifacts ? <button className={`${button(false)} ml-3`} onClick={goJobs}>Skip Resume Generation and Continue to Job Search</button> : null}
      </Card>
    </div> : null}

    {stage === 5 ? <div className="space-y-4"><div className="flex flex-wrap gap-3"><button className={button(false)} onClick={backToGenerate}>← Back to Generate</button>{suggestionResult ? <button className={button(false)} onClick={backToReview}>Back to Review Changes</button> : null}</div><Card title="Job Search Preferences" subtitle="Results are ranked using the verified or final resume."><div className="grid gap-3 md:grid-cols-3">
      <div className="md:col-span-3 flex flex-wrap gap-2">{recommendedRoles.map((role) => <button key={role} className={button(false)} onClick={() => setJobFilters((current) => ({ ...current, role }))}>{role}</button>)}</div>
      {[['role','Custom job role'],['location','Location'],['skills','Skills'],['salary','Salary range'],['company','Company category'],['portals','Preferred portals']].map(([key,label]) => <Field key={key} label={label} value={jobFilters[key]} onChange={(value) => setJobFilters((current) => ({ ...current, [key]: value }))} />)}
      {[['work_mode','Work mode',['','Remote','Hybrid','On-site']],['experience','Experience range',['','0-1','1-3','3-5','5-8','8+']],['job_type','Job type',['','Full-time','Part-time','Contract','Internship']],['date_posted','Date posted',['','Today','3 days','Week','Month']]].map(([key,label,options]) => <label key={key} className="text-sm font-semibold text-slate-200">{label}<select className={`${input} mt-2`} value={jobFilters[key]} onChange={(event) => setJobFilters((current) => ({ ...current, [key]: event.target.value }))}>{options.map((option) => <option key={option} value={option}>{option || 'Any'}</option>)}</select></label>)}
      <div className="md:col-span-3 flex flex-wrap gap-3"><button className={button()} disabled={busy === 'jobs' || busy === 'reset'} onClick={searchJobs}>{busy === 'jobs' ? 'Finding matches…' : 'Find Matching Jobs'}</button><button className={button(false)} disabled={busy === 'reset'} onClick={reset}>{busy === 'reset' ? 'Resetting…' : 'Reset Everything'}</button></div>
    </div></Card>
      {jobs ? <Card title={`Top ${jobs.total} matching jobs for ${jobs.query}`} subtitle={jobs.message}><div className="mb-4 flex flex-wrap items-center justify-between gap-3"><p className="text-xs text-emerald-300">{verifiedActiveCount} verified active · {recentlyListedCount} recently listed · {jobs.discarded_count || 0} filtered out · applied jobs hidden</p><label className="text-xs font-semibold text-slate-300">Sort jobs<select className={`${input} ml-2 w-auto py-2`} value={jobSort} onChange={(event) => setJobSort(event.target.value)}><option value="best_match">Best match</option><option value="newest">Newest</option><option value="salary">Salary</option><option value="experience">Experience</option><option value="company">Company</option></select></label></div><div className="space-y-3">{displayedJobs.map((job) => <article key={`${job.url}-${job.title}`} className={`rounded-2xl border p-4 ${job.posting_type === 'external_search' ? 'border-amber-500/30 bg-amber-500/5' : 'border-slate-700 bg-slate-950/40'}`}><div className="flex flex-wrap items-start justify-between gap-3"><div><div className="flex flex-wrap items-center gap-2"><h4 className="font-semibold text-white">{job.title}</h4>{job.verification_status === 'verified_active' ? <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[11px] font-semibold text-emerald-200">Verified active</span> : job.verification_status === 'recently_active' ? <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-[11px] font-semibold text-cyan-200">Recently listed</span> : null}</div><p className="text-sm text-slate-400">{job.company} · {job.location} · {job.work_mode || 'Mode not listed'}</p><p className="mt-1 text-xs text-cyan-300">{job.career_source || job.source}</p></div><div className="text-right"><span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-xs text-cyan-200">{job.resume_match_score || 0}% match</span><p className="mt-2 text-xs text-slate-500">{job.verification_reason || (job.posting_type === 'real' ? 'Real job posting' : 'External portal search link')}</p></div></div><p className="mt-3 text-sm text-slate-300">{job.description}</p>{job.match_reasons?.length ? <p className="mt-2 text-xs text-emerald-300">Matches: {job.match_reasons.join(' · ')}</p> : null}{job.missing_requirements?.length ? <p className="mt-1 text-xs text-amber-300">Missing: {job.missing_requirements.join(' · ')}</p> : null}<div className="mt-3 flex flex-wrap gap-3"><a className={button(false)} href={job.url} target="_blank" rel="noreferrer">Open job</a><button className={button(false)} disabled={busy === `applied:${job.url}`} onClick={() => markApplied(job)}>{busy === `applied:${job.url}` ? 'Saving…' : 'Mark as applied'}</button>{job.posting_type === 'real' ? <button className={button(Boolean(selectedJobs[job.url]))} onClick={() => toggleJob(job)}>{selectedJobs[job.url] ? 'Saved for Excel' : 'Select for Excel'}</button> : null}</div></article>)}</div>
        <div className="mt-4 flex flex-wrap gap-3"><button className={button()} disabled={busy === 'excel'} onClick={exportJobs}>{busy === 'excel' ? 'Building XLSX…' : 'Download Selected Jobs in Excel'}</button>{jobReport ? <a className={button(false)} href={downloadUrl(jobReport.file_url)}>Download {jobReport.file_name}</a> : null}</div>
      </Card> : null}
      {jobs?.source_urls ? <Card title="Explore More Jobs" subtitle="These are clearly separated external portal searches, not verified individual vacancies.">
        <div className="flex flex-wrap gap-3">{Object.entries(jobs.source_urls).map(([portal, url]) => <a key={portal} className={button(false)} href={url} target="_blank" rel="noreferrer">Search on {portal}</a>)}</div>
      </Card> : null}
    </div> : null}
  </div>;
}
