import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import settings

logger = logging.getLogger("vantage.scheduler")


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")

    # GDELT events — every 15 minutes
    scheduler.add_job(
        _run_gdelt,
        trigger=IntervalTrigger(seconds=settings.gdelt_interval),
        id="gdelt_ingestion",
        name="GDELT Event Ingestion",
        max_instances=1,
    )

    # Cyber feeds — every hour
    scheduler.add_job(
        _run_cyber,
        trigger=IntervalTrigger(seconds=settings.cyber_feeds_interval),
        id="cyber_ingestion",
        name="Cyber Feed Ingestion",
        max_instances=1,
    )

    # Economic data — daily
    scheduler.add_job(
        _run_economic,
        trigger=IntervalTrigger(seconds=settings.economic_interval),
        id="economic_ingestion",
        name="Economic Data Ingestion",
        max_instances=1,
    )

    # Market data — hourly (catches daily close)
    scheduler.add_job(
        _run_market_daily,
        trigger=IntervalTrigger(seconds=settings.market_interval),
        id="market_daily",
        name="Market Daily Update",
        max_instances=1,
    )

    # Trade data — weekly
    scheduler.add_job(
        _run_trade,
        trigger=IntervalTrigger(seconds=settings.trade_interval),
        id="trade_ingestion",
        name="Trade Data Ingestion",
        max_instances=1,
    )

    # Anomaly detection — every 30 minutes
    scheduler.add_job(
        _run_anomaly,
        trigger=IntervalTrigger(seconds=settings.analysis_interval),
        id="anomaly_detection",
        name="Anomaly Detection",
        max_instances=1,
    )

    # Cross-domain correlation — every hour
    scheduler.add_job(
        _run_correlation,
        trigger=IntervalTrigger(seconds=settings.cyber_feeds_interval),
        id="correlation_analysis",
        name="Cross-Domain Correlation",
        max_instances=1,
    )

    # Country profiles — every hour
    scheduler.add_job(
        _run_profiles,
        trigger=IntervalTrigger(seconds=settings.profile_interval),
        id="profile_rebuild",
        name="Country Profile Rebuild",
        max_instances=1,
    )

    # News/RSS ingestion — every 30 minutes
    scheduler.add_job(
        _run_news,
        trigger=IntervalTrigger(seconds=settings.news_interval),
        id="news_ingestion",
        name="News/RSS Ingestion",
        max_instances=1,
    )

    # Google News continuous search — every 30 minutes (high-volume query-based ingestion)
    scheduler.add_job(
        _run_google_news_continuous,
        trigger=IntervalTrigger(seconds=1800),
        id="google_news_continuous",
        name="Google News Continuous Search",
        max_instances=1,
    )


    # News NLP processing — every 30 minutes (after news ingestion)
    scheduler.add_job(
        _run_news_nlp,
        trigger=IntervalTrigger(seconds=settings.news_interval),
        id="news_nlp",
        name="News NLP Processing",
        max_instances=1,
    )

    # Entity extraction from news — every hour
    scheduler.add_job(
        _run_entity_extraction,
        trigger=IntervalTrigger(seconds=3600),
        id="entity_extraction",
        name="Entity Extraction from News",
        max_instances=1,
    )

    # Deep cyber intelligence — every 2 hours
    scheduler.add_job(
        _run_cyber_intel,
        trigger=IntervalTrigger(seconds=settings.cyber_intel_interval),
        id="cyber_intel_ingestion",
        name="Deep Cyber Intelligence",
        max_instances=1,
    )

    # Conflict data (ACLED/UCDP) — daily
    scheduler.add_job(
        _run_conflict,
        trigger=IntervalTrigger(seconds=settings.conflict_interval),
        id="conflict_ingestion",
        name="Conflict Data Ingestion",
        max_instances=1,
    )

    # Refresh seed conflict events — daily (keeps 30-day window fresh)
    scheduler.add_job(
        _run_seed_refresh,
        trigger=IntervalTrigger(seconds=86400),
        id="seed_conflict_refresh",
        name="Seed Conflict Event Refresh",
        max_instances=1,
    )

    # Sanctions (OFAC/EU/UN) — daily
    scheduler.add_job(
        _run_sanctions,
        trigger=IntervalTrigger(seconds=settings.sanctions_interval),
        id="sanctions_ingestion",
        name="Sanctions Data Ingestion",
        max_instances=1,
    )

    # ML connection engine — every 2 hours
    scheduler.add_job(
        _run_ml_analysis,
        trigger=IntervalTrigger(seconds=settings.cyber_intel_interval),
        id="ml_analysis",
        name="ML Connection Engine",
        max_instances=1,
    )

    # Political data — daily
    scheduler.add_job(
        _run_political,
        trigger=IntervalTrigger(seconds=settings.economic_interval),
        id="political_ingestion",
        name="Political Data Ingestion",
        max_instances=1,
    )

    # Continuous correlation discovery — every 30 minutes
    scheduler.add_job(
        _run_continuous_discovery,
        trigger=IntervalTrigger(seconds=1800),
        id="continuous_discovery",
        name="Continuous Correlation Discovery",
        max_instances=1,
    )

    # Social media ingestion — every 15 minutes
    scheduler.add_job(
        _run_social_media,
        trigger=IntervalTrigger(seconds=900),
        id="social_media_ingestion",
        name="Social Media Ingestion",
        max_instances=1,
    )

    # ReliefWeb humanitarian reports — every 2 hours
    scheduler.add_job(
        _run_reliefweb,
        trigger=IntervalTrigger(seconds=settings.reliefweb_interval),
        id="reliefweb_ingestion",
        name="ReliefWeb Humanitarian Reports",
        max_instances=1,
    )

    # Policy extraction from news — every 2 hours
    scheduler.add_job(
        _run_policy_extraction,
        trigger=IntervalTrigger(seconds=7200),
        id="policy_extraction",
        name="Policy Extraction",
        max_instances=1,
    )

    # Advanced geopolitical intelligence — every 2 hours
    scheduler.add_job(
        _run_geopolitical_intel,
        trigger=IntervalTrigger(seconds=7200),
        id="geopolitical_intel",
        name="Geopolitical Intelligence Analysis",
        max_instances=1,
    )

    # Commodity/currency data — every 4 hours
    scheduler.add_job(
        _run_fred_data,
        trigger=IntervalTrigger(seconds=14400),
        id="fred_data",
        name="Commodity & Currency Data",
        max_instances=1,
    )

    # CISA KEV ingestion — daily
    scheduler.add_job(
        _run_cisa_kev,
        trigger=IntervalTrigger(seconds=86400),
        id="cisa_kev",
        name="CISA Known Exploited Vulnerabilities",
        max_instances=1,
    )

    # Entity enrichment — daily
    scheduler.add_job(
        _run_entity_enrichment,
        trigger=IntervalTrigger(seconds=86400),
        id="entity_enrichment",
        name="Entity Enrichment via Wikidata",
        max_instances=1,
    )

    # CVSS score enrichment — every 6 hours (NVD rate limited)
    scheduler.add_job(
        _run_cvss_enrichment,
        trigger=IntervalTrigger(seconds=21600),
        id="cvss_enrichment",
        name="CVSS Score Enrichment via NVD",
        max_instances=1,
    )

    # ML model training — every 6 hours
    scheduler.add_job(
        _run_ml_model_training,
        trigger=IntervalTrigger(seconds=21600),
        id="ml_model_training",
        name="ML Prediction Model Training",
        max_instances=1,
    )

    return scheduler


