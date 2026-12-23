# VANTAGE

A self-hosted geopolitical and cyber intelligence platform. Ingests 20+ open-source feeds, runs NLP and ML across all of them, and correlates events across domains - so you can see a sanctions escalation, a spike in cyber activity, and an economic stress signal as one connected picture instead of three separate alerts.

![Dashboard](docs/screenshot.png)

## Why this exists

The data is public. GDELT publishes global event streams every 15 minutes. CISA publishes exploited vulnerabilities daily. The World Bank, OFAC, ACLED, abuse.ch, ReliefWeb - all free, all machine-readable, all updating continuously.

The problem has never been access. It's that no single analyst can watch 20 feeds, run entity extraction on thousands of articles, cluster narratives, score bilateral tensions, detect anomalies, and cross-correlate it all before the picture shifts again.

Vantage does the plumbing. You do the thinking.

## Get it running

```bash
git clone https://github.com/wrightfdante/vantage.git
cd vantage
cp .env.example .env
docker compose up --build -d
```

Open `http://localhost:3000`. The dashboard populates in about 60-90 seconds. Full NLP enrichment runs in the background over the next few minutes.

**No NVIDIA GPU?**
```bash
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up --build -d
```

**Production (nginx + multi-worker):**
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Health check: `curl http://localhost:8000/health`

## Data pipeline

Everything flows through four stages: collect raw data, extract structure, analyse patterns, then correlate across domains.

```mermaid
flowchart TD
    subgraph COLLECT["Phase 1 - Collect"]
        GDELT[GDELT v2 Event Stream]
        NEWS[50+ RSS Feeds + Google News]
        CYBER[CISA KEV / abuse.ch / OTX]
        MITRE[MITRE ATT&CK / NVD]
        RANSOM[ransomware.live]
        ECON[World Bank / Yahoo Finance]
        SANCTIONS[OFAC / EU / UN Sanctions]
        CONFLICT[ACLED / UCDP Conflict Events]
        RELIEF[ReliefWeb Reports]
        WIKI[Wikidata Enrichment]
    end

    subgraph NLP["Phase 2 - Extract & Enrich"]
        NER[Named Entity Recognition<br/><i>spaCy en_core_web_sm</i>]
        SENT[Sentiment & Pressure Scoring]
        EMB[Semantic Embeddings<br/><i>all-MiniLM-L6-v2 on GPU</i>]
        CAMEO[CAMEO Event Coding<br/><i>Goldstein scale scoring</i>]
        ENTITY[Entity Resolution<br/><i>Leaders, orgs, locations</i>]
    end

    subgraph ML["Phase 3 - Analyse"]
        TENSION[Bilateral Tension Index<br/><i>140+ country pairs</i>]
        ESCALATION[Escalation Sequence Detection<br/><i>CAMEO trajectory tracking</i>]
        ANOMALY[Anomaly Detection<br/><i>Isolation Forest</i>]
        CLUSTER[Narrative Clustering<br/><i>DBSCAN on embeddings</i>]
        STRESS[Economic Stress Index<br/><i>GDP / inflation / debt / sanctions</i>]
        CYBERRISK[Cyber Risk Scoring<br/><i>TTP campaign clustering</i>]
        FORECAST[Escalation Forecasting<br/><i>Multi-factor risk model</i>]
    end

    subgraph CORRELATE["Phase 4 - Correlate"]
        XDOMAIN[Cross-Domain Correlation Engine]
        PROFILES[Country Risk Profiles]
        POLICY[Policy Signal Extraction]
    end

    COLLECT --> NLP --> ML --> CORRELATE

    CORRELATE --> DASH[Dashboard + API]
```

## What's on the dashboard

Six views, each built around a different question:

| Tab | Question it answers |
|-----|-------------------|
| **Overview** | What's happening right now? Global risk heatmap, live stats, trending situations, commodity ticker |
| **Intelligence** | How are countries relating to each other? Bilateral tensions, network graph, sanctions impact, narrative convergence |
| **Compare** | How do these countries stack up? Side-by-side comparison across risk dimensions (up to 6 countries) |
| **Security** | What's the cyber picture? Threat actors, KEV vulns, TTP-based campaign clusters, sector risk matrix |
| **Forecasting** | Where is this heading? Escalation forecasts, CAMEO event sequences, economic stress trends |
| **Policy** | What are governments doing about it? Diplomatic signals, policy extraction, strategic assessments |

## Data sources

All free. No paid API keys required.

