# VANTAGE

If you work in threat intelligence, geopolitical risk, or security operations, you already know the problem: the data you need is spread across dozens of sources, most of it unstructured, and by the time you've pulled it together manually the picture has moved on.

Vantage is a self-hosted intelligence platform that does the collection and correlation for you. It continuously ingests from 20+ open-source feeds — GDELT event streams, CISA KEV, MITRE ATT&CK, abuse.ch, OFAC/EU/UN sanctions, World Bank economic data, conflict trackers, commodity prices, and more — then runs NLP and ML across all of it to surface the connections: which bilateral relationships are deteriorating, where escalation patterns are forming, how cyber campaigns map to geopolitical tensions, which economies are under compound stress.

The result is a single dashboard where you can watch a situation develop across domains — a sanctions escalation that correlates with increased cyber activity against a sector, an economic stress spike in a country already showing conflict event acceleration, a narrative shift in state media that precedes a policy change.

Built for analysts and security teams who want their own intelligence capability without paying for a commercial platform or stitching together scripts. Runs on a single machine with Docker. No paid API keys required — everything works with free, public data.

## Get it running

```bash
cp .env.example .env        # API keys are optional — see below
docker compose up --build -d
```

That's it. Open http://localhost:3000 and wait a few minutes for the initial data load.

**No NVIDIA GPU?** Use the CPU-only override:
```bash
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up --build -d
```
Embeddings will be slower but everything works.

**Production deploy** (nginx frontend, multi-worker backend):
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Health check: `curl http://localhost:8000/health` returns DB and GPU status.

## What it does

The backend runs ~20 scheduled ingestion jobs that pull data continuously:

- **GDELT v2** — global event stream, updated every 15 minutes. CAMEO coded events with Goldstein scores, actor/country resolution.
- **50+ RSS feeds + Google News** — geopolitical news. Each article gets NER (spaCy), sentiment scoring, pressure tagging, and embedding (sentence-transformers).
- **CISA KEV + NVD + MITRE ATT&CK** — vulnerability and threat actor data.
- **abuse.ch** — Feodo C2 tracker, URLhaus, MalwareBazaar.
- **ransomware.live** — active ransomware group tracking.
- **World Bank** — GDP, inflation, unemployment, debt-to-GDP.
- **OFAC SDN / EU / UN** — sanctions lists, cross-referenced against country profiles.
- **UCDP** (or ACLED if you have a key) — armed conflict events.
- **ReliefWeb** — humanitarian situation reports.
- **Yahoo Finance** — oil, gold, gas, copper, wheat, corn, major currencies, VIX.
- **Wikidata** — entity enrichment for political leaders and organisations.

The analysis layer runs on top of all that:

- Bilateral tension index across 140+ country pairs (Goldstein scale + event volume)
- CAMEO escalation sequence detection (tracks event code trajectories between pairs)
- Escalation forecasting — multi-factor risk model covering conflict, sanctions, economic stress, news sentiment
- Economic stress index — GDP/inflation/debt/sanctions composite for 170 countries
- Cyber risk scoring by country, TTP-based attack campaign clustering
- Anomaly detection (Isolation Forest), narrative convergence (DBSCAN on embeddings)
- Cross-domain correlation — links between geopolitical events, economic shifts, and cyber activity

## Dashboard

Six tabs, each built around a different analytical question:

**OVERVIEW** — What's happening right now? Risk heatmap, commodity ticker, trending situations, conflict map.

**INTELLIGENCE** — How are countries relating to each other? Bilateral tensions, geopolitical network graph, sanctions impact, narrative convergence, entity knowledge graph.

**COMPARE** — How do these countries stack up? Side-by-side comparison of up to 6 countries across risk dimensions.

**SECURITY** — What's the cyber picture? Threat actors, CISA KEV vulns, attack campaign clusters by shared TTPs, sector risk matrix, cyber risk by country.

**FORECASTING** — Where is this heading? Escalation forecasts by country, CAMEO event sequences, economic stress index, global pressure landscape. All searchable by country.

**POLICY** — What are governments doing about it? Policy intelligence extraction, diplomatic signals, strategic assessments.

## Optional API keys

The platform works without any keys. These add extra coverage:

