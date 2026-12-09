# CareerPath AI + Empowering Careers Resume Builder

A Vercel-ready React + Vite + Tailwind frontend paired with a FastAPI backend for generating ATS-optimized resumes with Azure OpenAI.

## What is included

- Modern SaaS landing page for **CareerPath AI**
- Live **Resume Builder** section wired for backend integration
- FastAPI backend for resume generation
- FastAPI auth with SQLite-backed login and JWT sessions
- Azure OpenAI integration with deterministic fallback formatting
- DOCX template rendering with `python-docx`
- PDF generation via `docx2pdf` when available, with ReportLab fallback
- PPTX generation with `python-pptx`
- Stateless, short-lived in-memory download URLs
- SQLite user storage for login, plus short-lived generated file storage

## Project structure

```text
careerpath-ai-saas/
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   │   ├── health.py
│   │   │   └── resume.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── models/
│   │   │   └── resume.py
│   │   ├── services/
│   │   │   ├── ai_optimizer.py
│   │   │   ├── file_store.py
│   │   │   ├── resume_builder.py
│   │   │   └── template_renderer.py
│   │   └── templates/
│   │       └── resume_template.docx
│   ├── scripts/
│   │   └── create_resume_template.py
│   ├── .env.example
│   ├── README.md
│   ├── main.py
│   └── requirements.txt
├── public/
├── src/
│   ├── components/
│   │   ├── ResumeBuilderSection.jsx
│   │   └── ...other landing page components
│   ├── pages/
│   │   └── Home.jsx
│   ├── App.jsx
│   ├── index.css
│   └── main.jsx
├── main.py
├── package.json
├── vite.config.js
└── vercel.json
```

## Frontend - run locally

```bash
npm install
npm run dev
```

The frontend runs on `http://localhost:5173` by default.

Set the frontend API target in `.env`:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Backend - run locally

Create and activate a virtual environment, then install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

Run the API from the repository root exactly as requested:

```bash
uvicorn main:app --reload
```

Backend endpoints:

- `POST /api/v1/auth/signup`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `GET /api/v1/health`
- `POST /api/v1/chat`
- `POST /api/v1/resumes/parse`
- `POST /api/v1/resumes/generate`
- `GET /api/v1/download/{token}`

## FastAPI request example

```json
{
  "name": "John Doe",
  "email": "john@gmail.com",
  "phone": "1234567890",
  "summary": "AI Engineer with experience in LLM applications",
  "skills": ["Python", "React", "SQL"],
  "experience": [
    {
      "company": "Capco",
      "role": "AI Engineer",
      "description": "Built enterprise AI chatbot"
    }
  ],
  "projects": [
    {
      "name": "Resume Analyzer",
      "description": "LLM based resume evaluation system"
    }
  ],
  "education": [
    {
      "degree": "B.Tech AI",
      "university": "XYZ University"
    }
  ]
}
```

## Frontend deployment on Vercel

This repository root is already configured for a static Vite deploy.

```bash
npm install
npm run build
vercel
vercel --prod
```

## Recommended production split

- **Frontend:** Vercel
- **Backend:** Azure App Service / Render / Railway / VM / container platform
- **Model provider:** Azure OpenAI
- **Auth storage:** SQLite for MVP deployment, upgradeable to Postgres later

## Important implementation notes

- The backend keeps generated files only in **process memory** and removes them after download or TTL expiry.
- Temporary local files are created only during generation so libraries like `docx2pdf` can operate, then removed immediately.
- If Azure OpenAI credentials are not configured, the backend still works locally using the deterministic fallback formatter.
- The frontend Resume Builder section already posts to the FastAPI API and displays the returned download URLs.

# AI-Tech-Hub-Version2
