# NeuroRoute SNH'26 Submission Deck (`/deck`)

Official presentation deliverables for **SpectoV National Hackathon 2026 (SNH'26)** — **AI Track**, Problem ID **`SNH-AI-02`** (`NeuroRoute: Self-Optimizing AI Inference Architecture`).

## Deliverables

- **[`NeuroRoute_SNH26.pdf`](NeuroRoute_SNH26.pdf)** *(Primary upload)* — 11-slide widescreen deck exported from native PowerPoint with embedded `IBM Plex Sans` and `IBM Plex Mono` fonts.
- **[`NeuroRoute_SNH26.pptx`](NeuroRoute_SNH26.pptx)** *(Editable source)* — Built programmatically via `python-pptx` using native editable tables, vector DAG shapes, real UI screenshots, and 300-DPI Matplotlib charts; includes speaker notes on all 11 slides and Fade slide transitions.
- **[`SOURCES.md`](SOURCES.md)** — Complete slide-by-slide provenance mapping every number, chart point, token count, latency, and hardware figure back to a tracked file or reproducible command.
- **[`build.py`](build.py)** & **[`assets.py`](assets.py)** — Deterministic build & chart/QR generation scripts.
- **`assets/`** — Bundled SIL OFL fonts (`assets/fonts/`), data-driven charts (`assets/charts/`), QR codes (`assets/qr_*.png`), and captured live UI screenshots (`assets/screens/`).
- **`qa/`** — `1920x1080` before/after QA inspection renders (`before_slide_*.png`, `final_slide_*.png`).

## How to Rebuild

### Prerequisites

- Python `3.11+` with packages: `python-pptx`, `matplotlib`, `qrcode`, `pillow`, `pyyaml`, `lxml`, `pymupdf` (`fitz`).
- Microsoft PowerPoint desktop (Windows COM automation used by `build.py` to export `.pdf` with bundled TTF fonts registered via `AddFontResourceW`). *(On Linux/macOS without PowerPoint, open `NeuroRoute_SNH26.pptx` in LibreOffice Impress and export to PDF after installing `assets/fonts/*.ttf`.)*

### Regenerate Everything

From repository root (`d:\SNH-AI-02-NeuroRoute`):

```bash
python deck/build.py
```

Running `deck/build.py`:
1. Regenerates `assets/charts/*.png` directly from `/bench/results/20261127_190408_6b2c8a5_B*_test.json` and `git log`, and regenerates `assets/qr_*.png`.
2. Registers `assets/fonts/*.ttf` (`IBM Plex Sans` & `IBM Plex Mono`) in Windows GDI.
3. Queries `neuroroute.db`, `/bench/artifacts/msp_labels.json`, `/bench/datasets/rag_corpus.json`, `/backend/tiers.yaml`, and `/bench/results/*.json`.
4. Builds `deck/NeuroRoute_SNH26.pptx`, exports `deck/NeuroRoute_SNH26.pdf` via PowerPoint COM, and renders `1920x1080` QA PNGs to `deck/qa/`.

## Data Sources per Slide

| Slide | Section | Primary Data Sources |
|---|---|---|
| S1 | 01 Basic Information | SNH-AI-02 spec, `README.md`, `docs/screens/after_console.png` (Opioid Triage `T3+V`) |
| S2 | 02 Problem & Context | `neuroroute.db` receipts `#42` (`719b7a965cba4f3b`) & `#38` (`26e89019f2ee4adb`), `bench/reports/SUMMARY.md` |
| S3 | 03 Solution Architecture | `backend/api/`, `backend/core/*`, `backend/nodes/*`, `neuroroute.db` (`#42`, `ui_mx65igh0`, `#38`) |
| S4 | 03 Hackathon Build & Stack | `git log --format=%ad --date=short`, `pyproject.toml`, `frontend/package.json`, `docs/DISCLOSURE.md` |
| S5 | 04 AI Approach & Components | `backend/core/{estimator,bandit,confidence}.py`, `backend/nodes/{retrieve,verify}.py`, `backend/api/routes/upload.py` |
| S6 | 05 Impact & Prior Art | `bench/results/20261127_190408_6b2c8a5_B*_test.json`, `bench/reports/SUMMARY.md`, `README.md` |
| S7 | 05 Demo Flow (6 Beats) | Live 6-beat demo sequence, `deck/assets/screens/s7_1_easy.png`, `docs/screens/after_console.png`, `deck/assets/screens/s7_4_arena.png` |
| S8 | AI Checklist 1/3 | `backend/tiers.yaml`, `bench/datasets/splits/*.jsonl`, `bench/artifacts/*.json`, isolated CPU timing script |
| S9 | AI Checklist 2/3 | `neuroroute.db` (`#42`, `ui_mx65igh0`, `#38`), `bench/results/20261127_190408_6b2c8a5_B*_test.json` |
| S10 | AI Checklist 3/3 | `backend/nodes/retrieve.py`, `bench/datasets/rag_corpus.json`, `backend/core/{confidence,controller,bandit}.py`, `backend/api/routes/upload.py` |
| S11 | Closing Links & Limits | Live app `neuroroute-snh26.netlify.app` (`qr_live_demo.png`), GitHub `SatyaPrakash252/NeuroRoute`, `docs/LIMITATIONS.md` |
