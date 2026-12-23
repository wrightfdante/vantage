from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class PoliticalLeader(Base):
    __tablename__ = "political_leaders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    name = Column(String(255), nullable=False)
    title = Column(String(100))
    party = Column(String(255))
    in_office_since = Column(DateTime(timezone=True))
    left_office = Column(DateTime(timezone=True), nullable=True)
    approval_rating = Column(Float, nullable=True)
    ideology = Column(String(100))
    is_current = Column(Boolean, default=True)
    category = Column(String(50), default='head_of_state')
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    country = relationship("Country", foreign_keys=[country_code])

    __table_args__ = (
        Index("ix_leader_country", "country_code"),
        Index("ix_leader_current", "is_current"),
        Index("ix_leader_category", "category"),
    )


class Election(Base):
    __tablename__ = "elections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    election_type = Column(String(50))
    election_date = Column(DateTime(timezone=True))
    status = Column(String(30))
    winner_name = Column(String(255), nullable=True)
    winner_party = Column(String(255), nullable=True)
    turnout_pct = Column(Float, nullable=True)
    result_summary = Column(Text)
    is_snap = Column(Boolean, default=False)
    significance = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    country = relationship("Country", foreign_keys=[country_code])

    __table_args__ = (
        Index("ix_election_country", "country_code"),
        Index("ix_election_date", "election_date"),
    )


class PoliticalEvent(Base):
    __tablename__ = "political_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    country_code = Column(String(3), ForeignKey("countries.code"), nullable=False)
    event_type = Column(String(50))
    title = Column(String(500), nullable=False)
    description = Column(Text)
    event_date = Column(DateTime(timezone=True))
    severity = Column(Float)
    impact_assessment = Column(Text)
    related_leaders = Column(JSON)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    country = relationship("Country", foreign_keys=[country_code])

    __table_args__ = (
        Index("ix_polevent_country", "country_code"),
        Index("ix_polevent_date", "event_date"),
        Index("ix_polevent_type", "event_type"),
    )
