from sqlalchemy import Column, String, Float, Integer, DateTime, Text, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class Country(Base):
    __tablename__ = "countries"

    code = Column(String(3), primary_key=True)  # ISO 3166-1 alpha-3
    code_2 = Column(String(2), unique=True)      # ISO alpha-2
    name = Column(String(255), nullable=False)
    region = Column(String(100))
    sub_region = Column(String(100))
    latitude = Column(Float)
    longitude = Column(Float)

    profile = relationship("CountryProfile", back_populates="country", uselist=False)
    events_as_actor1 = relationship("GeopoliticalEvent", foreign_keys="GeopoliticalEvent.actor1_country", back_populates="actor1")
    events_as_actor2 = relationship("GeopoliticalEvent", foreign_keys="GeopoliticalEvent.actor2_country", back_populates="actor2")
    indicators = relationship("EconomicIndicator", back_populates="country")
    cyber_attributions = relationship("CyberAttribution", back_populates="country")


class CountryProfile(Base):
    __tablename__ = "country_profiles"

    country_code = Column(String(3), ForeignKey("countries.code"), primary_key=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Composite risk scores (0-100, higher = more risk)
    overall_risk = Column(Float, default=0)
    conflict_risk = Column(Float, default=0)
    cyber_risk = Column(Float, default=0)
    economic_risk = Column(Float, default=0)
    political_risk = Column(Float, default=0)
    civil_unrest_risk = Column(Float, default=0)

    # GDELT-derived metrics
    goldstein_avg_7d = Column(Float)       # avg conflict/cooperation score, 7-day rolling
    goldstein_avg_30d = Column(Float)      # 30-day rolling
    goldstein_trend = Column(Float)        # slope of trend (negative = deteriorating)
    event_volume_7d = Column(Integer)
    event_volume_30d = Column(Integer)
    event_volume_anomaly = Column(Float)   # z-score vs baseline
    tone_avg_7d = Column(Float)            # avg media tone
    tone_trend = Column(Float)

    # Conflict status
    active_conflicts = Column(Integer, default=0)
    conflict_intensity = Column(Float, default=0)  # ACLED-derived if available

    # Economic snapshot
    gdp_current = Column(Float)
    debt_to_gdp = Column(Float)
    debt_trend = Column(Float)
    inflation_latest = Column(Float)

    # Political stability
    gov_stability_index = Column(Float)
    regime_type = Column(String(50))
    sanctions_active = Column(Integer, default=0)

    # Cyber posture
    cyber_attacks_30d = Column(Integer, default=0)
    cyber_attacks_trend = Column(Float)
    known_apt_groups = Column(JSON)        # list of attributed APT names
    primary_ttps = Column(JSON)            # most used MITRE ATT&CK TTPs

    # Relationships summary
    top_allies = Column(JSON)              # [{country, cooperation_score}]
    top_adversaries = Column(JSON)         # [{country, conflict_score}]
    recent_diplomatic_shifts = Column(JSON)

    # Narrative summary (ML-generated from statistical patterns)
    assessment = Column(Text)

    country = relationship("Country", back_populates="profile")


class CountryRelationship(Base):
    __tablename__ = "country_relationships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_a = Column(String(3), ForeignKey("countries.code"), nullable=False)
    country_b = Column(String(3), ForeignKey("countries.code"), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # GDELT Goldstein-derived cooperation/conflict score
    cooperation_score = Column(Float, default=0)   # positive = cooperation
    conflict_score = Column(Float, default=0)       # positive = conflict
    net_score = Column(Float, default=0)            # cooperation - conflict
    interaction_volume = Column(Integer, default=0)
    trend_30d = Column(Float)                       # slope of net_score over 30 days

    # Categorised relationship
    relationship_type = Column(String(50))  # allied, adversarial, neutral, deteriorating, improving
    domains = Column(JSON)                  # [military, trade, diplomatic, cyber, ...]

    __table_args__ = (
        Index("ix_country_rel_pair", "country_a", "country_b", unique=True),
    )
