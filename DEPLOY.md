# NeuroRoute — Deployment Guide

NeuroRoute supports two clean public deployment topologies with zero code changes:
1. **Single-Origin Docker Compose** (recommended: Nginx serves static frontend + proxies `/api/`, `/v1/`, and `/health` to FastAPI).
2. **Split Hosting** (e.g., Render / Fly backend + Vercel / Netlify static frontend using `VITE_API_BASE_URL` or host rewrite rules).

All embedding weights (`sentence-transformers/all-MiniLM-L6-v2` ONNX via FastEmbed) are baked into `backend/Dockerfile` at image build time (`FASTEMBED_CACHE_PATH=/app/fastembed_cache`) so public cold starts do not download models at runtime.

---

## Environment Variables (Names Only — Set Values in Host Dashboard or `.env`)

### Backend Runtime Variables (`docker-compose.yml` / Render / Fly)

| Variable Name | Purpose | Recommended Public Setting |
|---|---|---|
| `GOOGLE_AI_STUDIO_API_KEY` | Google Gemini free-tier API key (`x-goog-api-key` header) | Secret env var on host |
| `GROQ_API_KEY` | Groq API key (`llama`/`qwen`/`gpt-oss` + Whisper STT) | Secret env var on host |
| `OPENROUTER_API_KEY` | OpenRouter free-tier API key | Secret env var on host |
| `NEUROROUTE_ENV` | Runtime mode flag | `production` |
| `NEUROROUTE_CORS_ORIGINS` | Comma-separated strict CORS allow-list (`*` is stripped) | Your exact frontend origin URL (e.g., `https://your-app.vercel.app`) |
| `NEUROROUTE_API_KEY` | Optional shared Bearer / `X-API-Key` gateway secret | Non-empty random secret if restricting access |
| `NEUROROUTE_RATE_LIMIT_RPM` | Sliding-window per-IP requests per minute | `60` |
| `NEUROROUTE_DAILY_REQUEST_CAP` | Global daily request cap on metered execution routes | `500` |
| `NEUROROUTE_PER_IP_DAILY_CAP` | Per-IP daily request cap on metered execution routes | `150` |
| `NEUROROUTE_TRUSTED_PROXY_COUNT` | Reverse-proxy hops for `X-Forwarded-For` IP resolution | `1` behind Render/Fly/Nginx; `0` locally |
| `DATABASE_URL` | Async SQLite database URL | `sqlite+aiosqlite:////app/data/neuroroute.db` |
| `FASTEMBED_CACHE_PATH` | Baked ONNX embedding directory | `/app/fastembed_cache` |
| `PROVIDER_TIMEOUT_SECONDS` | Per-node upstream LLM timeout (seconds) | `30` |

> Never put provider API keys in `VITE_*` variables, git commits, docs, or client bundles. All upstream keys are read strictly on the backend.

### Frontend Build Variable (Split-Origin Hosts Only)

| Variable Name | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Empty string (`""`) for single-origin Nginx/rewrites; otherwise exact backend origin URL without trailing slash |

---

## Option A: Single-Origin Docker Compose

1. Create `.env` on the server (untracked by git) and populate your keys + `NEUROROUTE_CORS_ORIGINS` + `NEUROROUTE_TRUSTED_PROXY_COUNT`.
2. Build and start both containers:
   ```bash
   docker compose up -d --build
   ```
3. `frontend/nginx.conf` serves the SPA on port `80` (`5173` on host by default) with defensive security headers and proxies `/api/`, `/v1/`, and `/health` to `backend:8000`.
4. Verify `/health`:
   ```bash
   curl -i http://localhost:5173/health
   ```

## Option B: Split Hosting (Render Backend + Vercel / Host Rewrites Frontend)

1. **Backend (`backend/Dockerfile`)**:
   - Deploy repo root using `backend/Dockerfile` (`PORT=8000` or `--port $PORT`).
   - Mount a persistent disk at `/app/data` matching `DATABASE_URL=sqlite+aiosqlite:////app/data/neuroroute.db`.
   - Configure secret provider keys (`GOOGLE_AI_STUDIO_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`), `NEUROROUTE_ENV=production`, `NEUROROUTE_TRUSTED_PROXY_COUNT=1`, per-IP/daily rate caps, and set `NEUROROUTE_CORS_ORIGINS` strictly to your deployed frontend origin.
   - Set platform Health Check Path to `/health`.
2. **Frontend (`frontend/`)**:
   - Build command: `npm ci && npm run build` (Root Directory: `frontend`).
   - Either set `VITE_API_BASE_URL` to your deployed backend URL during build, OR configure host-level `/api/*`, `/v1/*`, `/health` rewrites to your backend host in front of `frontend/vercel.json` / reverse proxy.
3. **Verify Live & Replay Resilience in Incognito**:
   - Open the deployed URL in Chrome Incognito (desktop and `390px` mobile width).
   - Confirm `GET /health` returns HTTP `200`.
   - Submit a prompt (`What is 144 divided by 12?`). If upstream free-tier keys are omitted or rate-limited (`429`), Live Console automatically falls back to stored benchmark data flagged **`Replay: stored real runs`**.
