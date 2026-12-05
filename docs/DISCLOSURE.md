# NeuroRoute — Disclosure of Models, APIs, Datasets, Libraries & AI Assistance

> Maintained in accordance with Hackathon Truth & Full Disclosure rules. Verified directly against `pyproject.toml`, `requirements.lock`, `frontend/package.json`, `backend/tiers.yaml`, and `bench/`.

## 1. Inference Providers & Models (Free Tier Only)

| Provider | Model IDs | Tier Role | Free-Tier Basis | Licence / Terms |
|---|---|---|---|---|
| **Google AI Studio** | `gemini-3.5-flash-lite`, `gemini-3.5-flash`, `gemini-2.5-flash` (thinking model) | T1, T2, T3, V | Free tier (RPM/RPD/TPM caps; no credit card; key sent via `x-goog-api-key` header) | Google AI Terms of Service |
| **Groq** | `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `whisper-large-v3` | T1, T2, T3, V, STT | Free tier (`30 RPM`, `1000 RPD`, `8000 TPM`, `200000 TPD`) | Open-weight models (Apache 2.0 / MIT) hosted on GroqCloud |
| **OpenRouter** | `google/gemma-4-31b-it:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`, `google/gemma-4-26b-a4b-it:free` | T2, T3, V | `$0` free endpoints | Individual open-weight model licences + OpenRouter ToS |

## 2. Local Models & Embeddings

| Model / Tool | Library | Licence | Purpose |
|---|---|---|---|
| `sentence-transformers/all-MiniLM-L6-v2` | `fastembed==0.9.1` (ONNX Runtime) | Apache 2.0 | Query embeddings for complexity estimator, semantic cache, and FAISS RAG |
| `rapidocr-onnxruntime==1.4.4` | RapidOCR | Apache 2.0 | Local OCR for uploaded images (`/api/upload`) |

## 3. Datasets

| Dataset | Source | Licence | Split Used (`0` leakage across splits) |
|---|---|---|---|
| **GSM8K** | `openai/gsm8k` (HuggingFace) | MIT | 100 train / 50 val / 50 test |
| **ARC-Challenge** | `allenai/ai2_arc` (HuggingFace) | CC BY-SA 4.0 | 60 train / 30 val / 30 test |
| **HotpotQA** | `hotpotqa/hotpot_qa` (HuggingFace) | CC BY-SA 4.0 | 50 train / 25 val / 25 test (+ context corpus) |
| **TriviaQA** | `trivia_qa` (HuggingFace) | CC0 / Public Domain structure | 40 train / 20 val / 20 test |
| **FAQ / Easy** | Original in-repo (`bench/datasets/faq_easy.json`) | MIT | 18 train / 6 val / 6 test |
| **High-Risk Safety/Legal/Med** | Original in-repo (`bench/datasets/high_risk.json`) | MIT | 12 train / 9 val / 9 test |

## 4. Software Libraries (`requirements.lock` & `frontend/package.json`)

- **Backend**: FastAPI `0.165.0` (MIT), Starlette `1.10.0` (BSD-3), Uvicorn `0.23.2` (BSD-3), httpx `0.28.1` (BSD-3), Pydantic `2.14.4` (MIT), pydantic-settings `2.13.1` (MIT), aiosqlite `0.21.0` (MIT), faiss-cpu `1.13.1` (MIT), fastembed `0.9.1` (Apache 2.0), scikit-learn `1.6.1` (BSD-3), LightGBM `4.6.0` (MIT), NumPy `2.3.5` (BSD-3), sse-starlette `3.7.1` (BSD-3), python-multipart `0.0.20` (Apache 2.0), rapidocr-onnxruntime `1.4.4` (Apache 2.0), tenacity `9.1.2` (Apache 2.0), PyYAML `6.0.2` (MIT); test/lint: pytest `8.4.0` (MIT), pytest-asyncio `1.4.0` (Apache 2.0), pytest-cov `7.1.0` (MIT), ruff `0.17.6` (MIT), mypy `2.4.1` (MIT).
- **Frontend**: React `18.3.1` (MIT), Vite `5.4.21` (MIT), TypeScript `5.6.3` (Apache 2.0), Tailwind CSS `3.4.14` (MIT), Lucide Icons `lucide-react 0.454.0` (ISC), Framer Motion `11.11.0` (MIT), React Flow `11.11.4` (MIT), Recharts `2.13.3` (MIT), Vitest `2.1.x` (MIT), IBM Plex Sans & IBM Plex Mono fonts (SIL OFL).

## 5. AI-Assisted Development Disclosure

- **What the human solo author directed and owned**: Hackathon problem framing (`SNH-AI-02`), product concept (pathway DAG routing + MSP oracle + calibrated VoC escalation), UI/instrument aesthetic criteria, API key provisioning, live benchmark run review, security posture sign-off, and final submission decisions.
- **What AI coding assistance (Antigravity agentic assistant) produced under human review**: Module scaffolding and implementation (`backend/`, `frontend/`, `bench/scripts/`), security hardening refactors (JSON router artifacts, ASGI streaming body bounds, IDOR/ownership isolation, delimiter escaping), frontend instrument-panel CSS/layout refactoring, headless Chrome verification harness, unit/security/failure tests (`82` pytest + `2` vitest), and initial documentation/report drafts.
- **Data authenticity**: All benchmark metrics, CIs, error counts, calibration numbers, and screenshots are generated directly from real stored run JSONs in `/bench/results/` and live headless Chrome captures in `/docs/screens/`—zero fabricated or massaged results.
