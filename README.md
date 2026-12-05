# AK Talent — Recruitment Platform

Full-stack recruitment platform built for [AK Talent](https://aktalent.com.br), a recruiting agency. It gives the internal team an admin area and a recruiter area to manage companies, jobs and candidates, and gives candidates their own area to build a profile and apply to jobs. AI features (Career AI and Recruiter AI) help candidates and recruiters with screening.

**Live:** [aktalent.com.br](https://aktalent.com.br)

## Architecture

| Layer | Technology | Hosting |
|---|---|---|
| Frontend | React + Vite | Vercel (global CDN) |
| API | FastAPI (Python 3.12), SQLAlchemy, JWT auth | Vercel serverless function, São Paulo region |
| Database | PostgreSQL | Neon (AWS sa-east-1) |
| Migrations | Alembic | Run manually, never on startup |
| Local dev | Docker Compose (PostgreSQL) | — |

## Highlights

| Feature | Details |
|---|---|
| Role-based areas | Admin, recruiter and candidate areas with JWT authentication |
| Approval workflow | Admin approves pending companies and job postings |
| AI assistance | Career AI and Recruiter AI powered by OpenAI (model configurable via env) |
| Security | Per-IP rate limiting on login, registration and public application endpoints; secrets only in Vercel env vars |
| Safe tooling | Idempotent seed and reset scripts that refuse to run outside a local database |
| CI/CD | Every push to main deploys frontend and API to production |

## Running locally

Start PostgreSQL with `docker compose up -d postgres`, then follow the setup steps in [backend/README.md](backend/README.md) (API on port 8000, docs at `/docs`) and run the frontend with `npm install && npm run dev` inside `frontend/` (port 5173).

Deployment guide: [DEPLOY.md](DEPLOY.md)

## Author

Built by [Patric Cecilio](https://www.linkedin.com/in/patric-cecilio-218418245) — Founder & Full-Stack Engineer at [AppIntelli](https://appintelli.com.br).
