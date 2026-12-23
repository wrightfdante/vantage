from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class ConflictEvent(Base):
    """Individual conflict incidents from ACLED, UCDP, GDELT, or manual entry."""
    __tablename__ = "conflict_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), nullable=False)  # acled, ucdp, gdelt, manual
    source_id = Column(String(255))

    # When and where
    event_date = Column(DateTime(timezone=True), nullable=False)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=True)
    region = Column(String(255))
    location_name = Column(String(500))
    latitude = Column(Float)
    longitude = Column(Float)

    # Event classification
    event_type = Column(String(100))  # battle, explosion_remote_violence, violence_against_civilians, protest, riot, strategic_development
    sub_event_type = Column(String(100))

    # Actors
    actor1 = Column(String(500))
    actor1_type = Column(String(100))  # state_forces, rebel_group, militia, protesters, rioters, civilians, external_forces
    actor2 = Column(String(500))
    actor2_type = Column(String(100))

    # Impact
    fatalities = Column(Integer, default=0)
    fatalities_civilians = Column(Integer, default=0)

    # Description and metadata
    notes = Column(Text)
    severity = Column(Float)  # 0-1 normalised
    is_state_actor_involved = Column(Boolean, default=False)
    tags = Column(JSON)  # list of descriptive tags

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    country = relationship("Country", foreign_keys=[country_code])

    __table_args__ = (
        Index("ix_conflict_event_source_id", "source", "source_id", unique=True),
        Index("ix_conflict_event_date", "event_date"),
        Index("ix_conflict_event_country", "country_code"),
        Index("ix_conflict_event_type", "event_type"),
    )


class ConflictZone(Base):
    """Ongoing conflict zones with aggregated tracking data."""
    __tablename__ = "conflict_zones"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(500), nullable=False, unique=True)

    # Geography
    countries_involved = Column(JSON)  # list of ISO3 codes
    primary_country = Column(String(3), ForeignKey("countries.code"), nullable=True)

    # Status
    status = Column(String(50))  # active_combat, ceasefire, frozen, resolved, escalating
    start_date = Column(DateTime(timezone=True))
    end_date = Column(DateTime(timezone=True), nullable=True)

    # Classification
    conflict_type = Column(String(100))  # interstate_war, civil_war, insurgency, territorial_dispute, ethnic_conflict, separatist, proxy_war

    # Casualties and displacement
    total_fatalities = Column(Integer, default=0)
    civilian_fatalities = Column(Integer, default=0)
    displaced_persons = Column(Integer, default=0)

    # Belligerents: {side_a: [{name, type, countries}], side_b: [...]}
    belligerents = Column(JSON)

    # Attack types observed: ["drones", "artillery", "missiles", ...]
    attack_types = Column(JSON)
    description = Column(Text)

    # Situation tracking
    last_major_event = Column(Text)
    last_updated = Column(DateTime(timezone=True))

    # Intensity
    intensity_score = Column(Float)  # 0-1, rolling average of recent event severity
    trend = Column(String(50))  # escalating, stable, de_escalating, ceasefire

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    country = relationship("Country", foreign_keys=[primary_country])