async def _run_fred_data():
    import asyncio
    try:
        from backend.ingestion.fred_data import ingest_commodity_prices, ingest_currency_rates, ingest_volatility
        await asyncio.to_thread(ingest_commodity_prices)
        await asyncio.to_thread(ingest_currency_rates)
        await asyncio.to_thread(ingest_volatility)
        logger.info("Commodity/currency data ingestion complete")
    except Exception as e:
        logger.error(f"FRED data ingestion failed: {e}")


async def _run_geopolitical_intel():
    import asyncio
    try:
        from backend.analysis.bilateral_tension import build_bilateral_tension_index
        from backend.analysis.geopolitical_intel import detect_escalation_sequences
        await asyncio.to_thread(build_bilateral_tension_index)
        await asyncio.to_thread(detect_escalation_sequences)
        logger.info("Geopolitical intelligence analysis complete")
    except Exception as e:
        logger.error(f"Geopolitical intelligence failed: {e}")


async def _run_cisa_kev():
    import asyncio
    try:
        from backend.ingestion.cisa_kev import ingest_cisa_kev
        count = await asyncio.to_thread(ingest_cisa_kev)
        logger.info(f"CISA KEV: {count} matches found")
    except Exception as e:
        logger.error(f"CISA KEV ingestion failed: {e}")


async def _run_entity_enrichment():
    import asyncio
    try:
        from backend.ingestion.entity_enrichment import enrich_entities_batch
        for etype in ['person', 'organization']:
            count = await asyncio.to_thread(enrich_entities_batch, 100, etype)
            logger.info(f"Entity enrichment ({etype}): {count} enriched")
    except Exception as e:
        logger.error(f"Entity enrichment failed: {e}")


