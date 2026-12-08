# NeuroRoute — Deployment Guide

NeuroRoute supports two clean public deployment topologies with zero code changes:
1. **Single-Origin Docker Compose** (recommended: Nginx serves static frontend + proxies `/api/`, `/v1/`, and `/health` to FastAPI).
2. **Split Hosting** (e.g., Render / Fly backend + Vercel / Netlify static frontend using `VITE_API_BASE_URL` or host rewrite rules).

The lightweight production container (`backend/requirements-prod.txt`) bakes the `23 MB` INT8-quantized `all-MiniLM-L6-v2` ONNX model + tokenizer (`NEUROROUTE_MINILM_DIR=/app/minilm_q8`) and precomputed `992`-passage NumPy vectors (`bench/artifacts/rag_vectors.npy`) into `backend/Dockerfile` at image build time so public cold starts require zero runtime model downloads and fit well under `512 MB` RAM.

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
| `NEUROROUTE_MINILM_DIR` | Baked INT8 ONNX MiniLM embedding directory | `/app/minilm_q8` |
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

## Option B: Split Hosting (Render / Railway Backend + Netlify / Vercel Frontend)

1. **Backend (`render.yaml` / `backend/Dockerfile`)**:
   - **Render**: Create a new **Blueprint** from `SatyaPrakash252/NeuroRoute` (`render.yaml` configures `backend/Dockerfile`, `$PORT` binding, baked INT8 MiniLM weights, `/health` check, and safe public caps). Using `requirements-prod.txt`, `23 MB` INT8 ONNX MiniLM, and NumPy cosine search brings measured `TestClient` RSS to `~154 MB` peak (`512 MB` Free Tier safe; vs `329.9 MB` legacy FP32 + FAISS). On paid/disk tiers you can mount `/app/data` and point `DATABASE_URL=sqlite+aiosqlite:////app/data/neuroroute.db`.
   - **Railway**: Deploy from GitHub using `backend/Dockerfile` (`PORT` auto-injected, healthcheck `/health`).
   - Configure secret provider keys (`GOOGLE_AI_STUDIO_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`), `NEUROROUTE_ENV=production`, `NEUROROUTE_TRUSTED_PROXY_COUNT=1`, per-IP/daily rate caps, and set `NEUROROUTE_CORS_ORIGINS` strictly to your deployed frontend origin (no trailing slash).
2. **Frontend (`netlify.toml` / `frontend/vercel.json`)**:
   - **Netlify**: Included `netlify.toml` sets `base = "frontend"`, `command = "npm run build"`, `publish = "dist"`, SPA rewrite (`/* -> /index.html`), and CSP (`connect-src 'self' https:`). Set **`VITE_API_BASE_URL`** (Build scope) in Netlify UI/CLI to your deployed backend URL (e.g., `https://neuroroute-api.onrender.com`, no trailing slash) and redeploy.
   - **Vercel**: Build command `npm ci && npm run build` (Root Directory: `frontend`), setting `VITE_API_BASE_URL` cleanly.
   - Never set `VITE_API_BASE_URL` inside committed `netlify.toml` (TOML env values override UI settings) and never store provider API keys in `VITE_*` variables.
3. **Verify Live & Replay Resilience in Incognito**:
   - Open the deployed URL in Chrome Incognito (desktop and `390px` mobile width).
   - Confirm `GET /health` returns HTTP `200`.
   - Submit a prompt (`What is 144 divided by 12?`). If upstream free-tier keys are omitted or rate-limited (`429`), Live Console automatically falls back to stored benchmark data flagged **`Replay: stored real runs`**.
