# InvestAI

> Multi-agent investment advisor that reads a bank statement and builds a portfolio around your actual cash flow.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-online-success?style=flat-square&logo=render&logoColor=white)](https://balanceai-7wtt.onrender.com/)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square)
![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging%20Face-FFD21E?style=flat-square&logo=huggingface&logoColor=black)

## What it does

Most retail investors get generic advice that ignores what their money is actually doing. InvestAI reads a raw bank statement, pulls out income and spending patterns, and builds a portfolio that respects the user's real constraints.

It runs as a multi-agent pipeline: separate agents handle extraction, analysis, and allocation, and they validate each other's output before anything reaches the user. The final allocation comes with the reasoning behind it, so it's explainable instead of a black box.

## Demo

**▶️ Live showcase: [balanceai-7wtt.onrender.com](https://balanceai-7wtt.onrender.com/)**

> Hosted on Render's free tier, so the first request may take ~30 seconds to wake the service.

<!-- Add a screenshot or short GIF. Put the file in docs/ and uncomment the line below. -->
<!-- ![InvestAI walkthrough](docs/demo.gif) -->

## How it works

1. **Statement parsing** — extracts transactions, income, and recurring spend from an uploaded statement.
2. **Profile agent** — turns raw transactions into a cash-flow profile and risk envelope.
3. **Allocation agent** — proposes an allocation that fits the available surplus and constraints.
4. **Validation agent** — checks the allocation against the profile and flags anything inconsistent before it's shown.

## Stack

Python · LangGraph (agent orchestration) · LangChain · an LLM backend (Hugging Face / API) · PyTorch.

## Results

This is a working demonstration, not a benchmarked system — it hasn't been
evaluated on a labelled held-out set, so I'm not reporting an accuracy figure I
can't yet stand behind. What's verifiable from the code:

- **Deterministic safety rails.** Halal screening and final portfolio validation
  run with **zero LLM calls**. Every allocation must sum to 100% (±0.5%) and stay
  within per-risk-band caps (e.g. a *moderate* profile allows max 60% equity /
  min 5% cash). If the LLM's proposal violates a constraint the system
  auto-repairs it, and if that fails it falls back to a precomputed heuristic
  portfolio — the model cannot bypass these checks.
- **4-agent pipeline.** Profiler → Researcher → Halal Screener → Builder, each
  with a single responsibility and validated data contracts between them.
- **End-to-end latency** of roughly **15–45 seconds** per recommendation,
  dominated by LLM response time.

_Next step: a labelled evaluation (statement-parsing accuracy and validation
catch-rate on a held-out set). Those numbers will be added here once measured._

## Running it

```bash
git clone https://github.com/oa07610/InvestAI.git
cd InvestAI
pip install -r requirements.txt
cp .env.example .env   # add your model/API keys here — never commit the real .env
python app.py
```

## Notes

Built as a demonstration of multi-agent design, not financial advice. MIT licensed.