async def _run_gdelt():
    from backend.ingestion.gdelt import run_gdelt_ingestion
    try:
        await run_gdelt_ingestion()
    except Exception as e:
        logger.error(f"GDELT ingestion failed: {e}")


async def _run_cyber():
    from backend.ingestion.cyber_feeds import run_cyber_ingestion
    try:
        await run_cyber_ingestion()
    except Exception as e:
        logger.error(f"Cyber ingestion failed: {e}")


async def _run_economic():
    from backend.ingestion.economic import run_economic_ingestion
    try:
        await run_economic_ingestion()
    except Exception as e:
        logger.error(f"Economic ingestion failed: {e}")


async def _run_market_daily():
    from backend.ingestion.market_data import run_market_daily_update
    try:
        await run_market_daily_update()
    except Exception as e:
        logger.error(f"Market daily update failed: {e}")


async def _run_trade():
    from backend.ingestion.trade_data import run_trade_ingestion
    try:
        await run_trade_ingestion()
    except Exception as e:
        logger.error(f"Trade ingestion failed: {e}")


async def _run_anomaly():
    from backend.analysis.anomaly import run_anomaly_detection
    try:
        await run_anomaly_detection()
    except Exception as e:
        logger.error(f"Anomaly detection failed: {e}")


async def _run_correlation():
    from backend.analysis.correlation import run_correlation_analysis
    try:
        await run_correlation_analysis()
    except Exception as e:
        logger.error(f"Correlation analysis failed: {e}")


async def _run_profiles():
    from backend.analysis.country_profiles import run_profile_rebuild
    try:
        await run_profile_rebuild()
    except Exception as e:
        logger.error(f"Profile rebuild failed: {e}")


async def _run_news():
    from backend.ingestion.news_pipeline import run_news_ingestion
    try:
        await run_news_ingestion()
    except Exception as e:
        logger.error(f"News ingestion failed: {e}")


async def _run_news_nlp():
    from backend.ingestion.news_pipeline import run_news_nlp
    try:
        await run_news_nlp()
    except Exception as e:
        logger.error(f"News NLP processing failed: {e}")


async def _run_cyber_intel():
    from backend.ingestion.cyber_intel import run_cyber_intel_ingestion
    try:
        await run_cyber_intel_ingestion()
    except Exception as e:
        logger.error(f"Deep cyber intel ingestion failed: {e}")


async def _run_conflict():
    from backend.ingestion.conflict_data import run_conflict_ingestion
    try:
        await run_conflict_ingestion()
    except Exception as e:
        logger.error(f"Conflict ingestion failed: {e}")


async def _run_seed_refresh():
    import asyncio
    from backend.ingestion.seed_conflict_events import refresh_seed_events
    try:
        await asyncio.to_thread(refresh_seed_events)
        logger.info("Seed conflict events refreshed")
    except Exception as e:
        logger.error(f"Seed conflict refresh failed: {e}")


async def _run_sanctions():
    from backend.ingestion.sanctions import run_sanctions_ingestion
    try:
        await run_sanctions_ingestion()
    except Exception as e:
        logger.error(f"Sanctions ingestion failed: {e}")


async def _run_ml_analysis():
    from backend.analysis.ml_engine import run_ml_analysis
    try:
        await run_ml_analysis()
    except Exception as e:
        logger.error(f"ML analysis failed: {e}")


async def _run_political():
    from backend.ingestion.political_data import run_political_ingestion
    try:
        await run_political_ingestion()
    except Exception as e:
        logger.error(f"Political ingestion failed: {e}")


async def _run_google_news_continuous():
    from backend.ingestion.news_pipeline import run_google_news_continuous
    try:
        await run_google_news_continuous()
    except Exception as e:
        logger.error(f"Google News continuous ingestion failed: {e}")




async def _run_cvss_enrichment():
    from backend.ingestion.cyber_feeds import enrich_cvss_scores
    try:
        await enrich_cvss_scores()
    except Exception as e:
        logger.error(f"CVSS enrichment failed: {e}")


async def _run_entity_extraction():
    import asyncio
    from backend.ingestion.news_pipeline import backfill_entities_from_articles
    try:
        await asyncio.to_thread(backfill_entities_from_articles)
    except Exception as e:
        logger.error(f"Entity extraction failed: {e}")


async def _run_continuous_discovery():
    from backend.analysis.ml_engine import run_continuous_discovery
    try:
        await run_continuous_discovery()
    except Exception as e:
        logger.error(f"Continuous discovery failed: {e}")


async def _run_social_media():
    from backend.ingestion.social_media import run_social_media_ingestion
    try:
        await run_social_media_ingestion()
    except Exception as e:
        logger.error(f"Social media ingestion failed: {e}")


