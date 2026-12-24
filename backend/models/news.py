from sqlalchemy import (
    Column, String, Float, Integer, DateTime, Text, Boolean, JSON,
    ForeignKey, Index,
)
from sqlalchemy.sql import func

from backend.database import Base


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_feed = Column(String(100), nullable=False)
    source_name = Column(String(255), nullable=False)
    source_url = Column(Text, nullable=False)
    title = Column(String(1000), nullable=False)
    content = Column(Text)
    summary = Column(Text)

    published_at = Column(DateTime(timezone=True), index=True)
    ingested_at = Column(DateTime(timezone=True), server_default=func.now())
    language = Column(String(10), default="en")

    # Geographic context
    country_codes = Column(JSON)       # list of ISO3 codes mentioned
    primary_country = Column(
        String(3), ForeignKey("countries.code"), nullable=True, index=True,
    )

    # Classification
    categories = Column(JSON)          # ["conflict", "economy", "cyber", ...]
    sentiment_score = Column(Float)    # -1 (negative) to 1 (positive)
    magnitude = Column(Float)          # 0 to 1 — strength of sentiment

    # NLP extractions
    entities_extracted = Column(JSON)  # [{text, label, start, end}]
    event_type = Column(
        String(50), nullable=True, index=True,
    )  # conflict, cooperation, protest, election, economic_crisis, cyber_attack,
       # policy, diplomatic, natural_disaster, terrorism

    severity = Column(Float)           # 0-1
    relevance_score = Column(Float)    # 0-1

    # Pressure classification
    pressure_tags = Column(JSON)       # [{tag, score}] — migration, fiscal, conflict, etc.

    # Semantic search
    embedding_vector = Column(JSON)    # list of floats

    processed = Column(Boolean, default=False)

    __table_args__ = (
        Index("ix_news_source_url", "source_url", unique=True),
        Index("ix_news_published_type", "published_at", "event_type"),
    )


class NewsCluster(Base):
    __tablename__ = "news_clusters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    cluster_label = Column(String(500))
    article_count = Column(Integer, default=0)
    avg_sentiment = Column(Float)

    countries_involved = Column(JSON)
    dominant_category = Column(String(50))

    is_developing = Column(Boolean, default=True)

    first_article_date = Column(DateTime(timezone=True))
    latest_article_date = Column(DateTime(timezone=True), index=True)
    significance_score = Column(Float)


class NewsClusterArticle(Base):
    __tablename__ = "news_cluster_articles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cluster_id = Column(Integer, ForeignKey("news_clusters.id"), nullable=False, index=True)
    article_id = Column(Integer, ForeignKey("news_articles.id"), nullable=False, index=True)
    similarity_score = Column(Float)
