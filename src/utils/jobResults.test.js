import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildJobExportRow,
  restoreJobSearchState,
  selectedVerifiedJobs,
  verifiedJobsOnly,
} from './jobResults.js';

const verified = {
  title: 'AI Engineer',
  url: 'https://jobs.lever.co/acme/123',
  posting_type: 'real',
  verification_status: 'verified_active',
};

test('portal search links never enter verified results', () => {
  const portal = {
    title: 'Search LinkedIn',
    url: 'https://linkedin.com/jobs/search',
    posting_type: 'external_search',
    verification_status: 'unverified',
  };
  assert.deepEqual(verifiedJobsOnly([portal, verified]), [verified]);
});

test('verified jobs are selected for Excel automatically', () => {
  assert.equal(selectedVerifiedJobs([verified])[verified.url].title, 'AI Engineer');
});

test('restored browser state removes legacy unverified jobs', () => {
  const restored = restoreJobSearchState(JSON.stringify({
    stage: 5,
    jobs: { jobs: [verified, { ...verified, url: '#', verification_status: 'unverified' }], total: 2 },
  }));
  assert.equal(restored.jobs.total, 1);
  assert.equal(restored.jobs.jobs[0].url, verified.url);
});

test('restored browser state excludes jobs already marked applied', () => {
  const restored = restoreJobSearchState(JSON.stringify({
    stage: 5,
    jobs: { jobs: [verified], total: 1 },
  }), [verified.url]);
  assert.equal(restored.jobs.total, 0);
});

test('Excel rows are valid even when optional job data is missing or long', () => {
  const row = buildJobExportRow({
    ...verified,
    company: 'Acme',
    description: 'x'.repeat(1500),
  });
  assert.equal(row.notes.length, 1000);
  assert.deepEqual(row.required_skills, []);
  assert.equal(row.resume_match_score, 0);
});
