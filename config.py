from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://vantage:vantage@localhost:5432/vantage"
    secret_key: str = "vantage-change-me-in-production-please"

    # GDELT
    gdelt_realtime_url: str = "https://data.gdeltproject.org/gdeltv2/lastupdate.txt"
    gdelt_doc_api: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    gdelt_geo_api: str = "https://api.gdeltproject.org/api/v2/geo/geo"

    # Cyber feeds
    cisa_kev_url: str = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
    otx_api_key: Optional[str] = None
    otx_base_url: str = "https://otx.alienvault.com/api/v1"
    vt_api_key: Optional[str] = None
    abuse_feodo_url: str = "https://feodotracker.abuse.ch/downloads/ipblocklist.json"
    abuse_urlhaus_url: str = "https://urlhaus-api.abuse.ch/v1/"
    abuse_malwarebazaar_url: str = "https://mb-api.abuse.ch/api/v1/"
    abuse_threatfox_url: str = "https://threatfox-api.abuse.ch/api/v1/"
    nvd_api_key: Optional[str] = None
    nvd_api_url: str = "https://services.nvd.nist.gov/rest/json/cves/2.0"

    # World Bank
    worldbank_base_url: str = "https://api.worldbank.org/v2"

    # Conflict / ACLED / UCDP
    acled_api_key: Optional[str] = None
    acled_email: Optional[str] = None
    ucdp_api_token: Optional[str] = None

    # Scheduling intervals (seconds)
    gdelt_interval: int = 900          # 15 min
    cyber_feeds_interval: int = 3600   # 1 hour
    economic_interval: int = 86400     # daily
    conflict_interval: int = 86400     # daily — ACLED/UCDP conflict events
    sanctions_interval: int = 86400    # daily — OFAC/EU/UN sanctions lists
    analysis_interval: int = 1800      # 30 min
    profile_interval: int = 3600       # 1 hour
    market_interval: int = 3600        # 1 hour (daily update during market hours)
    trade_interval: int = 604800       # weekly (trade data updates slowly)
    news_interval: int = 900           # 15 min — RSS/news ingestion
    cyber_intel_interval: int = 7200   # 2 hours — deep cyber intelligence
    reliefweb_interval: int = 7200     # 2 hours — ReliefWeb humanitarian reports

    # ML
    spacy_model: str = "en_core_web_sm"
    embedding_model: str = "all-MiniLM-L6-v2"
    anomaly_contamination: float = 0.05

    class Config:
        env_file = ".env"
        env_prefix = "VANTAGE_"


settings = Settings()
