from sqlalchemy import Column, String, Float, Integer, DateTime, Text, Boolean, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class Entity(Base):
    """Base entity in the knowledge graph — persons, organisations, threat actors, etc."""
    __tablename__ = "entities"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String(50), nullable=False)  # person, organization, threat_actor, campaign, policy, sanction, event_group
    name = Column(String(500), nullable=False)
    aliases = Column(JSON)              # list of alternative names
    description = Column(Text)

    first_seen = Column(DateTime(timezone=True))
    last_seen = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    country_code = Column(String(3), ForeignKey("countries.code"), nullable=True)
    source = Column(String(50))         # originating feed or analyst
    source_id = Column(String(255))     # dedup key from source
    confidence = Column(Float)          # 0-1

    metadata_ = Column("metadata", JSON)  # arbitrary extra fields
    active = Column(Boolean, default=True)

    # Relationships
    country = relationship("Country", foreign_keys=[country_code])
    threat_actor = relationship("ThreatActor", foreign_keys="ThreatActor.entity_id", back_populates="entity", uselist=False)
    campaign = relationship("Campaign", foreign_keys="Campaign.entity_id", back_populates="entity", uselist=False)
    policy = relationship("Policy", foreign_keys="Policy.entity_id", back_populates="entity", uselist=False)
    sanction = relationship("Sanction", foreign_keys="Sanction.entity_id", back_populates="entity", uselist=False)
    embedding = relationship("EntityEmbedding", back_populates="entity", uselist=False)

    # Knowledge graph edges
    outgoing_relationships = relationship(
        "EntityRelationship",
        foreign_keys="EntityRelationship.source_entity_id",
        back_populates="source_entity",
    )
    incoming_relationships = relationship(
        "EntityRelationship",
        foreign_keys="EntityRelationship.target_entity_id",
        back_populates="target_entity",
    )

    __table_args__ = (
        Index("ix_entity_type", "entity_type"),
        Index("ix_entity_country", "country_code"),
        Index("ix_entity_name", "name"),
        Index("ix_entity_source_id", "source", "source_id"),
    )


class EntityRelationship(Base):
    """Typed, weighted edge in the knowledge graph between two entities."""
    __tablename__ = "entity_relationships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False)
    target_entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False)

    # Edge type
    relationship_type = Column(String(50), nullable=False)
    # owns, operates, targets, sponsors, member_of, allied_with, supplies,
    # finances, employs, uses_malware, attributed_to, sanctions,
    # cooperates_with, competes_with, subsidiary_of

    strength = Column(Float)            # 0-1
    confidence = Column(Float)          # 0-1
    evidence = Column(JSON)             # list of {url, description, date}

    first_seen = Column(DateTime(timezone=True))
    last_seen = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    active = Column(Boolean, default=True)

    # Relationships
    source_entity = relationship("Entity", foreign_keys=[source_entity_id], back_populates="outgoing_relationships")
    target_entity = relationship("Entity", foreign_keys=[target_entity_id], back_populates="incoming_relationships")

    __table_args__ = (
        Index("ix_entrel_source", "source_entity_id"),
        Index("ix_entrel_target", "target_entity_id"),
        Index("ix_entrel_type", "relationship_type"),
        Index("ix_entrel_pair_type", "source_entity_id", "target_entity_id", "relationship_type"),
    )


class ThreatActor(Base):
    """Extended profile for threat-actor entities — APT groups, ransomware gangs, etc."""
    __tablename__ = "threat_actors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), unique=True, nullable=False)

    actor_type = Column(String(50))     # apt, ransomware, hacktivist, insider, state_sponsored, criminal, unknown
    sponsor_country = Column(String(3), ForeignKey("countries.code"))
    primary_motivation = Column(String(50))  # espionage, financial, sabotage, hacktivism, unknown
    sophistication_level = Column(String(50))  # advanced, intermediate, basic
    operational_status = Column(String(50))    # active, inactive, disbanded

    mitre_group_id = Column(String(20))        # G0007 etc.
    known_tools = Column(JSON)          # list of tool names
    known_malware = Column(JSON)        # list of malware families
    known_ttps = Column(JSON)           # list of MITRE ATT&CK IDs

    target_sectors = Column(JSON)       # ["government", "finance", ...]
    target_regions = Column(JSON)       # ["East Asia", "Europe", ...]
    target_countries = Column(JSON)     # ["USA", "GBR", ...]

    first_observed = Column(DateTime(timezone=True))
    last_observed = Column(DateTime(timezone=True))

    estimated_members = Column(Integer)
    annual_revenue_estimate = Column(Float)  # USD, primarily for ransomware groups

    # Relationships
    entity = relationship("Entity", back_populates="threat_actor")
    sponsor = relationship("Country", foreign_keys=[sponsor_country])

    __table_args__ = (
        Index("ix_ta_entity", "entity_id"),
        Index("ix_ta_actor_type", "actor_type"),
        Index("ix_ta_sponsor", "sponsor_country"),
        Index("ix_ta_status", "operational_status"),
    )