async def _run_reliefweb():
    from backend.ingestion.reliefweb import run_reliefweb_ingestion
    try:
        await run_reliefweb_ingestion()
    except Exception as e:
        logger.error(f"ReliefWeb ingestion failed: {e}")


async def _run_policy_extraction():
    import asyncio
    from backend.ingestion.policy_extraction import populate_policies
    try:
        await asyncio.to_thread(populate_policies)
    except Exception as e:
        logger.error(f"Policy extraction failed: {e}")


async def _run_historical_backfill():
    from backend.ingestion.news_pipeline import run_historical_backfill
    try:
        logger.info("Starting historical news backfill (12 months)")
        results = await run_historical_backfill(months=12)
        logger.info(f"Historical backfill complete: {results.get('total_new', 0)} new articles")
    except Exception as e:
        logger.error(f"Historical backfill failed: {e}")


async def _run_gdelt_backfill():
    from backend.ingestion.gdelt import backfill_gdelt
    try:
        logger.info("Starting GDELT historical backfill (30 days)")
        total = await backfill_gdelt(days=30, samples_per_day=2)
        logger.info(f"GDELT backfill complete: {total} events")
    except Exception as e:
        logger.error(f"GDELT backfill failed: {e}")


async def _run_ml_model_training():
    import asyncio
    try:
        from backend.analysis.feature_store import FeatureStore
        from backend.analysis.prediction_models import get_predictor
        from backend.database import SessionLocal

        def _train():
            db = SessionLocal()
            try:
                fs = FeatureStore()
                features = fs.build_feature_matrix(db, period_days=30, lookback_months=6)
                predictor = get_predictor()
                metrics = predictor.train(features, force=False)
                predictor.save_models()
                return metrics
            finally:
                db.close()

        metrics = await asyncio.to_thread(_train)
        logger.info(f"ML model training complete: {len(metrics)} domain models trained")
    except Exception as e:
        logger.error(f"ML model training failed: {e}")


async def run_initial_ingestion():
    """Bootstrap the platform on first start.

    Only seeds reference data and fetches raw data from all sources.
    NLP processing and analysis are handled by the scheduler, which
    fires all jobs immediately after this completes.
    """
    logger.info("Running initial data ingestion...")

    # Phase 1: Seed reference data (fast, sequential — everything depends on countries)
    from backend.ingestion.economic import seed_countries
    seed_countries()
    from backend.ingestion.trade_data import seed_relationships, seed_diplomatic_alignments
    seed_relationships()
    seed_diplomatic_alignments()
    from backend.ingestion.conflict_data import seed_conflict_zones
    seed_conflict_zones()
    from backend.ingestion.seed_conflict_events import seed_events
    seed_events()
    from backend.ingestion.political_data import seed_political_data
    seed_political_data()
    logger.info("Phase 1 complete: reference data seeded")

    # Phase 2: Fetch raw data in batches to limit peak memory
    from backend.ingestion.market_data import run_market_ingestion
    batches = [
        [_run_gdelt(), _run_economic(), run_market_ingestion(), _run_fred_data()],
        [_run_news(), _run_google_news_continuous(), _run_conflict()],
        [_run_sanctions(), _run_reliefweb(), _run_social_media()],
        [_run_cyber(), _run_cisa_kev(), _run_trade(), _run_political()],
    ]
    for i, batch in enumerate(batches, 1):
        await asyncio.gather(*batch, return_exceptions=True)
        logger.info(f"Phase 2 batch {i}/{len(batches)} complete")
    logger.info("Phase 2 complete: all data sources ingested")

    # Phase 2b: Historical backfills run in background — don't block analysis
    async def _backfill_background():
        try:
            await _run_historical_backfill()
        except Exception as e:
            logger.error(f"Historical backfill failed: {e}")
        try:
            await _run_gdelt_backfill()
        except Exception as e:
            logger.error(f"GDELT backfill failed: {e}")
        logger.info("Background backfills complete")

    asyncio.create_task(_backfill_background())
    logger.info("Historical backfills launched in background — continuing to analysis")

    # Phase 3: Quick analysis pass (sequential to limit memory)
    for label, fn in [
        ("anomaly", _run_anomaly),
        ("correlation", _run_correlation),
        ("profiles", _run_profiles),
        ("geopolitical_intel", _run_geopolitical_intel),
    ]:
        try:
            await fn()
        except Exception as e:
            logger.error(f"Phase 3 {label} failed: {e}")
    logger.info("Phase 3 complete: initial analysis done")
    logger.info("Initial ingestion complete — scheduler handles NLP, deep scans, and ongoing updates")
