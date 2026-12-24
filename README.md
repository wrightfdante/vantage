# VANTAGE

I got tired of flipping between 30 tabs to keep track of what's going on in the world. GDELT, CISA, abuse.ch, OFAC, Al Jazeera, SCMP, 90+ RSS feeds, commodity prices, conflict trackers -- all free, all updating constantly, none of them talking to each other.

So I built this. It pulls everything into one place, runs NLP and ML over it, and surfaces the connections: which bilateral relationships are deteriorating, where cyber campaigns correlate with geopolitical tensions, which economies are under compound stress, what narratives are converging across sources.

It's a personal intelligence dashboard. Not a product, not a startup -- just a tool I wanted that didn't exist at a price I'd pay.

![Dashboard](docs/screenshot.png)

## What it actually does

Vantage is an automated open-source intelligence platform. It continuously ingests public data from 90+ news feeds, structured conflict databases, sanctions lists, economic indicators, cyber threat feeds, and market data. It then runs NLP and machine learning over all of it to extract entities, detect patterns, and surface cross-domain connections that you'd otherwise need an analyst team to find.

The key idea: interesting things happen at the intersections. A sanctions announcement from OFAC, a troop movement flagged by ACLED, a commodity price spike on Yahoo Finance, and a cluster of negative-sentiment articles from Middle Eastern press -- individually they're noise, together they're a signal. Vantage tries to find those signals automatically.

### NLP pipeline

Every ingested article goes through a multi-stage NLP pipeline:

1. **Named Entity Recognition** -- spaCy (`en_core_web_sm`) extracts people, organisations, and locations from article text. These become the nodes in the platform's knowledge graph.

2. **Event classification** -- keyword-based classifier assigns each article an event type (conflict, cooperation, cyber_attack, election, terrorism, economic_crisis, diplomatic, protest, natural_disaster, policy). This drives downstream analysis like escalation detection.

3. **Sentiment scoring** -- DistilBERT (`distilbert-base-uncased-finetuned-sst-2-english`) produces a sentiment score (-1 to +1) and magnitude (0 to 1) for each article. Sentiment is tracked over time per country and per bilateral relationship.

4. **Semantic embeddings** -- sentence-transformers (`all-MiniLM-L6-v2`) generates 384-dimensional embeddings for articles and entities. These power similarity search, narrative clustering, and entity resolution.

5. **Entity resolution** -- fuzzy deduplication groups entities by name similarity + embedding cosine similarity (threshold 0.85). "Vladimir Putin", "Putin", and "Russian President Putin" become one entity.

6. **Narrative clustering** -- TF-IDF + agglomerative clustering groups the last 24 hours of articles into topic clusters. Shows you which stories are converging across sources and regions.

### Machine learning

The ML engine runs a 14-stage analysis cycle every 2 hours:

- **Bilateral tension index** -- composite score for every country pair with recent interactions. Weighted blend of CAMEO event codes (30%), Goldstein negativity (25%), news sentiment (20%), conflict events (15%), and sanctions/diplomatic signals (10%). This is the core metric on the Intelligence page.

- **Escalation sequence detection** -- analyses CAMEO event-code sequences between country pairs over 60 days. Classifies each relationship as escalating, de-escalating, sustained hostility, or volatile. Drives the forecasting page.

- **Anomaly detection** -- four detectors run in parallel:
  - Event volume: z-score against 30-day rolling baseline per country
  - Goldstein shifts: sudden swings in the conflict/cooperation scale
  - Cyber anomalies: spikes in malware families, CVE surges, unusual targeting patterns
  - Multivariate: IsolationForest on combined features (event volume, Goldstein shift, tone, source diversity)

- **Cross-domain correlation** -- 13 correlation functions look for patterns across data types: conflict events coinciding with cyber campaigns, economic indicators tracking with conflict intensity, sanctions driving market moves, trade dependency chains creating cascade risk, and multi-country geopolitical cascades (48-hour cross-border event chains).

- **Causal chain discovery** -- multi-hop interdependency tracing. Maps chains like sanctions -> oil supply disruption -> energy price spike -> GDP impact. These feed the network graph on the Intelligence page.

- **Country risk profiles** -- aggregates everything into per-country risk scores: event counts, sentiment trends, economic indicators, conflict severity, cyber exposure, sanctions status. Updated hourly.

- **Policy signal extraction** -- keyword-based classification of news into policy types (sanctions, trade, military, diplomatic). Tracks which governments are signalling what.

### What it doesn't do

This is an aggregation and pattern-detection tool, not an oracle. Some honest caveats:

- **It finds correlations, not causation.** When the platform flags that cyber incidents spike 48 hours after sanctions announcements, that's a statistical pattern in the data, not proof of a causal link. Use it as a lead for further analysis, not as a conclusion.

- **Sentiment analysis is blunt.** DistilBERT gives you positive/negative/neutral on English text. It doesn't understand sarcasm, irony, cultural context, or domain-specific language. A headline like "Devastating strike on enemy positions" reads as negative when it might be triumphant from the source's perspective.

- **Source bias is baked in.** The feed list is broad (BBC, TASS, Global Times, Al Jazeera, SCMP, Anadolu Agency, etc.) but not balanced by design. English-language sources dominate. The platform reflects what its sources report, with all their editorial choices and blind spots.

- **NER isn't perfect.** spaCy's small English model is fast but makes mistakes -- it'll occasionally tag "Turkey" as a food or miss entities in complex sentences. Entity resolution helps but can also merge entities that shouldn't be merged.

- **Event classification is keyword-based.** It's fast and mostly right, but it doesn't understand nuance. An article about a "cyber security conference" might get tagged as a cyber_attack event.

- **Free data has gaps.** ACLED requires an API key for full access. GDELT has known biases toward English-language media. Some RSS feeds block automated access. The platform works with what's freely available, which isn't everything.

- **It's not real-time.** Most feeds update every 15-30 minutes. The full ML analysis cycle runs every 2 hours. This is a strategic dashboard, not a tactical alerting system.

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
flowchart LR
    subgraph SRC["Sources"]
        direction TB
        NEWS["90+ RSS / Google News<br/><sub>every 15 min</sub>"]
        GDELT["GDELT v2<br/><sub>every 15 min</sub>"]
        CYBER["CISA KEV · abuse.ch<br/>MITRE ATT&CK · NVD<br/>ransomware.live<br/><sub>every 1-6 hrs</sub>"]
        ECON["World Bank · Yahoo Finance<br/>FRED commodities<br/><sub>every 1-24 hrs</sub>"]
        CONFLICT["ACLED · UCDP<br/><sub>daily</sub>"]
        SANCTIONS["OFAC · EU · UN<br/><sub>daily</sub>"]
    end

    subgraph NLP["NLP Extraction"]
        direction TB
        NER["spaCy NER<br/><sub>people · orgs · locations</sub>"]
        SENT["DistilBERT Sentiment<br/><sub>score · magnitude</sub>"]
        EMB["sentence-transformers<br/><sub>384-dim embeddings</sub>"]
        EVTYPE["Event Classification<br/><sub>conflict · cyber · diplomatic ...</sub>"]
    end

    subgraph ML["ML Analysis <sub>every 2 hrs</sub>"]
        direction TB
        RESOLVE["Entity Resolution<br/><sub>fuzzy dedup · embedding match</sub>"]
        CLUSTER["Narrative Clustering<br/><sub>TF-IDF · agglomerative</sub>"]
        TENSION["Bilateral Tension Index<br/><sub>CAMEO · Goldstein · sentiment</sub>"]
        ESCALATION["Escalation Detection<br/><sub>60-day event sequences</sub>"]
        ANOMALY["Anomaly Detection<br/><sub>z-score · IsolationForest</sub>"]
    end

    subgraph CORRELATE["Cross-Domain Correlation"]
        direction TB
        XDOMAIN["13 correlation functions<br/><sub>conflict↔cyber · econ↔conflict<br/>sanctions↔market · cascade chains</sub>"]
        PROFILES["Country Risk Profiles<br/><sub>composite scoring · 170+ countries</sub>"]
        CAUSAL["Causal Chain Discovery<br/><sub>multi-hop interdependency tracing</sub>"]
    end

    SRC --> NLP --> ML --> CORRELATE
    CORRELATE --> DASH["Dashboard<br/>+ REST API"]
```

```
Schedule overview
─────────────────────────────────────────────────────
 15 min    GDELT events · RSS/news feeds · Google News · social media
 30 min    NLP processing · anomaly detection · narrative clustering
  1 hr     markets · cyber feeds · country profiles · correlation
  2 hrs    ML analysis · entity resolution · escalation detection
                cyber intel · policy extraction · geopolitical intel
  daily    economic data · conflict data · sanctions · entity enrichment
  weekly   trade data
─────────────────────────────────────────────────────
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

ML: spaCy NER, sentence-transformers (all-MiniLM-L6-v2) for embeddings, DistilBERT for sentiment, scikit-learn for anomaly detection and clustering. GPU accelerated if available, CPU otherwise.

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
