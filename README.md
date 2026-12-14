# Atom Marketing Suites

An AI-powered marketing platform for managing paid ads, social media, SEO, website performance, AI search visibility, analytics, and automations from one workspace.

## Product documentation

The public documentation is served at `/docs/` by the frontend. It includes a quickstart, feature guides, administrator guides, diagrams, search, deep links, and a live OpenAPI endpoint browser. In-app Help and Learn more links point to the relevant sections. The Docker frontend image builds it automatically. For a static host, run `node scripts/build-docs.mjs --with-mermaid` before publishing `public/`. Node.js 22+ is required for the documentation build. For offline text-only development use `node scripts/build-docs.mjs`; Mermaid source remains readable without the renderer. See [documentation contributor guide](docs/site/README.md).

## Architecture and production operations

See [Architecture, reliability and operations](docs/architecture-and-operations.md) for execution boundaries, telemetry, database safety and release gates. Before starting production, provision strong secrets and an HTTPS origin. Use DEBUG=true and localhost only for isolated development.

## Stack

- **Frontend (`public/`):** Vanilla HTML, CSS, and JavaScript using the Crowther Design System (`public/tokens.css`)
- **Backend (`backend/`):** Python FastAPI + SQLAlchemy (PostgreSQL in Docker, SQLite for local dev)
- **SEO & AI Visibility Engine:** Self-hosted [OpenSEO](https://github.com/every-app/open-seo) container (`ghcr.io/every-app/open-seo:latest`)
- **Reverse Proxy:** Nginx (`nginx.conf`)

---

## Quick Start (Docker)

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) running (Linux containers enabled)

### 1. Clone and configure environment
```powershell
git clone <YOUR_GITHUB_URL>
cd atom-marketing-suite
Copy-Item .env.docker.example .env
```

*(Optional)* Open `.env` and add:
- `DATAFORSEO_API_KEY` (Base64-encoded `login:password` from [DataForSEO](https://dataforseo.com)) or `TREG_API_TOKEN` ([treg.to](https://treg.to)) for live SEO data in OpenSEO
- `OPENROUTER_API_KEY` ([openrouter.ai](https://openrouter.ai/keys)) for live LLM responses in the AI Marketing Agent

### 2. Start all services
```powershell
docker compose up -d --build
```

### 3. Open the app
- **Atom Marketing Suites:** `http://localhost:3000`
- **FastAPI Docs:** `http://localhost:8001/docs`
- **OpenSEO (standalone UI):** `http://localhost:3001`

To stop the containers:
```powershell
docker compose down
```

---

## Local Development (Without Docker)

1. **Frontend:**
   ```powershell
   # Requires Node.js 22+; also builds the documentation.
   python serve_frontend.py
   ```
   Serves `public/` on `http://127.0.0.1:3000`; documentation is at `/docs/` and works before sign-in. Use `--without-mermaid` for an offline text build.

2. **Backend:**
   ```powershell
   cd backend
   Copy-Item .env.example .env
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8001
   ```

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routes (auth, dashboard, ads, social, seo, scan, agent)
│   │   ├── core/           # Config, database, session auth
│   │   ├── models/         # SQLAlchemy models
│   │   └── services/       # OpenSEO & website scan client
│   ├── Dockerfile
│   └── requirements.txt
├── public/
│   ├── css/tokens.css      # Design tokens
│   ├── js/                 # Shell state, AI agent, scan, core & platform modules
│   └── index.html          # Main application shell
├── docker-compose.yml      # postgres + open-seo + atom-api + atom-web
├── Dockerfile.frontend
├── nginx.conf
└── .env.docker.example
```

---

## Collaboration Guidelines

- Never commit `.env`, `backend/.env`, or `*.db` files (already listed in `.gitignore`).
- Work on a new branch for each feature or fix (`git checkout -b feature/your-feature`) and open a Pull Request to `main`.