| Source | Env var | What you get |
|--------|---------|--------------|
| [AlienVault OTX](https://otx.alienvault.com) (free) | `VANTAGE_OTX_API_KEY` | Threat pulse data, additional IOCs |
| [VirusTotal](https://www.virustotal.com) | `VANTAGE_VT_API_KEY` | Livehunt notifications, file/URL analysis |
| [ACLED](https://acleddata.com) | `VANTAGE_ACLED_API_KEY` + `VANTAGE_ACLED_EMAIL` | Better conflict data (falls back to UCDP without it) |

Add keys to your `.env` file. See `.env.example` for all configurable settings including scheduling intervals and ML model choices.

## Architecture

Three containers: PostgreSQL 17, FastAPI backend (CUDA 12.6 or CPU), React frontend (Vite dev or nginx prod).

The backend does two things: serves the API and runs the scheduler. The scheduler fires ingestion and analysis jobs on configurable intervals (see `config.py`). First run seeds country data, conflict zones, diplomatic alignments, then kicks off all ingestion jobs sequentially.

ML stack: spaCy for NER, sentence-transformers (`all-MiniLM-L6-v2`) for embeddings, scikit-learn for anomaly detection and clustering, PyTorch for GPU-accelerated inference. The embedding model runs on GPU if available, CPU otherwise — no code changes needed.

Data model: ~32 PostgreSQL tables. Schema is created automatically on first boot via SQLAlchemy `create_all`. No migrations framework — if you're doing schema changes, it's a fresh DB or manual ALTER.

## Hardware

Works on anything that can run Docker. GPU is optional.

A machine with 8+ cores, 16GB RAM, and an NVIDIA GPU with 6GB+ VRAM will run everything comfortably. A 4-core/8GB machine without a GPU will work but embeddings will be slow on the first load.

## Troubleshooting

**Nothing shows on the dashboard** — First boot takes a few minutes to ingest data. Watch `docker compose logs -f backend` for progress. You'll see ingestion jobs completing one by one.

**Backend keeps restarting** — Check `docker compose logs backend | grep -i error`. Usually a DB connection race (the healthcheck should handle this, but sometimes the initial schema creation is slow).

**GPU not picking up** — You need `nvidia-container-toolkit` installed on the host. Or just use the CPU compose override.

**Blank page after editing frontend** — `docker compose restart frontend`. Vite's HMR cache gets stale sometimes.

**ransomware.live 429s** — Rate limiting. Harmless — it'll succeed on the next scheduled run.

## Project structure

```
backend/
  api/routes.py          — all API endpoints (~4000 lines, one file)
  analysis/              — ML and analytical engines
    bilateral_tension.py — country-pair tension index + sanctions impact
    geopolitical_intel.py — CAMEO escalation sequence detection
    economic_intel.py    — economic stress, trade disruption, sanctions analysis
    cyber_intel.py       — threat landscape, campaign clustering, cyber risk
    ml_engine.py         — forecasting, correlations, anomaly, narratives
    correlation.py       — cross-domain pattern detection
    anomaly.py           — Isolation Forest anomaly detection
    country_profiles.py  — composite country risk profiles
  ingestion/             — data source connectors and scheduler
    scheduler.py         — APScheduler job definitions + initial ingestion
    gdelt.py             — GDELT v2 event stream
    news_pipeline.py     — RSS/Google News ingestion + NLP
    cyber_feeds.py       — CISA, abuse.ch, OTX
    cyber_intel.py       — MITRE ATT&CK, ransomware.live, NVD, VT
    sanctions.py         — OFAC/EU/UN sanctions lists
    conflict_data.py     — ACLED/UCDP conflict events
    economic.py          — World Bank indicators
    fred_data.py         — commodity prices, currencies, VIX via yfinance
    reliefweb.py         — humanitarian reports
    ...
  models/                — SQLAlchemy ORM models
frontend/
  src/pages/Analysis.jsx — main analysis dashboard (~3000 lines)
  src/pages/             — country pages, explore, cyber, conflicts, etc.
config.py                — all settings with VANTAGE_ env prefix
docker-compose.yml       — default (GPU) compose
docker-compose.cpu.yml   — CPU-only override
docker-compose.prod.yml  — production override (nginx + workers)
```
