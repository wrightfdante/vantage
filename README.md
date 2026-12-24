# VANTAGE

I got tired of flipping between 30 tabs to keep track of what's going on in the world. GDELT, CISA, abuse.ch, OFAC, Al Jazeera, RT, SCMP, 90+ RSS feeds, commodity prices, conflict trackers -- all free, all updating constantly, none of them talking to each other.

So I built this. It pulls everything into one place, runs NLP and ML over it, and surfaces the connections: which bilateral relationships are deteriorating, where cyber campaigns correlate with geopolitical tensions, which economies are under compound stress, what narratives are converging across sources.

It's a personal intelligence dashboard. Not a product, not a startup -- just a tool I wanted that didn't exist at a price I'd pay.

![Dashboard](docs/screenshot.png)

## Setup

```bash
git clone https://github.com/wrightfdante/vantage.git
cd vantage
cp .env.example .env
docker compose up --build -d
```

Dashboard at `http://localhost:3000`. Default login: `admin` / `admin`. Raw data populates in a few minutes, full NLP enrichment and analysis runs in the background over the next 10-15 minutes.

No NVIDIA GPU? Use the CPU override:
```bash
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up --build -d
```

Health check: `curl http://localhost:8000/health`

## What it ingests

Everything runs on free public data. No API keys needed out of the box.

**News (90+ feeds, balanced global)**
BBC, Al Jazeera, France24, DW, Global Times, SCMP, TASS, Anadolu Agency, Middle East Eye, The Hindu, NHK, Straits Times, Korea Herald, NYT, Guardian, Washington Post, Times of India, Japan Times, Bangkok Post, AP (mirror), VOA, plus defense (Defense News, Breaking Defense, Naval News), cyber (BleepingComputer, Krebs, Dark Reading, CISA, The Record), finance (Bloomberg, FT, CNBC, Economist), humanitarian (ReliefWeb, UN News, UNICEF, WHO), and policy/think-tank feeds (Brookings, Carnegie, Crisis Group, Foreign Affairs). 80+ Google News rotating search queries cover every major hotspot and theme.

**Structured data**
- GDELT v2 -- global event stream every 15 min, CAMEO coded with Goldstein scores
- CISA KEV + NVD -- exploited vulnerabilities and CVE data
- MITRE ATT&CK -- threat actor TTPs
- abuse.ch -- Feodo C2, URLhaus, MalwareBazaar
- ransomware.live -- active ransomware group tracking
- OFAC / EU / UN -- sanctions lists for 29,000+ entities
- World Bank -- GDP, inflation, unemployment, debt-to-GDP (170+ countries)
- Yahoo Finance -- oil, gold, gas, copper, wheat, corn, currencies, VIX
- ACLED / UCDP -- armed conflict events
- ReliefWeb -- humanitarian reports
- Wikidata -- entity enrichment for leaders and organisations

## Data pipeline

```mermaid
flowchart TD
    subgraph COLLECT["Collect"]
        GDELT[GDELT v2]
        NEWS[90+ RSS / Google News]
        CYBER[CISA / abuse.ch / MITRE]
        ECON[World Bank / Yahoo Finance]
        SANCTIONS[OFAC / EU / UN]
        CONFLICT[ACLED / UCDP]
        OTHER[ReliefWeb / Wikidata / ransomware.live]
    end

    subgraph NLP["Extract"]
        NER[NER via spaCy]
        SENT[Sentiment + Pressure Scoring]
        EMB[Embeddings via sentence-transformers]
        CAMEO[CAMEO Event Coding]
        ENTITY[Entity Resolution]
    end

    subgraph ML["Analyse"]
        TENSION[Bilateral Tension Index]
        ESCALATION[Escalation Sequence Detection]
        ANOMALY[Anomaly Detection]
        CLUSTER[Narrative Clustering]
        STRESS[Economic Stress Index]
        CYBERRISK[Cyber Risk Scoring]
        FORECAST[Escalation Forecasting]
    end

    subgraph CORRELATE["Correlate"]
        XDOMAIN[Cross-Domain Correlation]
        PROFILES[Country Risk Profiles]
        POLICY[Policy Signal Extraction]
    end

    COLLECT --> NLP --> ML --> CORRELATE --> DASH[Dashboard + API]
```

## Dashboard

Six tabs:

- **Overview** -- risk heatmap, live stats, trending situations, commodity ticker
- **Intelligence** -- bilateral tensions, geopolitical network graph, sanctions impact, narrative convergence
- **Compare** -- side-by-side country comparison across risk dimensions
- **Security** -- threat actors, KEV vulns, TTP campaign clusters, sector risk matrix
- **Forecasting** -- escalation forecasts, CAMEO event sequences, economic stress
- **Policy** -- diplomatic signals, policy extraction, strategic assessments

## Optional API keys

Everything works without keys. These add extra coverage:

| Source | Env var | Adds |
|--------|---------|------|
| [AlienVault OTX](https://otx.alienvault.com) | `VANTAGE_OTX_API_KEY` | Threat pulse data, IOCs |
| [VirusTotal](https://www.virustotal.com) | `VANTAGE_VT_API_KEY` | Livehunt, file/URL analysis |
| [ACLED](https://acleddata.com) | `VANTAGE_ACLED_API_KEY` + `VANTAGE_ACLED_EMAIL` | Better conflict data |
| [UCDP](https://ucdp.uu.se) | `VANTAGE_UCDP_API_TOKEN` | Conflict events (ACLED fallback) |

## Architecture

Three containers: PostgreSQL 17, FastAPI backend (CUDA 12.6 or CPU), React frontend (Vite).

The backend serves the API and runs 27 scheduled jobs via APScheduler. First boot seeds reference data, fetches all sources in batches, runs initial NLP/ML analysis, then the scheduler takes over for continuous updates. The scheduler is deferred until the initial ingestion completes to avoid duplicate work.

ML: spaCy NER, sentence-transformers (all-MiniLM-L6-v2) for embeddings, scikit-learn for anomaly detection and clustering. GPU accelerated if available, CPU otherwise.

34 PostgreSQL tables, auto-created on boot. No migrations -- fresh DB or manual ALTER.

## Hardware

Runs on anything with Docker. GPU optional.

Comfortable: 8+ cores, 16GB RAM, NVIDIA 6GB+ VRAM.
Minimum: 4 cores, 8GB RAM, no GPU (embeddings will be slower).

The backend container is capped at 12GB to prevent WSL2/Docker memory ballooning.

## Troubleshooting

- **Dashboard empty** -- initial ingestion takes a few minutes, watch `docker compose logs -f backend`
- **Backend restarting** -- DB connection race, healthcheck retries handle it (5 min grace period)
- **No GPU** -- install `nvidia-container-toolkit` or use the CPU compose override
- **429 errors** -- rate limiting from upstream APIs, resolves on next scheduled run