class Campaign(Base):
    """Cyber or kinetic operations — time-bounded, goal-oriented activity."""
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), unique=True, nullable=False)

    campaign_type = Column(String(50))  # cyber_espionage, ransomware, ddos, influence, kinetic, hybrid
    status = Column(String(50))         # planning, active, completed, disrupted
    start_date = Column(DateTime(timezone=True))
    end_date = Column(DateTime(timezone=True))

    attributed_actor_id = Column(Integer, ForeignKey("entities.id"), nullable=True)
    objective = Column(Text)

    target_sectors = Column(JSON)       # ["government", "energy", ...]
    target_countries = Column(JSON)     # ["USA", "UKR", ...]
    iocs = Column(JSON)                 # list of associated indicators
    ttps = Column(JSON)                 # list of MITRE ATT&CK IDs

    estimated_impact_usd = Column(Float)
    confirmed_victims = Column(Integer)

    # Relationships
    entity = relationship("Entity", foreign_keys=[entity_id], back_populates="campaign")
    attributed_actor = relationship("Entity", foreign_keys=[attributed_actor_id])

    __table_args__ = (
        Index("ix_campaign_entity", "entity_id"),
        Index("ix_campaign_type", "campaign_type"),
        Index("ix_campaign_status", "status"),
        Index("ix_campaign_actor", "attributed_actor_id"),
    )


class Policy(Base):
    """Government policies, regulations, trade agreements, and treaties."""
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), unique=True, nullable=True)

    title = Column(String(500))
    description = Column(Text)
    policy_type = Column(String(50))    # legislation, executive_order, sanction, trade_agreement, regulation, treaty
    issuing_country = Column(String(3), ForeignKey("countries.code"))
    issuing_body = Column(String(255))

    status = Column(String(50))         # proposed, enacted, effective, repealed, expired
    effective_date = Column(DateTime(timezone=True))
    expiry_date = Column(DateTime(timezone=True))

    affected_countries = Column(JSON)   # list of ISO alpha-3 codes
    affected_sectors = Column(JSON)     # ["finance", "technology", ...]

    economic_impact_estimate = Column(Float)  # USD
    policy_text_url = Column(Text)
    source_article_id = Column(Integer, nullable=True)

    # Relationships
    entity = relationship("Entity", foreign_keys=[entity_id], back_populates="policy")
    issuer = relationship("Country", foreign_keys=[issuing_country])

    __table_args__ = (
        Index("ix_policy_entity", "entity_id"),
        Index("ix_policy_type", "policy_type"),
        Index("ix_policy_issuer", "issuing_country"),
        Index("ix_policy_status", "status"),
    )


class Sanction(Base):
    """Sanctions designations — OFAC SDN, EU consolidated, UN, etc."""
    __tablename__ = "sanctions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), unique=True, nullable=False)

    sanction_type = Column(String(50))  # individual, entity, sectoral, country_wide, trade, financial, travel_ban
    sanctioning_body = Column(String(50))  # OFAC, EU, UN, UK_OFSI, AUS_DFAT
    sanctioned_country = Column(String(3), ForeignKey("countries.code"))
    sanctioned_name = Column(String(500))

    list_type = Column(String(50))      # SDN, consolidated, asset_freeze, travel_ban
    designation_date = Column(DateTime(timezone=True))
    expiry_date = Column(DateTime(timezone=True))

    reason = Column(Text)
    program = Column(String(255))       # CYBER2, IRAN, DPRK, UKRAINE/RUSSIA, etc.
    identifiers = Column(JSON)          # {passports: [], dobs: [], addresses: []}

    # Relationships
    entity = relationship("Entity", foreign_keys=[entity_id], back_populates="sanction")
    country = relationship("Country", foreign_keys=[sanctioned_country])

    __table_args__ = (
        Index("ix_sanction_entity", "entity_id"),
        Index("ix_sanction_type", "sanction_type"),
        Index("ix_sanction_body", "sanctioning_body"),
        Index("ix_kg_sanction_country", "sanctioned_country"),
        Index("ix_kg_sanction_program", "program"),
    )


class EntityEmbedding(Base):
    """Vector embedding for ML similarity search across entities."""
    __tablename__ = "entity_embeddings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), unique=True, nullable=False)

    embedding_model = Column(String(100))  # model name used to generate embedding
    embedding = Column(JSON)               # list of floats for cosine similarity in Python
    text_hash = Column(String(64))         # SHA-256 of source text — regenerate when changed

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    entity = relationship("Entity", back_populates="embedding")

    __table_args__ = (
        Index("ix_embedding_entity", "entity_id"),
        Index("ix_embedding_model", "embedding_model"),
    )
