from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class GeopoliticalEvent(Base):
    __tablename__ = "geopolitical_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(20), nullable=False)  # gdelt, acled, rss
    source_id = Column(String(100))               # dedup key from source
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # When and where
    event_date = Column(DateTime(timezone=True), nullable=False, index=True)
    latitude = Column(Float)
    longitude = Column(Float)
    location_name = Column(String(500))
    country_code = Column(String(3))

    # GDELT CAMEO event coding
    event_code = Column(String(10))        # CAMEO root code
    event_base_code = Column(String(10))   # CAMEO base code
    event_root_code = Column(String(10))   # CAMEO root
    goldstein_scale = Column(Float)        # -10 to +10
    num_mentions = Column(Integer)
    num_sources = Column(Integer)
    num_articles = Column(Integer)
    avg_tone = Column(Float)

    # Actors
    actor1_name = Column(String(500))
    actor1_country = Column(String(3), ForeignKey("countries.code"))
    actor1_type = Column(String(50))       # GOV, MIL, REB, OPP, COP, JUD, SPY, MED, etc.
    actor2_name = Column(String(500))
    actor2_country = Column(String(3), ForeignKey("countries.code"))
    actor2_type = Column(String(50))

    # Classification
    event_category = Column(String(50))    # conflict, cooperation, protest, diplomatic, military, ...
    severity = Column(Float)               # normalised 0-1
    is_novel = Column(Boolean, default=False)
    novelty_score = Column(Float)          # anomaly score from ML
    source_url = Column(Text)

    actor1 = relationship("Country", foreign_keys=[actor1_country])
    actor2 = relationship("Country", foreign_keys=[actor2_country])

    __table_args__ = (
        Index("ix_event_source_id", "source", "source_id", unique=True),
        Index("ix_event_country_date", "country_code", "event_date"),
    )


CAMEO_CATEGORIES = {
    "01": "public_statement",
    "02": "appeal",
    "03": "cooperation",
    "04": "consult",
    "05": "diplomatic_cooperation",
    "06": "material_cooperation",
    "07": "aid",
    "08": "yield",
    "09": "investigate",
    "10": "demand",
    "11": "disapprove",
    "12": "reject",
    "13": "threaten",
    "14": "protest",
    "15": "exhibit_force",
    "16": "reduce_relations",
    "17": "coerce",
    "18": "assault",
    "19": "fight",
    "20": "unconventional_mass_violence",
}


def cameo_to_category(root_code: str) -> str:
    if not root_code:
        return "unknown"
    code = root_code.zfill(2)[:2]
    if code in ("01", "02", "03", "04", "05", "06", "07", "08"):
        return "cooperation"
    if code in ("09",):
        return "neutral"
    if code in ("10", "11", "12"):
        return "verbal_conflict"
    if code in ("13",):
        return "threat"
    if code in ("14",):
        return "protest"
    if code in ("15",):
        return "show_of_force"
    if code in ("16", "17"):
        return "coercion"
    if code in ("18", "19"):
        return "armed_conflict"
    if code in ("20",):
        return "mass_violence"
    return "unknown"
