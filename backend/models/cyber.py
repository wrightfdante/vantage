from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class CyberThreat(Base):
    __tablename__ = "cyber_threats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(30), nullable=False)   # cisa_kev, otx, abuse_feodo, abuse_urlhaus, abuse_malware, vt, rss
    source_id = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Classification
    threat_type = Column(String(50))    # vulnerability, malware, c2, phishing, ransomware, apt, botnet
    severity = Column(Float)            # normalised 0-1
    cvss_score = Column(Float)

    # Identity
    name = Column(String(500))
    description = Column(Text)
    cve_id = Column(String(20))

    # Attribution
    attributed_actor = Column(String(255))
    attributed_country = Column(String(3), ForeignKey("countries.code"))

    # IOCs
    ioc_type = Column(String(30))       # ip, domain, hash, url, ja4, email
    ioc_value = Column(String(1000))

    # MITRE mapping
    mitre_tactics = Column(JSON)        # ["TA0001", ...]
    mitre_techniques = Column(JSON)     # ["T1566", ...]

    # Context
    target_sectors = Column(JSON)       # ["government", "finance", ...]
    target_countries = Column(JSON)     # ["USA", "GBR", ...]
    malware_family = Column(String(255))
    first_seen = Column(DateTime(timezone=True))
    last_seen = Column(DateTime(timezone=True))
    is_novel = Column(Boolean, default=False)
    novelty_score = Column(Float)
    source_url = Column(Text)

    country = relationship("Country", foreign_keys=[attributed_country])

    __table_args__ = (
        Index("ix_cyber_source_id", "source", "source_id", unique=True),
        Index("ix_cyber_type_date", "threat_type", "created_at"),
        Index("ix_cyber_country", "attributed_country"),
    )


class CyberAttribution(Base):
    __tablename__ = "cyber_attributions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=True)
    actor_name = Column(String(255), nullable=False)
    aliases = Column(JSON)
    mitre_group_id = Column(String(20))    # G0007 etc.
    primary_motivation = Column(String(100))  # espionage, financial, sabotage, hacktivism
    target_sectors = Column(JSON)
    target_regions = Column(JSON)
    known_ttps = Column(JSON)
    known_malware = Column(JSON)
    active = Column(Boolean, default=True)
    last_activity = Column(DateTime(timezone=True))
    source_url = Column(Text)

    country = relationship("Country", back_populates="cyber_attributions")

    __table_args__ = (
        Index("ix_attribution_country", "country_code"),
    )
