# Backend - FastAPI Resume Builder

This service receives resume data, optimizes it with Azure OpenAI, generates DOCX/PDF/PPTX files, and returns short-lived download URLs.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
uvicorn main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

## Deploy to Railway

1. Create a new Railway project and choose **Deploy from GitHub repo**.
2. Point Railway at the `backend` folder as the service root.
3. Railway will install from `requirements.txt` and start the app with `uvicorn main:app --host 0.0.0.0 --port ${PORT}` from `railway.json`.
4. Add these environment variables in Railway:
   - `APP_NAME`
   - `API_PREFIX=/api/v1`
   - `ALLOWED_ORIGINS`
   - `DOWNLOAD_TTL_SECONDS=600`
   - `JWT_SECRET_KEY`
   - `JWT_EXPIRY_MINUTES=10080`
   - `OPENAI_BASE_URL`
   - `OPENAI_API_KEY`
   - `OPENAI_MODEL`
   - `SERPAPI_KEY` (required for live job discovery)
   - `JOB_AGENT_DATABASE_URL` (recommended managed Postgres URL for verified-job caching)
   - `JOB_AGENT_PERSISTENCE_ENABLED=true`
   - `JOB_DISCOVERY_REFRESH_TOKEN`
5. After the first deploy, open `/api/v1/health` on the Railway domain to confirm the service is live.

For job search, also apply `migrations/002_automatic_job_discovery.sql` to the managed database and schedule `POST /api/v1/job-agent/maintenance/refresh-sources` with the refresh token. Official Greenhouse, Lever, Ashby and SmartRecruiters feeds are used when available; HTML verification is retained only for ordinary web-discovered job pages.

## Main endpoints

- `POST /api/v1/auth/signup`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/roadmaps/search`
- `POST /api/v1/resumes/generate`
- `POST /api/v1/resumes/parse`
- `POST /api/v1/chat`
- `GET /api/v1/download/{token}`
- `GET /api/v1/health`

## Storage model

- SQLite user storage for login accounts
- Temporary working files are created only during generation and deleted immediately
- Downloadable files are stored only in process memory with a short TTL and removed after first download

## Notes

- If Azure OpenAI is configured, the service uses it first. If not, the backend falls back to deterministic bullet polishing so the flow still works locally.
- DOCX-to-PDF conversion uses `docx2pdf` when the host supports Microsoft Word automation. Otherwise the backend automatically uses a ReportLab fallback PDF generator.
- For production, set a strong `JWT_SECRET_KEY`. SQLite is fine for MVP deployment, but managed Postgres is recommended later if you expect multiple instances or higher traffic.
- Roadmap PDFs are served from a manifest file at `backend/app/data/roadmaps_manifest.json`. Replace each placeholder Drive preview link with your real Google Drive file preview URL.
