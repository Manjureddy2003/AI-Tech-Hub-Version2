# Automatic Job Discovery

## Runtime flow

1. The frontend posts the selected filters and the verified/final resume to `POST /api/v1/job-agent/search-jobs`.
2. The API checks recently verified records in `job_agent_job_postings`. These are populated first from the bundled verified company-source catalog and automatically discovered sources.
3. If fewer than five usable cached jobs exist, the service generates related-role and ATS-specific queries and uses SerpAPI for candidate discovery.
4. Candidate URLs are ranked so direct company and recognized ATS links win over aggregator links.
5. Jobs returned by official Greenhouse, Lever, Ashby and SmartRecruiters public feeds are verified from that structured feed. Other web-discovered candidates are fetched with protocol, DNS/IP, timeout and response-size controls.
6. The verifier requires an official ATS feed record or an individual job page, plus company, title, description, a safe apply URL and a non-expired vacancy.
7. Requirements are extracted deterministically with their source sentences.
8. Hard filters run before the deterministic resume match.
9. Verified sources and jobs are upserted automatically. Portal search links remain in the separate `source_urls` response field.
10. The UI displays verified vacancies and external exploration links in separate sections.

## Company source catalog

`backend/app/data/company_sources_seed.csv` contains the validated subset of the 100,000-company research workbook. Only unique HTTPS Greenhouse, Lever, Ashby and SmartRecruiters boards marked `ats_url_verified` are bundled; unsupported and unverified rows are excluded.

Import or update the catalog idempotently after deployment:

```bash
curl -X POST \
  -H "X-Job-Refresh-Token: $JOB_DISCOVERY_REFRESH_TOKEN" \
  https://YOUR_API/api/v1/job-agent/maintenance/import-source-catalog
```

Check source counts:

```bash
curl \
  -H "X-Job-Refresh-Token: $JOB_DISCOVERY_REFRESH_TOKEN" \
  https://YOUR_API/api/v1/job-agent/maintenance/source-stats
```

The import does not fetch 13,488 boards during a user request. The refresh endpoint processes bounded batches (`?limit=1..200`) and caches verified vacancies. When a user search cannot be filled from cache, five due boards are also claimed and refreshed in a concurrency-safe background task after the response is sent. Catalog-sourced vacancies are retained only when their published location is India-relevant. SerpAPI remains the live fallback when cached official-source jobs cannot fill a search.

## Configuration

Set these in deployment environment variables. Do not commit real values:

```env
SERPAPI_KEY=...
JOB_AGENT_DATABASE_URL=postgresql://...
JOB_AGENT_PERSISTENCE_ENABLED=true
JOB_DISCOVERY_REFRESH_TOKEN=long-random-secret
JOB_DISCOVERY_STALE_HOURS=12
JOB_DISCOVERY_MAX_QUERIES=8
```

Apply `backend/migrations/002_automatic_job_discovery.sql` when the deployment does not permit SQLAlchemy `metadata.create_all`.

## Scheduled refresh

Call the protected endpoint from a scheduler:

```bash
curl -X POST \
  -H "X-Job-Refresh-Token: $JOB_DISCOVERY_REFRESH_TOKEN" \
  "https://YOUR_API/api/v1/job-agent/maintenance/refresh-sources?limit=50"
```

The refresh worker uses public Greenhouse, Lever, Ashby and SmartRecruiters feeds where supported. Sources accumulate automatically from valid user searches. Failures increment a counter and temporarily disable a source after five consecutive failures.

## Local verification

```bash
python -m unittest backend.tests.test_resume_workflow
npm test
npm run build
```

## External constraints

- SerpAPI is used for discovery, not as proof that a vacancy is active.
- Some Workday and custom sites do not expose a public feed or block server-side access. Those jobs are displayed only when their individual public page can be verified.
- Official ATS feed results do not depend on fetching the JavaScript-heavy human-facing page again, which makes verification reliable from cloud deployments.
- The service does not bypass logins, CAPTCHAs, robots restrictions or anti-bot controls.
- Missing salary, dates, location or experience remain unspecified; they are not inferred.
- Semantic matching is behind the normalized/matching boundary but no embedding provider is required. The current production score is deterministic and evidence based.
