export function verifiedJobsOnly(jobs = []) {
  return jobs.filter(
    (job) => job.posting_type === 'real'
      && ['verified_active', 'recently_active'].includes(job.verification_status)
      && /^https?:\/\//i.test(job.url || ''),
  );
}

export function selectedVerifiedJobs(jobs = []) {
  return verifiedJobsOnly(jobs).reduce(
    (selected, job) => ({ ...selected, [job.url]: job }),
    {},
  );
}

export function restoreJobSearchState(rawValue, appliedUrls = []) {
  try {
    const parsed = JSON.parse(rawValue || 'null');
    if (!parsed || typeof parsed !== 'object') return null;
    if (parsed.jobs?.jobs) {
      const applied = new Set(appliedUrls);
      parsed.jobs.jobs = verifiedJobsOnly(parsed.jobs.jobs)
        .filter((job) => !applied.has(job.url));
      parsed.jobs.total = parsed.jobs.jobs.length;
      parsed.jobs.verified_count = parsed.jobs.jobs.length;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function buildJobExportRow(job = {}) {
  return {
    company_name: job.company || 'Not specified',
    job_title: job.title || 'Not specified',
    job_link: job.url || '',
    career_page: job.career_page_url || '',
    location: job.location || '',
    work_mode: job.work_mode || '',
    experience: job.experience || '',
    salary: job.salary || '',
    required_skills: Array.isArray(job.required_skills) ? job.required_skills : [],
    preferred_skills: Array.isArray(job.preferred_skills) ? job.preferred_skills : [],
    source: job.career_source || job.source || '',
    posted_date: job.posted_at || '',
    last_verified: job.last_verified_at || '',
    resume_match_score: Number.isFinite(job.resume_match_score) ? job.resume_match_score : 0,
    match_reasons: Array.isArray(job.match_reasons) ? job.match_reasons : [],
    missing_requirements: Array.isArray(job.missing_requirements) ? job.missing_requirements : [],
    application_status: 'Ready for manual apply',
    applied: false,
    selected: true,
    notes: String(job.description || '').slice(0, 1000),
  };
}