| Source | Update frequency | What it provides |
|--------|-----------------|------------------|
| GDELT v2 | 15 min | Global event stream - CAMEO coded events with Goldstein scores, actor/country resolution |
| RSS + Google News | 30 min | Geopolitical news articles from 50+ feeds |
| CISA KEV | Daily | Known exploited vulnerabilities |
| NVD | Daily | CVE details and severity scores |
| MITRE ATT&CK | 2 hrs | Threat actor TTPs and campaign mapping |
| abuse.ch | 1 hr | Feodo C2 tracker, URLhaus, MalwareBazaar |
| ransomware.live | 1 hr | Active ransomware group tracking |
| OFAC / EU / UN | Daily | Sanctions lists, cross-referenced against country profiles |
| World Bank | Daily | GDP, inflation, unemployment, debt-to-GDP for 170+ countries |
| Yahoo Finance | 4 hrs | Oil, gold, gas, copper, wheat, corn, major currencies, VIX |
| ACLED / UCDP | Daily | Armed conflict events (ACLED requires free API key, UCDP is the fallback) |
| ReliefWeb | 2 hrs | Humanitarian situation reports |
| Wikidata | Daily | Entity enrichment for political leaders and organisations |

## Optional API keys

The platform works without any keys. These add extra coverage if you have them:

| Source | Env var | What you get |
|--------|---------|--------------|
| [AlienVault OTX](https://otx.alienvault.com) (free) | `VANTAGE_OTX_API_KEY` | Threat pulse data, additional IOCs |
| [VirusTotal](https://www.virustotal.com) | `VANTAGE_VT_API_KEY` | Livehunt notifications, file/URL analysis |
| [ACLED](https://acleddata.com) | `VANTAGE_ACLED_API_KEY` + `VANTAGE_ACLED_EMAIL` | Better conflict data (falls back to UCDP) |

## Architecture

Three containers: **PostgreSQL 17**, **FastAPI backend** (CUDA 12.6 or CPU), **React frontend** (Vite dev or nginx prod).

The backend serves the REST API and runs an APScheduler instance with 25+ recurring jobs. On first boot, it seeds reference data (countries, conflict zones, diplomatic alignments, political leaders), fetches all sources concurrently, runs a quick analysis pass, then hands off to the scheduler for continuous NLP and deep analysis.

**ML stack:** spaCy for NER, sentence-transformers (`all-MiniLM-L6-v2`) for embeddings, scikit-learn for anomaly detection and clustering, PyTorch for GPU-accelerated inference. The embedding model runs on GPU if available, CPU otherwise - no config changes needed.

**Data model:** ~32 PostgreSQL tables, auto-created on first boot via SQLAlchemy. No migration framework - it's a fresh DB or manual ALTER.

## Hardware

Works on anything that runs Docker. GPU is optional.

| | Comfortable | Minimum |
|-|-------------|---------|
| CPU | 8+ cores | 4 cores |
| RAM | 16 GB | 8 GB |
| GPU | NVIDIA 6GB+ VRAM | None (CPU fallback) |

## Troubleshooting

**Dashboard empty on first load** - Wait 60-90 seconds. Watch progress with `docker compose logs -f backend`.

**Backend restarting** - Usually a DB connection race. Check `docker compose logs backend | grep -i error`. The healthcheck retries handle most cases.

**GPU not detected** - Install `nvidia-container-toolkit` on the host, or use the CPU compose override.

**ransomware.live 429s** - Rate limiting. Harmless - succeeds on the next scheduled run.

## Project layout

```
backend/
  api/routes.py            - REST API endpoints
  analysis/                - ML and analytical engines
    bilateral_tension.py   - country-pair tension index
    geopolitical_intel.py  - CAMEO escalation detection
    economic_intel.py      - economic stress analysis
    cyber_intel.py         - threat landscape, campaign clustering
    ml_engine.py           - forecasting, correlations, anomalies
    correlation.py         - cross-domain pattern detection
    anomaly.py             - Isolation Forest
    country_profiles.py    - composite risk profiles
  ingestion/               - data source connectors
    scheduler.py           - APScheduler job definitions
    gdelt.py, news_pipeline.py, cyber_feeds.py, sanctions.py,
    conflict_data.py, economic.py, fred_data.py, reliefweb.py, ...
  models/                  - SQLAlchemy ORM (~32 tables)
frontend/
  src/App.jsx              - main layout and routing
  src/pages/               - dashboard views
config.py                  - all settings (VANTAGE_ env prefix)
docker-compose.yml         - default (GPU)
docker-compose.cpu.yml     - CPU-only override
docker-compose.prod.yml    - production override
```
