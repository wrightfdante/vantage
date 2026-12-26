from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class EconomicIndicator(Base):
    __tablename__ = "economic_indicators"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    indicator_code = Column(String(50), nullable=False)
    indicator_name = Column(String(255))
    year = Column(Integer, nullable=False)
    value = Column(Float)
    source = Column(String(50))  # worldbank, imf

    __table_args__ = (
        Index("ix_indicator_country_code_year", "country_code", "indicator_code", "year", unique=True),
    )

    country = relationship("Country", back_populates="indicators")


TRACKED_INDICATORS = {
    "NY.GDP.MKTP.CD": "GDP (current USD)",
    "NY.GDP.MKTP.KD.ZG": "GDP growth (annual %)",
    "GC.DOD.TOTL.GD.ZS": "Central government debt (% of GDP)",
    "FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)",
    "BN.CAB.XOKA.GD.ZS": "Current account balance (% of GDP)",
    "SL.UEM.TOTL.ZS": "Unemployment (% of labour force)",
    "MS.MIL.XPND.GD.ZS": "Military expenditure (% of GDP)",
    "IC.BUS.EASE.XQ": "Ease of doing business index",
    "SE.ADT.LITR.ZS": "Literacy rate",
    "SP.POP.TOTL": "Population",
    "GOV_WGI_GE.EST": "Government Effectiveness (WGI)",
    "GOV_WGI_RQ.EST": "Regulatory Quality (WGI)",
    "GOV_WGI_RL.EST": "Rule of Law (WGI)",
    "GOV_WGI_VA.EST": "Voice and Accountability (WGI)",
    "GOV_WGI_PV.EST": "Political Stability (WGI)",
    "GOV_WGI_CC.EST": "Control of Corruption (WGI)",
}


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    alert_type = Column(String(50), nullable=False)  # anomaly, escalation, novel_threat, correlation, trend_break
    severity = Column(Float, nullable=False)          # 0-1
    domain = Column(String(30))                       # geopolitical, cyber, economic, cross_domain

    title = Column(String(500), nullable=False)
    description = Column(Text)
    country_code = Column(String(3), ForeignKey("countries.code"))
    related_event_ids = Column(JSON)
    related_threat_ids = Column(JSON)
    evidence = Column(JSON)         # supporting data points
    acknowledged = Column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_alert_severity_date", "severity", "created_at"),
    )


class Correlation(Base):
    __tablename__ = "correlations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # What's correlated
    domain_a = Column(String(30), nullable=False)   # geopolitical, cyber, economic
    domain_b = Column(String(30), nullable=False)
    country_code = Column(String(3), ForeignKey("countries.code"))

    # Statistical relationship
    correlation_type = Column(String(50))  # temporal, causal_candidate, cluster, co_occurrence
    strength = Column(Float)               # 0-1
    confidence = Column(Float)             # 0-1
    lag_hours = Column(Integer)            # temporal offset between events

    description = Column(Text)
    evidence_a = Column(JSON)   # {event_ids, summary}
    evidence_b = Column(JSON)
    is_active = Column(Boolean, default=True)

    __table_args__ = (
        Index("ix_correlation_country", "country_code"),
    )


