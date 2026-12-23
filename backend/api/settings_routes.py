import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.users import User, PlatformSetting
from backend.api.auth import require_user, require_admin

logger = logging.getLogger("vantage.settings")

router = APIRouter(prefix="/api/settings", tags=["settings"])

SETTING_DEFINITIONS = {
    "api_keys": {
        "otx_api_key": {"label": "AlienVault OTX", "secret": True},
        "vt_api_key": {"label": "VirusTotal", "secret": True},
        "acled_api_key": {"label": "ACLED API Key", "secret": True},
        "acled_email": {"label": "ACLED Email", "secret": False},
        "ucdp_api_token": {"label": "UCDP Token", "secret": True},
    },
    "scheduling": {
        "gdelt_interval": {"label": "GDELT (seconds)", "default": "900"},
        "news_interval": {"label": "News/RSS (seconds)", "default": "900"},
        "cyber_feeds_interval": {"label": "Cyber Feeds (seconds)", "default": "3600"},
        "analysis_interval": {"label": "Analysis (seconds)", "default": "1800"},
        "profile_interval": {"label": "Profiles (seconds)", "default": "3600"},
        "economic_interval": {"label": "Economic (seconds)", "default": "86400"},
        "conflict_interval": {"label": "Conflict (seconds)", "default": "86400"},
        "sanctions_interval": {"label": "Sanctions (seconds)", "default": "86400"},
        "cyber_intel_interval": {"label": "Deep Cyber Intel (seconds)", "default": "7200"},
        "reliefweb_interval": {"label": "ReliefWeb (seconds)", "default": "7200"},
    },
    "ml": {
        "spacy_model": {"label": "spaCy Model", "default": "en_core_web_sm"},
        "embedding_model": {"label": "Embedding Model", "default": "all-MiniLM-L6-v2"},
        "anomaly_contamination": {"label": "Anomaly Contamination", "default": "0.05"},
    },
}


class SettingUpdate(BaseModel):
    key: str
    value: str


class SettingsBatchUpdate(BaseModel):
    settings: list[SettingUpdate]


def _mask_secret(value: str) -> str:
    if not value or len(value) < 8:
        return "*" * len(value) if value else ""
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


@router.get("")
async def get_settings(user: User = Depends(require_user), db: Session = Depends(get_db)):
    stored = {s.key: s for s in db.query(PlatformSetting).all()}
    result = {}
    for category, keys in SETTING_DEFINITIONS.items():
        result[category] = {}
        for key, meta in keys.items():
            setting = stored.get(key)
            value = setting.value if setting else meta.get("default", "")
            result[category][key] = {
                "label": meta["label"],
                "value": _mask_secret(value) if meta.get("secret") and value else value,
                "has_value": bool(value),
                "is_secret": meta.get("secret", False),
            }
    return result


@router.put("")
async def update_settings(data: SettingsBatchUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    all_keys = {}
    for cat_keys in SETTING_DEFINITIONS.values():
        all_keys.update(cat_keys)

    updated = []
    for item in data.settings:
        if item.key not in all_keys:
            continue
        meta = all_keys[item.key]
        if meta.get("secret") and item.value and "*" in item.value:
            continue

        setting = db.query(PlatformSetting).filter(PlatformSetting.key == item.key).first()
        if setting:
            setting.value = item.value
            setting.updated_at = datetime.now(timezone.utc)
        else:
            cat = next((c for c, keys in SETTING_DEFINITIONS.items() if item.key in keys), "general")
            setting = PlatformSetting(
                key=item.key,
                value=item.value,
                category=cat,
                is_secret=meta.get("secret", False),
            )
            db.add(setting)
        updated.append(item.key)

    db.commit()
    logger.info(f"Settings updated: {updated}")
    return {"ok": True, "updated": updated}


@router.get("/definitions")
async def get_setting_definitions(user: User = Depends(require_user)):
    return SETTING_DEFINITIONS


@router.get("/status")
async def get_system_status(user: User = Depends(require_user), db: Session = Depends(get_db)):
    from backend.models.news import NewsArticle
    from backend.models.events import GeopoliticalEvent
    from backend.models.cyber import CyberThreat
    from backend.models.entities import Entity

    try:
        import torch
        gpu_available = torch.cuda.is_available()
        gpu_name = torch.cuda.get_device_name(0) if gpu_available else None
    except Exception:
        gpu_available = False
        gpu_name = None

    return {
        "database": True,
        "gpu": gpu_available,
        "gpu_name": gpu_name,
        "counts": {
            "articles": db.query(NewsArticle).count(),
            "events": db.query(GeopoliticalEvent).count(),
            "cyber_threats": db.query(CyberThreat).count(),
            "entities": db.query(Entity).count(),
        },
    }
