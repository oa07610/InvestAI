# InvestAI Public Showcase (Static)

This is a **fully separate** public-facing website for InvestAI.

- It does **not** call backend APIs.
- It does **not** trigger LLM/provider costs.
- It does **not** modify your existing `frontend/` or `backend/` runtime paths.

## Purpose

Explain the product publicly with:
- Architecture brief
- Workflow replay (from local JSON)
- Screenshots / optional video
- Input-output artifact samples

## Local Run

From repo root:

```bash
cd showcase-site
python3 -m http.server 4173
```

Open: `http://localhost:4173`

Note: Open over HTTP (not `file://`) so `fetch()` can load local JSON.

## Replace Placeholder Media

- Screenshots live in: `assets/screenshots/`
- Video path expected by page: `assets/video/investai-demo.mp4`

You can replace these files directly; no code changes needed if names stay the same.

## Data Files

- `data/architecture.json` — public architecture narrative + KPIs
- `data/workflow.json` — timeline + replay events
- `data/tour.json` — screenshot metadata
- `data/artifacts.json` — example input/output payloads

## Deploy (separate from main app)

Recommended: new Vercel project pointing to `showcase-site/` as root directory.

This keeps your private/live app deployment unchanged.

`vercel.json` is already included for SPA-style routing.
