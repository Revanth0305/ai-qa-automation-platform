# TestPilot QA — AI-Assisted QA Automation Platform

> **Live Demo:** [testpilot-qa-8y7y.netlify.app](https://testpilot-qa-8y7y.netlify.app) · **API:** [testpilot-qa-api-production.up.railway.app](https://testpilot-qa-api-production.up.railway.app) · **Swagger Docs:** [/docs](https://testpilot-qa-api-production.up.railway.app/docs)
>
> *Includes a built-in ShopFlow Demo Target with live fault injection — run real Playwright Chromium UI tests & httpx API checks, catch injected bugs with full-page screenshots, and export HTML / JUnit XML reports.*

End-to-end QA automation workbench combining a **Playwright headless Chromium UI runner**, an **httpx multi-assertion API runner**, an **AI-assisted requirement → test case generator**, a built-in **ShopFlow Demo Target with live Fault Injection**, failure screenshot capture, root-cause triage, and CI/CD exports (HTML, JUnit XML, JSON, CSV, GitHub Actions YAML, Pytest).

---

## Architecture

- **Backend**: Python 3.11+, FastAPI, Playwright (headless Chromium), `httpx`, Pytest, SQLAlchemy (SQLite local / PostgreSQL ready)
- **Frontend**: React 18, TypeScript, Vite, Recharts, Lucide Icons, Vitest
- **Zero paid APIs required**: Deterministic offline rule/NLP requirement parser + OpenAPI 3.0 generator, with optional `GEMINI_API_KEY` / `OPENAI_API_KEY` upgrade hooks.
- **Security**: SSRF-safe target URL guard blocking loopback, private RFC1918 ranges, link-local / cloud metadata IPs (`169.254.169.254`), embedded credentials, and non-HTTP schemes while allowing the built-in `/shopflow` target.

---

## Core Features

1. **Built-in ShopFlow Demo Target (`/shopflow`) with Fault Injection**
   - Realistic login, catalog search, cart/coupon math (`SAVE10`), checkout, and protected REST APIs.
   - Toggle live bugs from the QA Dashboard:
     - `broken_checkout` — throws a real JS `console.error` and leaves the submit button unresponsive.
     - `invalid_discount` — `SAVE10` adds a +10% surcharge instead of subtracting 10%.
     - `order_500` — simulates a payment gateway HTTP `500` failure.
     - `slow_api` — injects configurable latency to trip `< 500 ms` SLA checks.
     - `missing_validation` — accepts empty checkout fields silently.
     - `broken_search` — returns empty search results.
2. **AI Requirement → Test Case Generator**
   - Accepts user stories, feature specs, acceptance criteria, or OpenAPI JSON.
   - Generates structured **Positive**, **Negative**, **Boundary**, and **Security** cases with P0–P2 priorities, editable steps/assertions, and bulk save into executable suites.
3. **Automated UI Runner (Playwright)**
   - Runs headless Chromium steps (`goto`, `fill`, `click`, `select`, `press`, `assert_visible`, `assert_text`, `assert_url`, `assert_console_clean`).
   - Captures **full-page PNG failure screenshots** automatically with inline preview and click-to-zoom lightbox.
4. **Automated API Runner (`httpx`)**
   - Assertions: `status_code`, `response_time_ms` SLA, `json_exists`, `json_equals`, `json_type`, `json_contains`, `header_exists`/`contains`/`equals`, `body_contains`/`not_contains`.
   - Formatted request/response diff snapshots on failure.
5. **Analytics, Triage & CI/CD Exports**
   - Dashboard KPIs, Recharts trends, duration breakdown, priority failures, and automatic **flaky test detection**.
   - Root-cause triage queue (`BUG` / `FLAKY` / `ENV` / `RESOLVED`).
   - Downloads: **Standalone HTML Report** (base64-embedded screenshots), **JUnit XML**, **JSON**, **CSV**, plus ready-to-copy **GitHub Actions `.yml`** and **Pytest** snippets.

---

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows (or source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python -m playwright install chromium
uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```bash
pytest -v
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Run frontend tests & production build:
```bash
npm test
npm run build
```

---

## Deployment ($0 Idle)

- **Backend (Railway)**: Uses `backend/Dockerfile` + `backend/railway.json` with `"sleepApplication": true`. Optionally attach Railway PostgreSQL (`DATABASE_URL`).
- **Frontend (Netlify)**: Uses root `netlify.toml` (`base = "frontend"`, `publish = "dist"`, SPA redirect). Set `VITE_API_URL` to your Railway backend URL.
