"""
ML-powered connection and link discovery engine for the Vantage intelligence platform.

Provides:
- Entity/article embedding generation (sentence-transformers, CPU)
- Cosine-similarity search across entities and articles
- Automatic link discovery via name matching, embedding clustering,
  news co-occurrence, and TTP overlap
- Trend detection with z-score spike alerting
- Knowledge-graph analysis (PageRank, betweenness, community detection)
"""

import hashlib
import html as _html
import logging
import math
import re as _re
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from config import settings

logger = logging.getLogger("vantage.ml_engine")

# ---------------------------------------------------------------------------
# Lazy singleton model loaders
# ---------------------------------------------------------------------------

_embedding_model = None
_spacy_nlp = None


def _get_embedding_model():
    """Lazy-load the sentence-transformer model (GPU if available)."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model: %s", settings.embedding_model)
        try:
            _embedding_model = SentenceTransformer(settings.embedding_model)
        except RuntimeError:
            logger.warning("CUDA model load failed, falling back to CPU")
            _embedding_model = SentenceTransformer(settings.embedding_model, device="cpu")
    return _embedding_model


def _get_spacy():
    """Lazy-load the spaCy NLP pipeline."""
    global _spacy_nlp
    if _spacy_nlp is None:
        import spacy

        logger.info("Loading spaCy model: %s", settings.spacy_model)
        _spacy_nlp = spacy.load(settings.spacy_model)
    return _spacy_nlp


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _text_hash(text: str) -> str:
    """SHA-256 hex digest of the input text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors (safe against zero-norm)."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _cosine_similarity_matrix(
    target: np.ndarray, candidates: np.ndarray
) -> np.ndarray:
    """Cosine similarities between *target* (1-D) and each row of *candidates*."""
    norms = np.linalg.norm(candidates, axis=1)
    norms[norms == 0.0] = 1.0  # avoid division by zero
    target_norm = np.linalg.norm(target)
    if target_norm == 0.0:
        return np.zeros(len(candidates))
    return candidates.dot(target) / (norms * target_norm)


# ===================================================================
# 1. Entity Embedding Generator
# ===================================================================


def generate_entity_embeddings(batch_size: int = 50) -> dict[str, int]:
    """
    Generate or refresh embeddings for Entity and NewsArticle records.

    Returns a dict with counts: {entities_embedded, articles_embedded}.
    """
    from backend.models.entities import Entity, EntityEmbedding
    from backend.models.news import NewsArticle

    model = _get_embedding_model()
    db: Session = SessionLocal()
    stats: dict[str, int] = {"entities_embedded": 0, "articles_embedded": 0}

    try:
        # --- Entities ---
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        logger.info("Checking %d entities for embedding updates", len(entities))

        # Build lookup of existing text hashes only (not full ORM objects)
        existing_hashes: dict[int, str] = {}
        existing_ids: set[int] = set()
        for eid, thash in db.query(EntityEmbedding.entity_id, EntityEmbedding.text_hash).all():
            existing_hashes[eid] = thash
            existing_ids.add(eid)

        # Collect entities that need (re-)embedding
        to_embed: list[tuple[Entity, str, str]] = []  # (entity, text, hash)
        for entity in entities:
            text = (
                f"{entity.name}. "
                f"{entity.description or ''}. "
                f"Type: {entity.entity_type}. "
                f"Country: {entity.country_code or 'unknown'}"
            )
            h = _text_hash(text)
            prev_hash = existing_hashes.get(entity.id)
            if prev_hash is None or prev_hash != h:
                to_embed.append((entity, text, h))

        if to_embed:
            logger.info("Embedding %d entities", len(to_embed))

        for i in range(0, len(to_embed), batch_size):
            batch = to_embed[i : i + batch_size]
            texts = [t[1] for t in batch]
            vectors = model.encode(texts, show_progress_bar=False, batch_size=batch_size)

            for (entity, _text, h), vec in zip(batch, vectors):
                vec_list = vec.tolist()
                if entity.id in existing_ids:
                    db.query(EntityEmbedding).filter(
                        EntityEmbedding.entity_id == entity.id
                    ).update({
                        EntityEmbedding.embedding: vec_list,
                        EntityEmbedding.text_hash: h,
                        EntityEmbedding.embedding_model: settings.embedding_model,
                    })
                else:
                    emb = EntityEmbedding(
                        entity_id=entity.id,
                        embedding_model=settings.embedding_model,
                        embedding=vec_list,
                        text_hash=h,
                    )
                    db.add(emb)
                    existing_ids.add(entity.id)
                stats["entities_embedded"] += 1

            db.commit()
            db.expire_all()

        # --- NewsArticles without embeddings (batched) ---
        while True:
            batch = (
                db.query(NewsArticle)
                .filter(NewsArticle.embedding_vector.is_(None))
                .limit(batch_size)
                .all()
            )
            if not batch:
                break

            if stats["articles_embedded"] == 0:
                logger.info("Embedding news articles in batches of %d", batch_size)

            texts = []
            for art in batch:
                content_prefix = (art.content or "")[:200]
                texts.append(f"{art.title}. {content_prefix}")

            vectors = model.encode(texts, show_progress_bar=False, batch_size=batch_size)

            for art, vec in zip(batch, vectors):
                art.embedding_vector = vec.tolist()
                stats["articles_embedded"] += 1

            db.commit()
            db.expire_all()

    except Exception:
        db.rollback()
        logger.exception("Error generating embeddings")
        raise
    finally:
        db.close()

    logger.info("Embedding generation complete: %s", stats)
    return stats


# ===================================================================
# 2. Similarity Search
# ===================================================================


def find_similar_entities(
    entity_id: int,
    top_k: int = 10,
    min_similarity: float = 0.5,
) -> list[dict[str, Any]]:
    """
    Return up to *top_k* entities most similar to the given entity,
    with cosine similarity >= *min_similarity*.
    """
    from backend.models.entities import Entity, EntityEmbedding

    db: Session = SessionLocal()
    try:
        target_emb = (
            db.query(EntityEmbedding)
            .filter(EntityEmbedding.entity_id == entity_id)
            .first()
        )
        if target_emb is None or not target_emb.embedding:
            logger.warning("No embedding found for entity %d", entity_id)
            return []

        target_vec = np.array(target_emb.embedding, dtype=np.float32)

        others = (
            db.query(EntityEmbedding.entity_id, EntityEmbedding.embedding)
            .filter(EntityEmbedding.entity_id != entity_id)
            .all()
        )
        if not others:
            return []

        entity_ids = [o[0] for o in others]
        matrix = np.array([o[1] for o in others], dtype=np.float32)
        del others
        sims = _cosine_similarity_matrix(target_vec, matrix)

        # Filter and rank
        results: list[dict[str, Any]] = []
        for idx in np.argsort(sims)[::-1]:
            score = float(sims[idx])
            if score < min_similarity:
                break
            results.append(
                {"entity_id": entity_ids[idx], "similarity_score": round(score, 4)}
            )
            if len(results) >= top_k:
                break

        # Enrich with entity metadata
        if results:
            eid_set = {r["entity_id"] for r in results}
            entity_map: dict[int, Entity] = {}
            for ent in db.query(Entity).filter(Entity.id.in_(eid_set)).all():
                entity_map[ent.id] = ent
            for r in results:
                ent = entity_map.get(r["entity_id"])
                if ent:
                    r["name"] = ent.name
                    r["entity_type"] = ent.entity_type

        return results

    finally:
        db.close()


def find_similar_articles(
    article_id: int,
    top_k: int = 10,
    min_similarity: float = 0.4,
) -> list[dict[str, Any]]:
    """
    Return up to *top_k* articles most similar to the given article.
    """
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    try:
        target = db.query(NewsArticle).get(article_id)
        if target is None or not target.embedding_vector:
            logger.warning("No embedding found for article %d", article_id)
            return []

        target_vec = np.array(target.embedding_vector, dtype=np.float32)

        others = (
            db.query(NewsArticle.id, NewsArticle.embedding_vector)
            .filter(
                NewsArticle.id != article_id,
                NewsArticle.embedding_vector.isnot(None),
            )
            .limit(5000)
            .all()
        )
        if not others:
            return []

        article_ids = [r[0] for r in others]
        matrix = np.array([r[1] for r in others], dtype=np.float32)
        del others
        sims = _cosine_similarity_matrix(target_vec, matrix)

        top_indices = []
        for idx in np.argsort(sims)[::-1]:
            if float(sims[idx]) < min_similarity:
                break
            top_indices.append((article_ids[idx], float(sims[idx])))
            if len(top_indices) >= top_k:
                break

        if not top_indices:
            return []

        top_ids = [t[0] for t in top_indices]
        title_map = {
            r[0]: r[1]
            for r in db.query(NewsArticle.id, NewsArticle.title)
            .filter(NewsArticle.id.in_(top_ids))
            .all()
        }

        return [
            {
                "article_id": aid,
                "title": title_map.get(aid, ""),
                "similarity_score": round(score, 4),
            }
            for aid, score in top_indices
        ]

    finally:
        db.close()


# ===================================================================
# 3. Automatic Link Discovery
# ===================================================================


def discover_entity_links(min_confidence: float = 0.6) -> dict[str, int]:
    """
    Cross-reference multiple data sources to discover entity relationships.

    Returns counts of links created by each strategy.
    """
    stats: dict[str, int] = {
        "name_match": 0,
        "embedding_cluster": 0,
        "co_occurrence": 0,
        "ttp_overlap": 0,
    }

    try:
        stats["name_match"] = _discover_name_matches(min_confidence)
    except Exception:
        logger.exception("Name-match discovery failed")

    try:
        stats["embedding_cluster"] = _discover_embedding_clusters()
    except Exception:
        logger.exception("Embedding-cluster discovery failed")

    try:
        stats["co_occurrence"] = _discover_co_occurrences()
    except Exception:
        logger.exception("Co-occurrence discovery failed")

    try:
        stats["ttp_overlap"] = _discover_ttp_overlaps(min_confidence)
    except Exception:
        logger.exception("TTP-overlap discovery failed")

    logger.info("Link discovery complete: %s", stats)
    return stats


# -- Strategy A: fuzzy name matching ----------------------------------------


def _fuzzy_ratio(a: str, b: str) -> float:
    """Case-insensitive SequenceMatcher ratio."""
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _discover_name_matches(min_confidence: float) -> int:
    """
    Match entity names/aliases against CyberAttribution actors and
    NewsArticle extracted entities using fuzzy string matching.
    """
    from backend.models.cyber import CyberAttribution
    from backend.models.entities import Entity, EntityRelationship
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    created = 0

    try:
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        if not entities:
            return 0

        # Build a name -> entity_id lookup (name + aliases)
        entity_names: list[tuple[str, int]] = []
        for ent in entities:
            entity_names.append((ent.name, ent.id))
            if ent.aliases:
                for alias in ent.aliases:
                    if isinstance(alias, str) and alias.strip():
                        entity_names.append((alias.strip(), ent.id))

        # --- Match against CyberAttribution actors ---
        attributions = db.query(CyberAttribution).all()
        attr_names: list[tuple[str, int | None]] = []
        for attr in attributions:
            attr_names.append((attr.actor_name, attr.id))
            if attr.aliases:
                for alias in attr.aliases:
                    if isinstance(alias, str) and alias.strip():
                        attr_names.append((alias.strip(), attr.id))

        # Find entity <-> entity matches via attribution names
        for attr_name, _attr_id in attr_names:
            for ent_name, ent_id in entity_names:
                ratio = _fuzzy_ratio(attr_name, ent_name)
                if ratio >= min_confidence:
                    # Check if there is a matching Entity for this attribution actor
                    for other_name, other_id in entity_names:
                        if other_id == ent_id:
                            continue
                        other_ratio = _fuzzy_ratio(attr_name, other_name)
                        if other_ratio >= min_confidence:
                            created += _upsert_relationship(
                                db,
                                source_id=ent_id,
                                target_id=other_id,
                                rel_type="possibly_related",
                                strength=round(min(ratio, other_ratio), 3),
                                confidence=round(min(ratio, other_ratio), 3),
                                evidence_item={
                                    "method": "name_match",
                                    "matched_name": attr_name,
                                    "score": round(ratio, 3),
                                },
                            )

        # --- Match entity names against NewsArticle extracted entities ---
        articles = (
            db.query(NewsArticle)
            .filter(NewsArticle.entities_extracted.isnot(None))
            .order_by(NewsArticle.published_at.desc())
            .limit(3000)
            .all()
        )

        for art in articles:
            extracted = art.entities_extracted or []
            art_entity_texts = [
                e["text"] for e in extracted if isinstance(e, dict) and e.get("text")
            ]
            matched_entity_ids: list[int] = []
            for art_text in art_entity_texts:
                for ent_name, ent_id in entity_names:
                    if _fuzzy_ratio(art_text, ent_name) >= min_confidence:
                        if ent_id not in matched_entity_ids:
                            matched_entity_ids.append(ent_id)

            # Create relationships between entities found together via name match
            for i in range(len(matched_entity_ids)):
                for j in range(i + 1, len(matched_entity_ids)):
                    created += _upsert_relationship(
                        db,
                        source_id=matched_entity_ids[i],
                        target_id=matched_entity_ids[j],
                        rel_type="mentioned_together",
                        strength=0.5,
                        confidence=round(min_confidence, 3),
                        evidence_item={
                            "method": "name_match_news",
                            "article_id": art.id,
                        },
                    )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return created


# -- Strategy B: embedding clustering ----------------------------------------


def _discover_embedding_clusters(distance_threshold: float = 0.3) -> int:
    """
    Cluster entity embeddings with agglomerative clustering and create
    'associated_with' relationships for entities in the same cluster.
    """
    from sklearn.cluster import AgglomerativeClustering

    from backend.models.entities import EntityEmbedding

    db: Session = SessionLocal()
    created = 0

    try:
        rows = db.query(
            EntityEmbedding.entity_id, EntityEmbedding.embedding
        ).all()
        if len(rows) < 2:
            return 0

        entity_ids = [r[0] for r in rows]
        matrix = np.array([r[1] for r in rows], dtype=np.float32)
        del rows

        # Normalise rows so cosine distance = 1 - dot(a, b)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        matrix_normed = matrix / norms

        clustering = AgglomerativeClustering(
            n_clusters=None,
            metric="cosine",
            linkage="average",
            distance_threshold=distance_threshold,
        )
        labels = clustering.fit_predict(matrix_normed)

        # Group entity_ids by cluster label
        clusters: dict[int, list[int]] = defaultdict(list)
        for eid, label in zip(entity_ids, labels):
            clusters[int(label)].append(eid)

        for _label, members in clusters.items():
            if len(members) < 2 or len(members) > 50:
                continue
            cluster_strength = min(1.0, 0.3 + 0.15 * math.log1p(len(members)))
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    idx_i = entity_ids.index(members[i])
                    idx_j = entity_ids.index(members[j])
                    sim = float(np.dot(matrix_normed[idx_i], matrix_normed[idx_j]))
                    pair_strength = max(cluster_strength, min(1.0, sim))
                    created += _upsert_relationship(
                        db,
                        source_id=members[i],
                        target_id=members[j],
                        rel_type="associated_with",
                        strength=round(pair_strength, 3),
                        confidence=min(1.0, 0.4 + sim * 0.3),
                        evidence_item={"method": "embedding_cluster",
                                       "similarity": round(sim, 3)},
                    )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return created


# -- Strategy C: news co-occurrence -----------------------------------------


def _discover_co_occurrences(min_cooccurrence: int = 3) -> int:
    """
    Entities that appear together in the same news articles frequently
    are likely related.  Create/strengthen relationships when
    co-occurrence count >= *min_cooccurrence*.
    """
    from backend.models.entities import Entity
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    created = 0

    try:
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        if not entities:
            return 0

        # Build a name -> entity_id lookup (lowercase)
        name_to_id: dict[str, int] = {}
        for ent in entities:
            name_to_id[ent.name.lower()] = ent.id
            if ent.aliases:
                for alias in ent.aliases:
                    if isinstance(alias, str) and alias.strip():
                        name_to_id[alias.strip().lower()] = ent.id

        articles = (
            db.query(NewsArticle.id, NewsArticle.entities_extracted)
            .filter(NewsArticle.entities_extracted.isnot(None))
            .order_by(NewsArticle.published_at.desc())
            .limit(5000)
            .all()
        )

        # Count pair co-occurrences and collect evidence article IDs
        pair_count: Counter[tuple[int, int]] = Counter()
        pair_articles: dict[tuple[int, int], list[int]] = defaultdict(list)

        for art_id, extracted_data in articles:
            extracted = extracted_data or []
            art_texts = [
                e["text"].lower()
                for e in extracted
                if isinstance(e, dict) and e.get("text")
            ]

            matched_ids: set[int] = set()
            for text in art_texts:
                eid = name_to_id.get(text)
                if eid is not None:
                    matched_ids.add(eid)

            ids_sorted = sorted(matched_ids)
            for i in range(len(ids_sorted)):
                for j in range(i + 1, len(ids_sorted)):
                    pair = (ids_sorted[i], ids_sorted[j])
                    pair_count[pair] += 1
                    pair_articles[pair].append(art_id)
        del articles

        # Create relationships for frequent co-occurrences
        for (src, tgt), count in pair_count.items():
            if count < min_cooccurrence:
                continue
            # Strength proportional to count, capped at 1.0
            strength = min(1.0, round(0.2 + 0.2 * math.log1p(count), 3))
            confidence = min(1.0, round(0.4 + 0.15 * math.log1p(count), 3))
            evidence_articles = pair_articles[(src, tgt)][:20]  # cap evidence list
            created += _upsert_relationship(
                db,
                source_id=src,
                target_id=tgt,
                rel_type="co_occurs_with",
                strength=strength,
                confidence=confidence,
                evidence_item={
                    "method": "co_occurrence",
                    "count": count,
                    "article_ids": evidence_articles,
                },
            )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return created


# -- Strategy D: TTP overlap ------------------------------------------------


def _discover_ttp_overlaps(min_confidence: float) -> int:
    """
    Cyber-attribution records that share a high proportion of TTPs
    may indicate coordination or shared tooling.  Create relationships
    between the corresponding Entity records.
    """
    from backend.models.cyber import CyberAttribution
    from backend.models.entities import Entity

    db: Session = SessionLocal()
    created = 0

    try:
        attributions = db.query(CyberAttribution).all()
        if len(attributions) < 2:
            return 0

        # Build entity lookup by name (lowercase) for linking
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        name_to_entity: dict[str, int] = {}
        for ent in entities:
            name_to_entity[ent.name.lower()] = ent.id
            if ent.aliases:
                for alias in ent.aliases:
                    if isinstance(alias, str) and alias.strip():
                        name_to_entity[alias.strip().lower()] = ent.id

        # Resolve each attribution to an entity_id (if one exists)
        attr_entity_map: dict[int, int] = {}  # attribution.id -> entity.id
        for attr in attributions:
            eid = name_to_entity.get(attr.actor_name.lower())
            if eid is not None:
                attr_entity_map[attr.id] = eid
            elif attr.aliases:
                for alias in attr.aliases:
                    if isinstance(alias, str):
                        eid = name_to_entity.get(alias.strip().lower())
                        if eid is not None:
                            attr_entity_map[attr.id] = eid
                            break

        # Compare TTP lists pairwise
        for i in range(len(attributions)):
            ttps_a = set(attributions[i].known_ttps or [])
            if not ttps_a:
                continue
            eid_a = attr_entity_map.get(attributions[i].id)
            if eid_a is None:
                continue

            for j in range(i + 1, len(attributions)):
                ttps_b = set(attributions[j].known_ttps or [])
                if not ttps_b:
                    continue
                eid_b = attr_entity_map.get(attributions[j].id)
                if eid_b is None or eid_b == eid_a:
                    continue

                overlap = ttps_a & ttps_b
                union = ttps_a | ttps_b
                if not union:
                    continue

                jaccard = len(overlap) / len(union)
                if jaccard < min_confidence:
                    continue

                # Determine relationship type based on overlap degree
                rel_type = (
                    "shares_infrastructure"
                    if jaccard >= 0.7
                    else "possibly_related"
                )

                created += _upsert_relationship(
                    db,
                    source_id=eid_a,
                    target_id=eid_b,
                    rel_type=rel_type,
                    strength=round(jaccard, 3),
                    confidence=round(jaccard, 3),
                    evidence_item={
                        "method": "ttp_overlap",
                        "shared_ttps": sorted(overlap),
                        "jaccard": round(jaccard, 3),
                        "actor_a": attributions[i].actor_name,
                        "actor_b": attributions[j].actor_name,
                    },
                )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return created


# -- Relationship upsert helper ---------------------------------------------


def _upsert_relationship(
    db: Session,
    source_id: int,
    target_id: int,
    rel_type: str,
    strength: float,
    confidence: float,
    evidence_item: dict,
) -> int:
    """
    Create or update an EntityRelationship.  Returns 1 if a new row was
    created, 0 if an existing row was updated.
    """
    from backend.models.entities import EntityRelationship

    # Normalise pair order so (A,B) and (B,A) are the same edge
    lo, hi = min(source_id, target_id), max(source_id, target_id)

    existing = (
        db.query(EntityRelationship)
        .filter(
            EntityRelationship.source_entity_id == lo,
            EntityRelationship.target_entity_id == hi,
            EntityRelationship.relationship_type == rel_type,
        )
        .first()
    )

    now = datetime.now(timezone.utc)

    if existing is not None:
        # Strengthen existing relationship
        existing.strength = max(existing.strength or 0.0, strength)
        existing.confidence = max(existing.confidence or 0.0, confidence)
        existing.last_seen = now
        # Append evidence (avoid duplicates by capping list size)
        ev = existing.evidence or []
        if len(ev) < 50:
            ev.append(evidence_item)
            existing.evidence = ev
        return 0

    rel = EntityRelationship(
        source_entity_id=lo,
        target_entity_id=hi,
        relationship_type=rel_type,
        strength=strength,
        confidence=confidence,
        evidence=[evidence_item],
        first_seen=now,
        last_seen=now,
        active=True,
    )
    db.add(rel)
    return 1


# ===================================================================
# 4. Trend Detection
# ===================================================================


def detect_entity_trends(days: int = 7) -> dict[str, Any]:
    """
    Identify entities with statistically significant increases in news mentions.

    Returns:
        {
            "trending": [{entity_id, name, entity_type, z_score, recent_count, prev_count}],
            "new_entities": [{entity_id, name, entity_type, first_seen_date, mention_count}],
        }
    """
    from backend.models.entities import Entity
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    result: dict[str, Any] = {"trending": [], "new_entities": []}

    try:
        now = datetime.now(timezone.utc)
        recent_start = now - timedelta(days=days)
        prev_start = now - timedelta(days=days * 2)

        # Collect articles in both windows
        recent_articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= recent_start,
                NewsArticle.entities_extracted.isnot(None),
            )
            .all()
        )
        prev_articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= prev_start,
                NewsArticle.published_at < recent_start,
                NewsArticle.entities_extracted.isnot(None),
            )
            .all()
        )

        def _count_mentions(articles: list) -> Counter:
            counts: Counter[str] = Counter()
            for art in articles:
                for ent in (art.entities_extracted or []):
                    if isinstance(ent, dict) and ent.get("text"):
                        counts[ent["text"].lower()] += 1
            return counts

        recent_counts = _count_mentions(recent_articles)
        prev_counts = _count_mentions(prev_articles)

        # Build entity name -> entity lookup
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        name_to_entity: dict[str, Entity] = {}
        for ent in entities:
            name_to_entity[ent.name.lower()] = ent
            if ent.aliases:
                for alias in ent.aliases:
                    if isinstance(alias, str) and alias.strip():
                        name_to_entity[alias.strip().lower()] = ent

        # Compute z-scores for entities with mentions in both periods
        all_names = set(recent_counts.keys()) | set(prev_counts.keys())

        # Use all previous counts to compute mean and std of the baseline period
        prev_values = np.array(
            [prev_counts.get(name, 0) for name in all_names], dtype=np.float64
        )
        mean_prev = float(np.mean(prev_values)) if len(prev_values) > 0 else 0.0
        std_prev = float(np.std(prev_values)) if len(prev_values) > 0 else 1.0
        if std_prev == 0.0:
            std_prev = 1.0

        for name in all_names:
            rc = recent_counts.get(name, 0)
            pc = prev_counts.get(name, 0)
            z_score = (rc - pc) / std_prev if std_prev > 0 else 0.0

            if z_score <= 1.5:
                continue

            ent = name_to_entity.get(name)
            if ent is not None:
                result["trending"].append(
                    {
                        "entity_id": ent.id,
                        "name": ent.name,
                        "entity_type": ent.entity_type,
                        "z_score": round(z_score, 2),
                        "recent_count": rc,
                        "prev_count": pc,
                        "label": ent.name,
                        "change": rc - pc,
                        "direction": "up" if rc > pc else "down",
                    }
                )
            elif rc >= 3 and len(name) > 2:
                etype = "unknown"
                for tag_name in ["ORG", "PERSON", "GPE", "LOC", "EVENT"]:
                    for art in recent_articles:
                        for e in (art.entities_extracted or []):
                            if isinstance(e, dict) and e.get("text", "").lower() == name and e.get("label") == tag_name:
                                etype = tag_name.lower()
                                break
                        if etype != "unknown":
                            break

                result["trending"].append(
                    {
                        "entity_id": None,
                        "name": name.title(),
                        "entity_type": etype,
                        "z_score": round(z_score, 2),
                        "recent_count": rc,
                        "prev_count": pc,
                        "label": name.title(),
                        "change": rc - pc,
                        "direction": "up" if rc > pc else "down",
                    }
                )

        result["trending"].sort(key=lambda x: x["z_score"], reverse=True)
        result["trending"] = result["trending"][:20]

        # --- New entities (appeared only in the recent window) ---
        for name in recent_counts:
            if name in prev_counts:
                continue
            if recent_counts[name] < 2 or len(name) <= 2:
                continue

            ent = name_to_entity.get(name)
            if ent is not None:
                result["new_entities"].append(
                    {
                        "entity_id": ent.id,
                        "name": ent.name,
                        "type": ent.entity_type,
                        "first_seen": ent.created_at.isoformat() if ent.created_at else None,
                        "mention_count": recent_counts[name],
                    }
                )
            else:
                etype = "unknown"
                for art in recent_articles:
                    for e in (art.entities_extracted or []):
                        if isinstance(e, dict) and e.get("text", "").lower() == name:
                            etype = (e.get("label") or "unknown").lower()
                            break
                    if etype != "unknown":
                        break
                result["new_entities"].append(
                    {
                        "entity_id": None,
                        "name": name.title(),
                        "type": etype,
                        "first_seen": recent_start.isoformat(),
                        "mention_count": recent_counts[name],
                    }
                )

        result["new_entities"].sort(
            key=lambda x: x["mention_count"], reverse=True
        )
        result["new_entities"] = result["new_entities"][:15]

    except Exception:
        logger.exception("Trend detection failed")
    finally:
        db.close()

    logger.info(
        "Trend detection: %d trending, %d new entities",
        len(result["trending"]),
        len(result["new_entities"]),
    )
    return result


# ===================================================================
# 5. Graph Analysis
# ===================================================================


def analyze_knowledge_graph() -> dict[str, Any]:
    """
    Run network-science metrics on the entity knowledge graph.

    Returns:
        {
            "node_count": int,
            "edge_count": int,
            "pagerank": [{entity_id, name, score}],
            "betweenness": [{entity_id, name, score}],
            "communities": [{community_id, size, members: [{entity_id, name}]}],
            "degree_distribution": {degree: count},
        }
    """
    import networkx as nx

    from backend.models.entities import Entity, EntityRelationship

    db: Session = SessionLocal()
    result: dict[str, Any] = {
        "node_count": 0,
        "edge_count": 0,
        "pagerank": [],
        "betweenness": [],
        "communities": [],
        "degree_distribution": {},
    }

    try:
        relationships = (
            db.query(EntityRelationship)
            .filter(EntityRelationship.active.is_(True))
            .all()
        )
        if not relationships:
            return result

        G = nx.Graph()
        for rel in relationships:
            weight = rel.strength or 0.5
            if G.has_edge(rel.source_entity_id, rel.target_entity_id):
                # Accumulate weight for multi-type edges
                G[rel.source_entity_id][rel.target_entity_id]["weight"] += weight
            else:
                G.add_edge(
                    rel.source_entity_id,
                    rel.target_entity_id,
                    weight=weight,
                )

        result["node_count"] = G.number_of_nodes()
        result["edge_count"] = G.number_of_edges()

        if G.number_of_nodes() == 0:
            return result

        # Build entity name lookup
        entity_ids = list(G.nodes())
        entity_map: dict[int, str] = {}
        for ent in db.query(Entity).filter(Entity.id.in_(entity_ids)).all():
            entity_map[ent.id] = ent.name

        # -- PageRank --
        pr = nx.pagerank(G, weight="weight")
        pr_sorted = sorted(pr.items(), key=lambda x: x[1], reverse=True)[:20]
        result["pagerank"] = [
            {
                "entity_id": eid,
                "name": entity_map.get(eid, "unknown"),
                "score": round(score, 6),
            }
            for eid, score in pr_sorted
        ]

        # -- Betweenness centrality --
        bc = nx.betweenness_centrality(G, weight="weight")
        bc_sorted = sorted(bc.items(), key=lambda x: x[1], reverse=True)[:20]
        result["betweenness"] = [
            {
                "entity_id": eid,
                "name": entity_map.get(eid, "unknown"),
                "score": round(score, 6),
            }
            for eid, score in bc_sorted
        ]

        # -- Community detection (Louvain) --
        try:
            communities = nx.community.louvain_communities(
                G, weight="weight", seed=42
            )
            for idx, community in enumerate(communities):
                members = [
                    {
                        "entity_id": eid,
                        "name": entity_map.get(eid, "unknown"),
                    }
                    for eid in sorted(community)
                ]
                result["communities"].append(
                    {
                        "community_id": idx,
                        "size": len(community),
                        "members": members[:50],  # cap for readability
                    }
                )
            result["communities"].sort(key=lambda c: c["size"], reverse=True)
        except Exception:
            logger.warning("Community detection failed — networkx version may lack Louvain")

        # -- Degree distribution --
        degree_counts: Counter[int] = Counter()
        for _node, degree in G.degree():
            degree_counts[degree] += 1
        result["degree_distribution"] = dict(sorted(degree_counts.items()))

    except Exception:
        logger.exception("Knowledge graph analysis failed")
    finally:
        db.close()

    logger.info(
        "Graph analysis: %d nodes, %d edges, %d communities",
        result["node_count"],
        result["edge_count"],
        len(result["communities"]),
    )
    return result


# ===================================================================
# 6. Trending Topic Extraction
# ===================================================================


def extract_trending_topics(days: int = 7, top_n: int = 30) -> list[dict[str, Any]]:
    """
    Use TF-IDF across recent news articles to extract algorithmically trending
    topics with momentum scoring (accelerating vs declining).

    Returns list of topics with:
    - term, tfidf_score, momentum (positive = accelerating), article_count,
      countries, sentiment_avg, sample_titles
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    topics = []

    try:
        now = datetime.now(timezone.utc)
        recent_start = now - timedelta(days=days)
        prev_start = now - timedelta(days=days * 2)

        recent_articles = (
            db.query(NewsArticle)
            .filter(NewsArticle.published_at >= recent_start)
            .order_by(NewsArticle.published_at.desc())
            .limit(2000)
            .all()
        )
        prev_articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= prev_start,
                NewsArticle.published_at < recent_start,
            )
            .order_by(NewsArticle.published_at.desc())
            .limit(2000)
            .all()
        )

        if len(recent_articles) < 3:
            return topics

        # Build corpus from recent articles
        def _clean(raw: str) -> str:
            t = _html.unescape(raw)
            t = _re.sub(r'<[^>]+>', ' ', t)
            return t

        recent_texts = []
        for art in recent_articles:
            text = _clean(f"{art.title or ''}. {(art.content or '')[:300]}")
            recent_texts.append(text)

        prev_texts = []
        for art in prev_articles:
            text = _clean(f"{art.title or ''}. {(art.content or '')[:300]}")
            prev_texts.append(text)

        # TF-IDF on recent articles
        stop_words = list({
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
            'should', 'may', 'might', 'shall', 'can', 'to', 'of', 'in', 'for',
            'on', 'with', 'at', 'by', 'from', 'as', 'into', 'through', 'during',
            'before', 'after', 'above', 'below', 'between', 'and', 'but', 'or',
            'not', 'no', 'nor', 'so', 'yet', 'both', 'each', 'few', 'more',
            'most', 'other', 'some', 'such', 'than', 'too', 'very', 'just',
            'about', 'up', 'out', 'then', 'that', 'this', 'it', 'its', 'his',
            'her', 'he', 'she', 'they', 'them', 'their', 'we', 'our', 'you',
            'your', 'my', 'me', 'him', 'who', 'whom', 'which', 'what', 'when',
            'where', 'how', 'why', 'all', 'if', 'also', 'said', 'says', 'new',
            'one', 'two', 'like', 'get', 'make', 'know', 'see', 'well', 'now',
            'way', 'first', 'even', 'back', 'made', 'over', 'us', 'much',
            'reuters', 'ap', 'afp', 'nbsp', 'amp', 'quot', 'ndash', 'mdash',
            'lsquo', 'rsquo', 'ldquo', 'rdquo', 'hellip',
            'news', 'people', 'world', 'time', 'year', 'years', 'day', 'days',
            'week', 'month', 'today', 'report', 'reports', 'according',
            'government', 'country', 'countries', 'state', 'states', 'nation',
            'official', 'officials', 'international', 'global', 'latest',
            'read', 'more', 'click', 'here', 'follow', 'share', 'comment',
            'comments', 'update', 'updates', 'breaking', 'live', 'watch',
            'video', 'photo', 'photos', 'image', 'images', 'source', 'sources',
            'told', 'say', 'saying', 'called', 'announced', 'according',
            'minister', 'president', 'party', 'million', 'billion',
            'per', 'cent', 'percent', 'number', 'going', 'want', 'need',
            'think', 'come', 'came', 'take', 'took', 'give', 'gave', 'got',
            'thing', 'things', 'long', 'last', 'still', 'since', 'part',
            'use', 'used', 'using', 'look', 'looking', 'ago',
            'bbc', 'cnn', 'nbc', 'fox', 'abc', 'nyt', 'man', 'men', 'woman',
            'women', 'child', 'children', 'old', 'young', 'big', 'small',
            'full', 'half', 'left', 'right', 'high', 'low', 'set', 'run',
            'end', 'top', 'best', 'good', 'bad', 'work', 'works', 'show',
            'shows', 'point', 'case', 'group', 'groups', 'area', 'line',
            'home', 'help', 'face', 'head', 'hand', 'move', 'play', 'plays',
            'turn', 'start', 'began', 'begin', 'keep', 'place', 'found',
            'including', 'several', 'around', 'different', 'away', 'every',
            'city', 'plan', 'short', 'shorts', 'roundup',
        })

        vectorizer = TfidfVectorizer(
            max_features=500,
            ngram_range=(1, 3),
            min_df=2,
            max_df=0.7,
            stop_words=stop_words,
            token_pattern=r'(?u)\b[A-Za-z][A-Za-z-]{2,}\b',
        )

        recent_tfidf = vectorizer.fit_transform(recent_texts)
        feature_names = vectorizer.get_feature_names_out()

        # Average TF-IDF score per term across recent articles
        recent_scores = np.asarray(recent_tfidf.mean(axis=0)).flatten()

        # Count term frequency in previous period for momentum
        if prev_texts:
            try:
                prev_tfidf = vectorizer.transform(prev_texts)
                prev_scores = np.asarray(prev_tfidf.mean(axis=0)).flatten()
            except Exception:
                prev_scores = np.zeros_like(recent_scores)
        else:
            prev_scores = np.zeros_like(recent_scores)

        # Build topic entries
        top_indices = np.argsort(recent_scores)[::-1][:top_n * 2]

        for idx in top_indices:
            term = feature_names[idx]
            score = float(recent_scores[idx])
            prev_score = float(prev_scores[idx]) if idx < len(prev_scores) else 0

            if score < 0.01:
                continue

            # Momentum: how much is this topic accelerating
            if prev_score > 0:
                momentum = (score - prev_score) / prev_score
            elif score > 0:
                momentum = 1.0  # new topic
            else:
                momentum = 0.0

            # Find articles containing this term
            matching_articles = []
            term_lower = term.lower()
            for art in recent_articles:
                if term_lower in (art.title or '').lower() or term_lower in (art.content or '')[:500].lower():
                    matching_articles.append(art)

            if not matching_articles:
                continue

            # Aggregate metadata
            countries = Counter()
            sentiments = []
            for art in matching_articles:
                if art.country_codes:
                    for c in art.country_codes:
                        countries[c] += 1
                if art.sentiment_score is not None:
                    sentiments.append(art.sentiment_score)

            topics.append({
                "term": term,
                "tfidf_score": round(score, 4),
                "momentum": round(momentum, 3),
                "momentum_label": "surging" if momentum > 0.5 else ("rising" if momentum > 0 else ("declining" if momentum < -0.3 else "stable")),
                "article_count": len(matching_articles),
                "countries": [{"code": c, "count": n} for c, n in countries.most_common(5)],
                "sentiment_avg": round(float(np.mean(sentiments)), 3) if sentiments else 0,
                "sample_titles": [art.title for art in matching_articles[:5]],
                "event_types": list(set(art.event_type for art in matching_articles if art.event_type))[:5],
            })

        # Sort by composite score: tfidf * (1 + momentum_bonus)
        topics.sort(key=lambda t: t["tfidf_score"] * (1 + max(0, t["momentum"])), reverse=True)
        topics = topics[:top_n]

    except Exception:
        logger.exception("Trending topic extraction failed")
    finally:
        db.close()

    logger.info("Trending topics: %d extracted", len(topics))
    return topics


# ===================================================================
# 7. Policy Impact Analysis
# ===================================================================


def analyze_policy_impact() -> list[dict[str, Any]]:
    """
    Detect policy/regulatory events from news and estimate their economic impact
    using country economic indicators, trade data, and market reactions.
    """
    from backend.models.news import NewsArticle
    from backend.models.countries import CountryProfile

    db: Session = SessionLocal()
    impacts = []

    try:
        now = datetime.now(timezone.utc)
        d14 = now - timedelta(days=14)

        # Find policy-related articles
        policy_articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= d14,
                NewsArticle.event_type.in_(['policy', 'economic', 'election']),
            )
            .order_by(NewsArticle.published_at.desc())
            .all()
        )

        if not policy_articles:
            return impacts

        # Policy keywords and their economic sectors
        policy_sectors = {
            "tariff": {"sector": "trade", "impact_direction": "negative", "gdp_weight": 0.15},
            "sanctions": {"sector": "trade", "impact_direction": "negative", "gdp_weight": 0.2},
            "regulation": {"sector": "business", "impact_direction": "mixed", "gdp_weight": 0.1},
            "safety act": {"sector": "technology", "impact_direction": "negative", "gdp_weight": 0.08},
            "data protection": {"sector": "technology", "impact_direction": "mixed", "gdp_weight": 0.08},
            "tax": {"sector": "fiscal", "impact_direction": "mixed", "gdp_weight": 0.12},
            "subsidy": {"sector": "industry", "impact_direction": "positive", "gdp_weight": 0.05},
            "trade deal": {"sector": "trade", "impact_direction": "positive", "gdp_weight": 0.1},
            "trade agreement": {"sector": "trade", "impact_direction": "positive", "gdp_weight": 0.1},
            "interest rate": {"sector": "monetary", "impact_direction": "mixed", "gdp_weight": 0.15},
            "rate hike": {"sector": "monetary", "impact_direction": "negative", "gdp_weight": 0.12},
            "rate cut": {"sector": "monetary", "impact_direction": "positive", "gdp_weight": 0.12},
            "deregulat": {"sector": "business", "impact_direction": "positive", "gdp_weight": 0.06},
            "nationali": {"sector": "industry", "impact_direction": "negative", "gdp_weight": 0.15},
            "privatiz": {"sector": "industry", "impact_direction": "positive", "gdp_weight": 0.1},
            "embargo": {"sector": "trade", "impact_direction": "negative", "gdp_weight": 0.2},
            "ban": {"sector": "trade", "impact_direction": "negative", "gdp_weight": 0.08},
            "immigration": {"sector": "labor", "impact_direction": "mixed", "gdp_weight": 0.05},
            "defense spending": {"sector": "military", "impact_direction": "mixed", "gdp_weight": 0.04},
            "climate": {"sector": "environment", "impact_direction": "mixed", "gdp_weight": 0.06},
            "ai regulation": {"sector": "technology", "impact_direction": "mixed", "gdp_weight": 0.07},
        }

        # Get economic context for countries
        profiles = {p.country_code: p for p in db.query(CountryProfile).all()}

        # Get GDP data
        gdp_data = {}
        try:
            from backend.models.indicators import EconomicIndicator
            rows = db.execute(text("""
                SELECT country_code, value FROM economic_indicators
                WHERE indicator_code = 'NY.GDP.MKTP.CD'
                ORDER BY year DESC
            """)).fetchall()
            for code, val in rows:
                if code not in gdp_data and val:
                    gdp_data[code] = val
        except Exception:
            pass

        # Get recent market reactions per country
        market_reactions = {}
        try:
            rows = db.execute(text("""
                SELECT country_code, AVG(daily_return_pct) as avg_ret,
                       MIN(daily_return_pct) as worst_day
                FROM market_indices
                WHERE date >= CURRENT_DATE - INTERVAL '14 days'
                GROUP BY country_code
            """)).fetchall()
            for code, avg_ret, worst in rows:
                market_reactions[code] = {"avg_return": float(avg_ret or 0), "worst_day": float(worst or 0)}
        except Exception:
            pass

        # Analyze each policy article
        seen_policies = set()
        for art in policy_articles:
            title_lower = (art.title or '').lower()
            content_lower = (art.content or '')[:500].lower()
            full_text = f"{title_lower} {content_lower}"

            matched_policies = []
            for keyword, info in policy_sectors.items():
                if keyword in full_text:
                    matched_policies.append((keyword, info))

            if not matched_policies:
                continue

            primary_country = art.primary_country
            countries = art.country_codes or []
            if primary_country and primary_country not in countries:
                countries = [primary_country] + countries

            for country in countries[:2]:
                policy_key = f"{country}:{matched_policies[0][0]}"
                if policy_key in seen_policies:
                    continue
                seen_policies.add(policy_key)

                profile = profiles.get(country)
                gdp = gdp_data.get(country, 0)
                market = market_reactions.get(country, {})

                for keyword, info in matched_policies[:1]:
                    # Estimate GDP impact
                    gdp_impact_pct = info["gdp_weight"]
                    if info["impact_direction"] == "negative":
                        gdp_impact_pct = -gdp_impact_pct
                    elif info["impact_direction"] == "mixed":
                        gdp_impact_pct = gdp_impact_pct * (art.sentiment_score or 0)

                    gdp_impact_usd = gdp * abs(gdp_impact_pct) if gdp else 0

                    impact = {
                        "country_code": country,
                        "policy_type": keyword,
                        "sector": info["sector"],
                        "title": art.title,
                        "source": art.source_name,
                        "date": art.published_at.isoformat() if art.published_at else None,
                        "url": art.source_url,
                        "sentiment": art.sentiment_score,
                        "impact_direction": info["impact_direction"],
                        "estimated_gdp_impact_pct": round(gdp_impact_pct * 100, 2),
                        "estimated_gdp_impact_usd": round(gdp_impact_usd, 0),
                        "market_reaction": market,
                        "country_risk": profile.overall_risk if profile else None,
                        "severity": art.severity or 0.5,
                    }
                    impacts.append(impact)

        impacts.sort(key=lambda x: abs(x.get("estimated_gdp_impact_pct", 0)), reverse=True)

    except Exception:
        logger.exception("Policy impact analysis failed")
    finally:
        db.close()

    logger.info("Policy impact analysis: %d impacts assessed", len(impacts))
    return impacts


# ===================================================================
# 8. Cyber-Business Impact Analysis
# ===================================================================


def analyze_cyber_business_impact() -> list[dict[str, Any]]:
    """
    When a major cyber attack hits, estimate business impact using severity,
    target sector, affected entities, and historical cost data.
    """
    from backend.models.cyber import CyberThreat
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    impacts = []

    try:
        now = datetime.now(timezone.utc)
        d7 = now - timedelta(days=7)

        # Get recent high-severity cyber threats
        threats = (
            db.query(CyberThreat)
            .filter(CyberThreat.created_at >= d7)
            .order_by(CyberThreat.severity.desc().nullslast())
            .limit(100)
            .all()
        )

        # Average cost per incident by type (industry estimates in USD millions)
        cost_estimates = {
            "ransomware": 4.5,
            "data_breach": 4.4,
            "apt": 6.0,
            "supply_chain": 8.0,
            "ddos": 0.5,
            "phishing": 1.2,
            "zero_day": 5.0,
            "malware": 2.0,
            "vulnerability": 1.5,
        }

        # Sector multipliers (critical infrastructure costs more)
        sector_multipliers = {
            "financial": 2.5,
            "healthcare": 2.0,
            "energy": 2.0,
            "government": 1.8,
            "technology": 1.5,
            "manufacturing": 1.3,
            "retail": 1.0,
            "education": 0.8,
            "telecommunications": 1.7,
        }

        # Find related news articles for each major threat
        for threat in threats:
            severity = threat.severity or 0.3
            if severity < 0.5:
                continue

            threat_type = (threat.threat_type or 'malware').lower()
            base_cost = cost_estimates.get(threat_type, 2.0)

            # Try to find the target sector from the description or related articles
            desc_lower = (threat.description or '').lower()
            sector = "general"
            sector_mult = 1.0
            for s, mult in sector_multipliers.items():
                if s in desc_lower:
                    sector = s
                    sector_mult = mult
                    break

            estimated_cost = base_cost * sector_mult * severity * 1e6

            # Find related articles
            related_articles = []
            if threat.description:
                search_terms = threat.description.split()[:3]
                for term in search_terms:
                    if len(term) > 4:
                        arts = (
                            db.query(NewsArticle)
                            .filter(
                                NewsArticle.published_at >= d7,
                                NewsArticle.title.ilike(f"%{term}%"),
                            )
                            .limit(3)
                            .all()
                        )
                        related_articles.extend(arts)
                        if related_articles:
                            break

            impact = {
                "threat_id": threat.id,
                "threat_type": threat.threat_type,
                "description": threat.description,
                "severity": severity,
                "affected_sector": sector,
                "estimated_cost_usd": round(estimated_cost, 0),
                "cost_basis": f"${base_cost}M base × {sector_mult} sector × {severity:.1f} severity",
                "attributed_country": threat.attributed_country,
                "created_at": threat.created_at.isoformat() if threat.created_at else None,
                "related_articles": [
                    {"title": a.title, "url": a.source_url}
                    for a in related_articles[:3]
                ],
                "business_disruption_days": int(severity * 14),
                "data_records_at_risk": int(severity * 1e6) if threat_type in ('data_breach', 'ransomware') else 0,
            }
            impacts.append(impact)

        impacts.sort(key=lambda x: x["estimated_cost_usd"], reverse=True)

    except Exception:
        logger.exception("Cyber business impact analysis failed")
    finally:
        db.close()

    logger.info("Cyber business impact: %d high-impact threats assessed", len(impacts))
    return impacts


# ===================================================================
# 9. Continuous Correlation Discovery
# ===================================================================


async def run_continuous_discovery():
    """
    Runs every 30 minutes to discover NEW correlations incrementally.
    Unlike the full correlation run, this focuses on recent data changes.
    """
    import asyncio
    logger.info("Running continuous correlation discovery")

    try:
        from backend.analysis.correlation import (
            correlate_news_sentiment,
            correlate_market_conflict,
            build_causal_chains,
        )
        news_corrs = await asyncio.to_thread(correlate_news_sentiment)
        market_corrs = await asyncio.to_thread(correlate_market_conflict)
        causal = await asyncio.to_thread(build_causal_chains)

        logger.info(
            "Continuous discovery: %d news sentiment, %d market, %d causal chains",
            len(news_corrs), len(market_corrs), len(causal)
        )
    except Exception:
        logger.exception("Continuous discovery failed")

    try:
        topics = await asyncio.to_thread(extract_trending_topics)
        logger.info("Refreshed trending topics: %d", len(topics))
    except Exception:
        logger.exception("Trending topics refresh failed")


# ===================================================================
# 10. Entity Resolution and Deduplication
# ===================================================================

_TITLE_PREFIXES = [
    "president ", "prime minister ", "minister ", "dr. ", "mr. ", "mrs. ",
    "ms. ", "sir ", "lord ", "lady ", "general ", "admiral ", "colonel ",
    "king ", "queen ", "prince ", "princess ", "sultan ", "emir ",
    "ayatollah ", "sheikh ", "senator ", "governor ", "mayor ",
    "chancellor ", "secretary ", "ambassador ",
]


def _strip_titles(name: str) -> str:
    """Remove honorifics/titles from a name for comparison purposes."""
    lowered = name.lower().strip()
    for prefix in _TITLE_PREFIXES:
        if lowered.startswith(prefix):
            lowered = lowered[len(prefix):]
            break
    return lowered.strip()


def resolve_entities(similarity_threshold: float = 0.85) -> dict[str, int]:
    """
    Find and merge duplicate Entity records using fuzzy name matching
    and embedding similarity.

    Returns {"groups_found": N, "entities_merged": M}.
    """
    from backend.models.entities import Entity, EntityEmbedding, EntityRelationship

    db: Session = SessionLocal()
    stats = {"groups_found": 0, "entities_merged": 0}

    try:
        entities = db.query(Entity).filter(Entity.active.is_(True)).all()
        if len(entities) < 2:
            return stats

        # --- Strategy A: Fuzzy name matching within same type ---
        type_groups: dict[str, list[Entity]] = defaultdict(list)
        for ent in entities:
            type_groups[ent.entity_type].append(ent)

        # Union-find for grouping duplicates
        parent: dict[int, int] = {e.id: e.id for e in entities}

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for etype, group in type_groups.items():
            if len(group) < 2:
                continue
            for i in range(len(group)):
                name_i = _strip_titles(group[i].name)
                if len(name_i) < 3:
                    continue
                for j in range(i + 1, len(group)):
                    name_j = _strip_titles(group[j].name)
                    if len(name_j) < 3:
                        continue
                    if _fuzzy_ratio(name_i, name_j) >= similarity_threshold:
                        union(group[i].id, group[j].id)

        # --- Strategy B: Embedding similarity (matrix approach) ---
        emb_rows = db.query(
            EntityEmbedding.entity_id, EntityEmbedding.embedding
        ).all()
        if len(emb_rows) >= 2:
            emb_entity_ids = [r[0] for r in emb_rows if r[1]]
            emb_vectors = np.array(
                [r[1] for r in emb_rows if r[1]], dtype=np.float32,
            )
            del emb_rows

            entity_type_map = {e.id: e.entity_type for e in entities}

            norms = np.linalg.norm(emb_vectors, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            emb_normed = emb_vectors / norms
            del emb_vectors, norms

            for etype in set(entity_type_map.values()):
                type_indices = [
                    i for i, eid in enumerate(emb_entity_ids)
                    if entity_type_map.get(eid) == etype
                ]
                if len(type_indices) < 2:
                    continue
                sub = emb_normed[type_indices]
                sim_matrix = sub @ sub.T
                for i in range(len(type_indices)):
                    for j in range(i + 1, len(type_indices)):
                        if sim_matrix[i, j] >= similarity_threshold:
                            union(
                                emb_entity_ids[type_indices[i]],
                                emb_entity_ids[type_indices[j]],
                            )

        # --- Collect merge groups ---
        groups: dict[int, list[Entity]] = defaultdict(list)
        entity_by_id = {e.id: e for e in entities}
        for ent in entities:
            root = find(ent.id)
            groups[root].append(ent)

        merge_groups = {k: v for k, v in groups.items() if len(v) > 1}
        stats["groups_found"] = len(merge_groups)

        # --- Execute merges ---
        for _root, members in merge_groups.items():
            # Pick canonical: longest name
            canonical = max(members, key=lambda e: len(e.name))
            others = [m for m in members if m.id != canonical.id]

            # Collect aliases
            all_aliases = list(canonical.aliases or [])
            for other in others:
                if other.name not in all_aliases and other.name != canonical.name:
                    all_aliases.append(other.name)
                for alias in (other.aliases or []):
                    if isinstance(alias, str) and alias not in all_aliases:
                        all_aliases.append(alias)

            canonical.aliases = all_aliases

            # Migrate relationships and deactivate
            for other in others:
                # Update outgoing relationships
                out_rels = (
                    db.query(EntityRelationship)
                    .filter(EntityRelationship.source_entity_id == other.id)
                    .all()
                )
                for rel in out_rels:
                    rel.source_entity_id = canonical.id

                # Update incoming relationships
                in_rels = (
                    db.query(EntityRelationship)
                    .filter(EntityRelationship.target_entity_id == other.id)
                    .all()
                )
                for rel in in_rels:
                    rel.target_entity_id = canonical.id

                other.active = False
                stats["entities_merged"] += 1

        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Entity resolution failed")
        raise
    finally:
        db.close()

    logger.info("Entity resolution: %s", stats)
    return stats


# ===================================================================
# 11. Escalation Forecasting
# ===================================================================

_forecast_cache: dict[str, Any] = {"result": None, "expires": 0.0, "key": ""}


def forecast_escalation(
    days_lookback: int = 30,
    days_forecast: int = 7,
) -> list[dict[str, Any]]:
    """
    ML-based escalation forecast using XGBoost ensemble models.
    Falls back to the heuristic approach if models aren't trained yet.
    """
    try:
        from backend.analysis.prediction_models import get_predictor
        from backend.analysis.feature_store import FeatureStore

        predictor = get_predictor()
        if predictor.is_trained:
            db: Session = SessionLocal()
            try:
                cache_key = f"ml:{days_lookback}:{days_forecast}"
                if (_forecast_cache["result"] is not None
                        and time.time() < _forecast_cache["expires"]
                        and _forecast_cache["key"] == cache_key):
                    return _forecast_cache["result"]

                fs = FeatureStore()
                features = fs.build_feature_matrix(db, period_days=days_lookback)
                predictions = predictor.predict(features)

                from backend.models.countries import Country
                from sqlalchemy import text
                country_names = {}
                for row in db.execute(text(
                    "SELECT code, name FROM countries WHERE code IS NOT NULL"
                )).fetchall():
                    country_names[row[0]] = row[1]

                def _feat(cc, col, default=0.0):
                    if cc in features.index and col in features.columns:
                        v = features.loc[cc, col]
                        return float(v) if v == v else default
                    return default

                econ_by_cc: dict[str, dict] = {}
                try:
                    econ_rows = db.execute(text(
                        "SELECT country_code, indicator_code, value "
                        "FROM economic_indicators "
                        "WHERE indicator_code IN ("
                        "  'FP.CPI.TOTL.ZG', 'GC.DOD.TOTL.GD.ZS',"
                        "  'SL.UEM.TOTL.ZS', 'NY.GDP.MKTP.KD.ZG',"
                        "  'BN.CAB.XOKA.GD.ZS'"
                        ") ORDER BY year DESC"
                    )).fetchall()
                    for er in econ_rows:
                        cc_e = er[0]
                        if cc_e not in econ_by_cc:
                            econ_by_cc[cc_e] = {}
                        if er[1] not in econ_by_cc[cc_e]:
                            econ_by_cc[cc_e][er[1]] = float(er[2]) if er[2] is not None else None
                except Exception:
                    pass

                forecasts = []
                for _, row in predictions.iterrows():
                    cc = row["country_code"]
                    if cc not in country_names:
                        continue
                    risk = float(row.get("overall_risk", 0))
                    if risk < 0.05:
                        continue

                    or_val = _feat(cc, "overall_risk")
                    profile_risk = min(or_val / 100.0, 1.0) if or_val > 1 else or_val
                    ce = _feat(cc, "conflict_event_count")
                    conflict_events = min(ce / 50.0, 1.0)
                    avg_sent = _feat(cc, "avg_sentiment")
                    news_signal = max(-avg_sent, 0.0)
                    gdelt_signal = _feat(cc, "gdelt_conflict_ratio")
                    cz_prim = _feat(cc, "is_primary_conflict_zone")
                    cz_int = _feat(cc, "conflict_zone_intensity")
                    conflict_zone = min(cz_prim * cz_int, 1.0)
                    sc = _feat(cc, "sanctions_count")
                    sanctions_pressure = min(sc / 50.0, 1.0)
                    volume_spike = min(_feat(cc, "gdelt_volume_spike") / 3.0, 1.0)
                    econ_stress = float(row.get("economic_stress", 0))
                    ed = _feat(cc, "energy_dependency")
                    td = _feat(cc, "trade_dependency")
                    dependency_risk = min((ed + td) / 100.0, 1.0)
                    pressure_signal = _feat(cc, "high_risk_pressure_ratio")
                    mv = _feat(cc, "market_volatility")
                    market_vol = min(mv / 5.0, 1.0)
                    policy_activity = _feat(cc, "coercive_policy_ratio")

                    avg_gold = _feat(cc, "gdelt_avg_goldstein")

                    if math.isnan(risk) or math.isinf(risk):
                        risk = profile_risk
                    forecasts.append({
                        "country_code": cc,
                        "country_name": country_names.get(cc, cc),
                        "risk_score": round(risk, 3),
                        "trend": row.get("trend", "moderate"),
                        "event_count": int(_feat(cc, "gdelt_event_volume")),
                        "news_count": int(_feat(cc, "article_count")),
                        "has_active_conflict": bool(row.get("has_active_conflict", False)),
                        "conflict_event_count": int(_feat(cc, "conflict_event_count")),
                        "fatalities": int(_feat(cc, "conflict_fatalities")),
                        "factors": {
                            "profile_risk": round(profile_risk, 3),
                            "conflict_events": round(conflict_events, 3),
                            "news_signal": round(news_signal, 3),
                            "gdelt_signal": round(gdelt_signal, 3),
                            "conflict_zone": round(conflict_zone, 3),
                            "sanctions_pressure": round(sanctions_pressure, 3),
                            "volume_spike": round(volume_spike, 3),
                            "economic_stress": round(econ_stress, 3),
                            "dependency_risk": round(dependency_risk, 3),
                            "pressure_signal": round(pressure_signal, 3),
                            "market_volatility": round(market_vol, 3),
                            "policy_activity": round(policy_activity, 3),
                            "conflict_risk": round(float(row.get("conflict_risk", 0)), 3),
                            "political_instability": round(float(row.get("political_instability", 0)), 3),
                            "cyber_threat": round(float(row.get("cyber_threat", 0)), 3),
                            "confidence": round(float(row.get("confidence", 0)), 3),
                            "avg_news_sentiment": round(avg_sent, 3),
                            "avg_goldstein": round(avg_gold, 2),
                            "gdelt_conflict_ratio": round(gdelt_signal, 3),
                        },
                        "economic_detail": {
                            "inflation": round(econ_by_cc.get(cc, {}).get("FP.CPI.TOTL.ZG"), 1) if econ_by_cc.get(cc, {}).get("FP.CPI.TOTL.ZG") is not None else None,
                            "debt_to_gdp": round(econ_by_cc.get(cc, {}).get("GC.DOD.TOTL.GD.ZS"), 1) if econ_by_cc.get(cc, {}).get("GC.DOD.TOTL.GD.ZS") is not None else None,
                            "unemployment": round(econ_by_cc.get(cc, {}).get("SL.UEM.TOTL.ZS"), 1) if econ_by_cc.get(cc, {}).get("SL.UEM.TOTL.ZS") is not None else None,
                            "gdp_growth": round(econ_by_cc.get(cc, {}).get("NY.GDP.MKTP.KD.ZG"), 1) if econ_by_cc.get(cc, {}).get("NY.GDP.MKTP.KD.ZG") is not None else None,
                            "current_account": round(econ_by_cc.get(cc, {}).get("BN.CAB.XOKA.GD.ZS"), 1) if econ_by_cc.get(cc, {}).get("BN.CAB.XOKA.GD.ZS") is not None else None,
                        },
                        "dependency_detail": {
                            "energy_dependency_pct": round(ed, 1),
                            "trade_exposure": round(td, 1),
                        },
                        "top_risk_factors": row.get("top_risk_factors", []),
                        "model_version": "xgboost_ensemble_v1",
                    })

                forecasts.sort(key=lambda f: f["risk_score"], reverse=True)
                _forecast_cache["result"] = forecasts
                _forecast_cache["expires"] = time.time() + 600
                _forecast_cache["key"] = cache_key
                logger.info("ML forecast: %d countries assessed (model-based)", len(forecasts))
                return forecasts
            finally:
                db.close()
    except Exception:
        logger.info("ML models not available, falling back to heuristic forecast")

    return _forecast_escalation_heuristic(days_lookback, days_forecast)


def _forecast_escalation_heuristic(
    days_lookback: int = 30,
    days_forecast: int = 7,
) -> list[dict[str, Any]]:
    """
    Heuristic fallback escalation forecaster (original weighted-average approach).
    Used when ML models haven't been trained yet.
    """
    from backend.models.events import GeopoliticalEvent
    from backend.models.news import NewsArticle
    from backend.models.countries import CountryProfile, Country
    from sqlalchemy import text

    db: Session = SessionLocal()

    cache_key = f"{days_lookback}:{days_forecast}"
    if (_forecast_cache["result"] is not None
            and time.time() < _forecast_cache["expires"]
            and _forecast_cache["key"] == cache_key):
        db.close()
        return _forecast_cache["result"]

    forecasts: list[dict[str, Any]] = []

    try:
        now = datetime.now(timezone.utc)
        lookback_start = now - timedelta(days=days_lookback)

        country_names: dict[str, str] = {
            c.code: c.name for c in db.query(Country).all()
        }

        # ── 1. Country risk profiles (pre-computed, 0-100 scale) ──
        profiles: dict[str, CountryProfile] = {}
        for p in db.query(CountryProfile).all():
            profiles[p.country_code] = p

        # ── 2. GDELT events aggregated by country (SQL) ──
        CONFLICT_CATS = {"armed_conflict", "protest", "terrorism"}
        d7 = now - timedelta(days=7)
        gdelt_agg: dict[str, dict] = {}
        rows = db.execute(text("""
            SELECT
                COALESCE(country_code, actor1_country) AS cc,
                COUNT(*) AS total,
                SUM(CASE WHEN event_category IN ('armed_conflict','protest','terrorism') THEN 1 ELSE 0 END) AS conflict_count,
                AVG(goldstein_scale) AS avg_goldstein,
                SUM(CASE WHEN goldstein_scale IS NOT NULL THEN 1 ELSE 0 END) AS goldstein_count,
                SUM(CASE WHEN event_date >= :d7 THEN 1 ELSE 0 END) AS recent_count
            FROM geopolitical_events
            WHERE event_date >= :start
              AND COALESCE(country_code, actor1_country) IS NOT NULL
              AND LENGTH(COALESCE(country_code, actor1_country)) = 3
            GROUP BY COALESCE(country_code, actor1_country)
        """), {"start": lookback_start, "d7": d7}).fetchall()
        for r in rows:
            gdelt_agg[r[0]] = {
                "total": int(r[1]), "conflict_count": int(r[2]),
                "avg_goldstein": float(r[3]) if r[3] is not None else 0.0,
                "goldstein_count": int(r[4]), "recent_count": int(r[5]),
            }

        # ── 3. News articles aggregated by country (SQL) ──
        NEWS_CONFLICT_TYPES = {"conflict", "terrorism", "protest", "cyber_attack"}
        news_agg: dict[str, dict] = {}
        rows = db.execute(text("""
            SELECT
                cc.code AS country_code,
                COUNT(*) AS total,
                AVG(na.sentiment_score) AS avg_sentiment,
                SUM(CASE WHEN na.sentiment_score IS NOT NULL THEN 1 ELSE 0 END) AS sentiment_count,
                SUM(CASE WHEN na.event_type IN ('conflict','terrorism','protest','cyber_attack') THEN 1 ELSE 0 END) AS conflict_count
            FROM news_articles na,
                 LATERAL json_array_elements_text(na.country_codes) AS cc(code)
            WHERE na.published_at >= :start
              AND na.country_codes IS NOT NULL
              AND json_typeof(na.country_codes) = 'array'
              AND cc.code IS NOT NULL
              AND LENGTH(cc.code) = 3
            GROUP BY cc.code
        """), {"start": lookback_start}).fetchall()
        for r in rows:
            news_agg[r[0]] = {
                "total": int(r[1]),
                "avg_sentiment": float(r[2]) if r[2] is not None else 0.0,
                "sentiment_count": int(r[3]), "conflict_count": int(r[4]),
            }

        # Pressure tags — load only articles that have them
        pressure_by_country: dict[str, dict] = {}
        pressure_rows = db.execute(text("""
            SELECT na.country_codes, na.pressure_tags
            FROM news_articles na
            WHERE na.published_at >= :start
              AND na.pressure_tags IS NOT NULL
              AND na.pressure_tags::text != '[]'
              AND na.pressure_tags::text != 'null'
        """), {"start": lookback_start}).fetchall()
        for row in pressure_rows:
            cc_list = row[0] or []
            cc_p = None
            for cc_code in cc_list:
                if cc_code and len(cc_code) == 3:
                    cc_p = cc_code
                    break
            if not cc_p:
                continue
            for pt in (row[1] or []):
                tag = pt.get("tag") if isinstance(pt, dict) else None
                if not tag:
                    continue
                if cc_p not in pressure_by_country:
                    pressure_by_country[cc_p] = {}
                pressure_by_country[cc_p][tag] = pressure_by_country[cc_p].get(tag, 0) + 1

        # ── 4. Active conflict zones ──
        # Only the primary_country of active combat zones is flagged as
        # having an active conflict. Peripheral countries_involved get a
        # reduced signal. Territorial/maritime disputes and cyber ops are
        # treated separately — they're geopolitical tensions, not wars.
        conflict_primary: set[str] = set()
        conflict_peripheral: set[str] = set()
        conflict_intensity: dict[str, float] = {}
        conflict_raw_intensity: dict[str, float] = {}
        ACTIVE_STATUSES = ('active_combat', 'escalating', 'stalemate', 'active')
        CYBER_KEYWORDS = {'cyber', 'ransomware', 'hack'}
        DISPUTE_KEYWORDS = {'dispute', 'tensions', 'strait', 'sea ', 'maritime',
                            'territorial', 'border standoff'}
        try:
            rows = db.execute(text(
                "SELECT primary_country, countries_involved, intensity_score, "
                "status, name FROM conflict_zones"
            )).fetchall()
            for row in rows:
                status = (row[3] or "").lower()
                if status not in ACTIVE_STATUSES:
                    continue
                name_lower = (row[4] or "").lower()
                if any(kw in name_lower for kw in CYBER_KEYWORDS):
                    continue
                intensity = float(row[2] or 50)
                primary = row[0]
                involved = row[1] or []
                is_dispute = any(kw in name_lower for kw in DISPUTE_KEYWORDS)
                is_combat = status == 'active_combat'
                if primary:
                    if is_dispute:
                        conflict_peripheral.add(primary)
                        conflict_intensity[primary] = max(
                            conflict_intensity.get(primary, 0), intensity * 0.3,
                        )
                    else:
                        conflict_primary.add(primary)
                        conflict_intensity[primary] = max(
                            conflict_intensity.get(primary, 0), intensity,
                        )
                for c in (involved if isinstance(involved, list) else []):
                    if c and len(c) == 3 and c != primary:
                        conflict_peripheral.add(c)
                        if is_dispute:
                            mult = 0.15
                        elif is_combat:
                            mult = 0.35
                        else:
                            mult = 0.25
                        conflict_intensity[c] = max(
                            conflict_intensity.get(c, 0), intensity * mult,
                        )
                        if is_combat:
                            conflict_raw_intensity[c] = max(
                                conflict_raw_intensity.get(c, 0), intensity,
                            )
        except Exception:
            pass

        # ── 4b. Direct conflict event signal from conflict_events table ──
        # This provides ground-truth anchoring — actual recorded violence.
        conflict_event_counts: dict[str, int] = {}
        conflict_fatalities: dict[str, int] = {}
        try:
            rows = db.execute(text(
                "SELECT country_code, COUNT(*), COALESCE(SUM(fatalities),0) "
                "FROM conflict_events "
                "WHERE event_date >= :cutoff AND country_code IS NOT NULL "
                "GROUP BY country_code"
            ), {"cutoff": lookback_start}).fetchall()
            for row in rows:
                conflict_event_counts[row[0]] = int(row[1])
                conflict_fatalities[row[0]] = int(row[2])
        except Exception:
            pass

        # ── 5. Sanctions pressure ──
        sanctions_count: dict[str, int] = {}
        try:
            rows = db.execute(text(
                "SELECT country_code, COUNT(*) FROM sanction_entries "
                "WHERE country_code IS NOT NULL AND active = true "
                "GROUP BY country_code"
            )).fetchall()
            for row in rows:
                sanctions_count[row[0]] = row[1]
        except Exception:
            pass
        max_sanctions = max(sanctions_count.values()) if sanctions_count else 1

        # ── 6. Economic stress indicators ──
        econ_stress: dict[str, dict] = {}
        try:
            rows = db.execute(text(
                "SELECT country_code, indicator_code, value, year "
                "FROM economic_indicators "
                "WHERE indicator_code IN ("
                "  'FP.CPI.TOTL.ZG',"     # inflation
                "  'GC.DOD.TOTL.GD.ZS',"  # debt/GDP
                "  'SL.UEM.TOTL.ZS',"     # unemployment
                "  'NY.GDP.MKTP.KD.ZG',"  # GDP growth
                "  'BN.CAB.XOKA.GD.ZS'"   # current account
                ") ORDER BY year DESC"
            )).fetchall()
            for row in rows:
                cc_e, ind, val, yr = row[0], row[1], row[2], row[3]
                if cc_e not in econ_stress:
                    econ_stress[cc_e] = {}
                if ind not in econ_stress[cc_e]:
                    econ_stress[cc_e][ind] = float(val) if val is not None else None
        except Exception:
            pass

        # ── 7. Trade exposure / energy dependency ──
        trade_concentration: dict[str, float] = {}
        energy_dep: dict[str, float] = {}
        try:
            rows = db.execute(text(
                "SELECT reporter_code, MAX(import_dependency) "
                "FROM trade_flows "
                "WHERE reporter_code IS NOT NULL AND import_dependency IS NOT NULL "
                "GROUP BY reporter_code"
            )).fetchall()
            for row in rows:
                trade_concentration[row[0]] = min(1.0, float(row[1] or 0) / 30.0)
        except Exception:
            pass
        try:
            rows = db.execute(text(
                "SELECT importer_code, MAX(pct_of_importer_demand) "
                "FROM energy_dependencies "
                "WHERE importer_code IS NOT NULL "
                "GROUP BY importer_code"
            )).fetchall()
            for row in rows:
                energy_dep[row[0]] = min(1.0, float(row[1] or 0))
        except Exception:
            pass

        # ── 8. Market volatility per country ──
        market_volatility: dict[str, float] = {}
        try:
            rows = db.execute(text(
                "SELECT country_code, "
                "  STDDEV(daily_return_pct) as vol, "
                "  AVG(daily_return_pct) as avg_chg, "
                "  COUNT(*) as n "
                "FROM market_indices "
                "WHERE date >= :cutoff AND country_code IS NOT NULL AND daily_return_pct IS NOT NULL "
                "GROUP BY country_code "
                "HAVING COUNT(*) >= 5"
            ), {"cutoff": lookback_start}).fetchall()
            for row in rows:
                cc_m, vol, avg_chg, n = row[0], float(row[1] or 0), float(row[2] or 0), int(row[3])
                vol_signal = min(1.0, vol / 3.0)
                decline_signal = min(1.0, max(0.0, -avg_chg / 2.0))
                market_volatility[cc_m] = 0.6 * vol_signal + 0.4 * decline_signal
        except Exception:
            pass

        # ── 9. Pressure tag aggregation (done in SQL section above) ──

        # ── 10. Policy activity signal ──
        policy_intensity: dict[str, float] = {}
        try:
            rows = db.execute(text(
                "SELECT issuing_country, count(*) as cnt, "
                "  count(CASE WHEN policy_type IN ('sanction','sanctions','embargo','export_control') THEN 1 END) as coercive "
                "FROM policies "
                "WHERE effective_date >= :cutoff AND issuing_country IS NOT NULL "
                "GROUP BY issuing_country"
            ), {"cutoff": lookback_start}).fetchall()
            for row in rows:
                cc_pol, cnt, coercive = row[0], int(row[1]), int(row[2])
                activity = min(1.0, cnt / 30.0)
                coercive_ratio = coercive / max(cnt, 1)
                policy_intensity[cc_pol] = 0.4 * activity + 0.6 * coercive_ratio
        except Exception:
            pass

        # ── Collect all country codes that appear in any source ──
        all_codes = (
            set(profiles.keys())
            | set(gdelt_agg.keys())
            | set(news_agg.keys())
            | conflict_primary
            | conflict_peripheral
        )

        for cc in all_codes:
            if cc not in country_names:
                continue

            profile = profiles.get(cc)
            ga = gdelt_agg.get(cc)
            na = news_agg.get(cc)
            g_total = ga["total"] if ga else 0
            n_total = na["total"] if na else 0

            if not profile and g_total < 3 and n_total < 2:
                continue

            # ── A. Profile risk (0-1) ──
            if profile:
                profile_risk = (profile.overall_risk or 0) / 100.0
            else:
                profile_risk = 0.0

            # ── B. GDELT conflict signal (0-1) ──
            if ga and g_total >= 5:
                gdelt_conflict_ratio = ga["conflict_count"] / g_total
                avg_goldstein = ga["avg_goldstein"]
                goldstein_signal = max(0.0, min(1.0, (5.0 - avg_goldstein) / 10.0))
                gdelt_signal = 0.5 * gdelt_conflict_ratio + 0.5 * goldstein_signal
            elif ga:
                avg_goldstein = ga["avg_goldstein"]
                gdelt_conflict_ratio = 0.0
                gdelt_signal = 0.0
            else:
                gdelt_signal = 0.0
                gdelt_conflict_ratio = 0.0
                avg_goldstein = 0.0

            # ── C. News sentiment signal (0-1) ──
            if na and n_total >= 3:
                avg_news_sentiment = na["avg_sentiment"]
                news_sentiment_risk = max(0.0, min(1.0, (0.0 - avg_news_sentiment) / 1.0))
                news_conflict_ratio = na["conflict_count"] / n_total
                news_signal = 0.6 * news_sentiment_risk + 0.4 * news_conflict_ratio
                if n_total < 10:
                    news_signal *= n_total / 10.0
            elif na:
                avg_news_sentiment = na["avg_sentiment"]
                news_conflict_ratio = 0.0
                news_signal = 0.0
            else:
                news_signal = 0.0
                avg_news_sentiment = 0.0
                news_conflict_ratio = 0.0

            # ── D. Ground-truth conflict events (must come first) ──
            ce_count = conflict_event_counts.get(cc, 0)
            ce_fatal = conflict_fatalities.get(cc, 0)

            # ── D2. Conflict zone signal ──
            # Zone designation is context, not proof. Without ground-truth
            # events the signal stays low. Primary theatres with actual
            # fatalities get the full signal; peripheral or zero-event
            # entries get a fraction.
            cz_intensity = conflict_intensity.get(cc, 0.0)
            if cc in conflict_primary and ce_fatal > 0:
                conflict_zone_signal = max(0.3, min(1.0, cz_intensity))
            elif cc in conflict_primary:
                conflict_zone_signal = min(0.35, cz_intensity * 0.4)
            elif cc in conflict_peripheral and ce_fatal > 0:
                conflict_zone_signal = min(0.3, cz_intensity * 0.5)
            elif cc in conflict_peripheral:
                conflict_zone_signal = min(0.10, cz_intensity * 0.15)
            else:
                conflict_zone_signal = 0.0

            # ── D3. Direct conflict event signal ──
            if ce_count > 0:
                count_signal = min(1.0, ce_count / 50.0)
                fatality_signal = min(1.0, ce_fatal / 200.0)
                conflict_event_signal = 0.4 * count_signal + 0.6 * fatality_signal
            else:
                conflict_event_signal = 0.0

            # ── E. Sanctions pressure (0-1) ──
            sc = sanctions_count.get(cc, 0)
            sanctions_signal = min(1.0, sc / max(max_sanctions * 0.3, 1))

            # ── F. Event volume spike (normalised) ──
            if ga and g_total > 0:
                recent_count = ga["recent_count"]
                prior_count = g_total - recent_count
                prior_daily = prior_count / max(days_lookback - 7, 1)
                recent_daily = recent_count / 7.0
                if prior_daily > 0:
                    spike_ratio = recent_daily / prior_daily
                    volume_spike = max(0.0, min(1.0, (spike_ratio - 1.0) / 2.0))
                else:
                    volume_spike = 0.5 if recent_count > 0 else 0.0
            else:
                volume_spike = 0.0

            # ── G. Economic stress signal (0-1) ──
            # Weighted average of macro stress indicators
            econ = econ_stress.get(cc, {})
            econ_components = []
            econ_weights = []
            inflation = econ.get('FP.CPI.TOTL.ZG')
            if inflation is not None:
                econ_components.append(min(1.0, max(0.0, inflation / 100.0)))
                econ_weights.append(0.30)
            debt_gdp = econ.get('GC.DOD.TOTL.GD.ZS')
            if debt_gdp is not None:
                econ_components.append(min(1.0, max(0.0, debt_gdp / 150.0)))
                econ_weights.append(0.20)
            unemployment = econ.get('SL.UEM.TOTL.ZS')
            if unemployment is not None:
                econ_components.append(min(1.0, max(0.0, unemployment / 25.0)))
                econ_weights.append(0.20)
            gdp_growth = econ.get('NY.GDP.MKTP.KD.ZG')
            if gdp_growth is not None:
                econ_components.append(min(1.0, max(0.0, (2.0 - gdp_growth) / 10.0)))
                econ_weights.append(0.15)
            current_acct = econ.get('BN.CAB.XOKA.GD.ZS')
            if current_acct is not None:
                econ_components.append(min(1.0, max(0.0, (-current_acct) / 15.0)))
                econ_weights.append(0.15)
            if econ_components:
                total_w = sum(econ_weights)
                economic_stress = sum(c * w for c, w in zip(econ_components, econ_weights)) / total_w
            else:
                economic_stress = 0.0

            # ── H. External dependency signal (0-1) ──
            # Dependency only matters for escalation if the country is
            # already unstable. Stable countries absorb supply shocks.
            energy_signal = energy_dep.get(cc, 0.0)
            trade_signal = trade_concentration.get(cc, 0.0)
            if energy_signal > 0 and trade_signal > 0:
                dependency_signal = 0.6 * energy_signal + 0.4 * trade_signal
            else:
                dependency_signal = energy_signal + trade_signal
            if profile_risk < 0.35:
                dependency_signal *= (profile_risk / 0.35)

            # ── I. Pressure diversity signal (0-1) ──
            # Intensity-weighted: what fraction of articles carry high-risk
            # pressure tags matters more than raw category count.
            cc_pressures = pressure_by_country.get(cc, {})
            HIGH_RISK_PRESSURES = {"conflict", "political_instability", "migration",
                                    "fiscal", "public_sentiment"}
            pressure_total = sum(cc_pressures.values())
            high_risk_pressure_count = sum(
                v for k, v in cc_pressures.items() if k in HIGH_RISK_PRESSURES
            )
            if pressure_total > 0:
                article_scale = 1 + 2 * math.log1p(n_total)
                pressure_diversity = min(1.0, len(cc_pressures) / article_scale)
                pressure_intensity = min(1.0, high_risk_pressure_count / max(n_total, 1))
                pressure_signal = 0.3 * pressure_diversity + 0.7 * pressure_intensity
                if n_total < 10:
                    pressure_signal *= n_total / 10.0
            else:
                pressure_signal = 0.0

            # ── J. Market volatility signal (0-1) ──
            market_signal = market_volatility.get(cc, 0.0)

            # ── K. Policy activity signal (0-1) ──
            policy_signal = policy_intensity.get(cc, 0.0)

            # ── Composite risk score ──
            # Anchored to the overview's overall_risk (profile_risk).
            # Dynamic signals compute a delta that pushes risk up or down,
            # capped at ±25pp to stay consistent with the overview.
            dynamic_sum = (
                0.25 * conflict_event_signal
                + 0.15 * news_signal
                + 0.10 * conflict_zone_signal
                + 0.08 * gdelt_signal
                + 0.08 * economic_stress
                + 0.07 * pressure_signal
                + 0.07 * market_signal
                + 0.06 * policy_signal
                + 0.05 * sanctions_signal
                + 0.05 * volume_spike
                + 0.04 * dependency_signal
            )
            delta = (dynamic_sum - 0.20) * 0.50
            if ce_fatal >= 20 and delta < 0:
                delta = 0.0
            delta = max(-0.15, min(0.25, delta))
            risk = round(min(1.0, max(0.0, profile_risk + delta)), 3)

            if risk < 0.05:
                continue

            # "escalating" = trending toward or in active armed conflict.
            # Requires combat evidence. A country can have very high
            # geopolitical risk (Iran, North Korea) without "escalating" —
            # that's "critical" or "elevated" risk, not an escalation.
            has_combat_evidence = ce_count > 0 and ce_fatal > 0
            if risk > 0.6 and has_combat_evidence:
                trend_label = "escalating"
            elif risk > 0.5 and has_combat_evidence:
                trend_label = "elevated"
            elif risk > 0.6:
                trend_label = "critical"
            elif risk > 0.4:
                trend_label = "elevated"
            elif risk > 0.2:
                trend_label = "moderate"
            else:
                trend_label = "stable"

            raw_cz = conflict_raw_intensity.get(cc, 0.0)
            is_in_active_conflict = (
                has_combat_evidence
                or (cc in conflict_primary and cz_intensity >= 0.6)
                or (cc in conflict_peripheral and raw_cz >= 0.4)
            )

            forecasts.append({
                "country_code": cc,
                "country_name": country_names.get(cc, cc),
                "risk_score": risk,
                "trend": trend_label,
                "event_count": g_total,
                "news_count": n_total,
                "has_active_conflict": is_in_active_conflict,
                "conflict_event_count": ce_count,
                "fatalities": ce_fatal,
                "factors": {
                    "profile_risk": round(profile_risk, 3),
                    "conflict_events": round(conflict_event_signal, 3),
                    "news_signal": round(news_signal, 3),
                    "gdelt_signal": round(gdelt_signal, 3),
                    "conflict_zone": round(conflict_zone_signal, 3),
                    "sanctions_pressure": round(sanctions_signal, 3),
                    "volume_spike": round(volume_spike, 3),
                    "economic_stress": round(economic_stress, 3),
                    "dependency_risk": round(dependency_signal, 3),
                    "pressure_signal": round(pressure_signal, 3),
                    "market_volatility": round(market_signal, 3),
                    "policy_activity": round(policy_signal, 3),
                    "avg_news_sentiment": round(avg_news_sentiment, 3),
                    "avg_goldstein": round(avg_goldstein, 2),
                    "gdelt_conflict_ratio": round(gdelt_conflict_ratio, 3),
                    "news_conflict_ratio": round(news_conflict_ratio, 3),
                },
                "economic_detail": {
                    "inflation": round(inflation, 1) if inflation is not None else None,
                    "debt_to_gdp": round(debt_gdp, 1) if debt_gdp is not None else None,
                    "unemployment": round(unemployment, 1) if unemployment is not None else None,
                    "gdp_growth": round(gdp_growth, 1) if gdp_growth is not None else None,
                    "current_account": round(current_acct, 1) if current_acct is not None else None,
                },
                "dependency_detail": {
                    "energy_dependency_pct": round(energy_signal * 100, 1),
                    "trade_exposure": round(trade_signal * 100, 1),
                },
                "pressure_detail": {
                    k: v for k, v in sorted(
                        cc_pressures.items(), key=lambda x: x[1], reverse=True
                    )
                } if cc_pressures else {},
            })

        forecasts.sort(key=lambda f: f["risk_score"], reverse=True)

        _forecast_cache["result"] = forecasts
        _forecast_cache["expires"] = time.time() + 600
        _forecast_cache["key"] = cache_key

    except Exception:
        logger.exception("Escalation forecasting failed")
        raise
    finally:
        db.close()

    logger.info("Escalation forecast: %d countries assessed", len(forecasts))
    return forecasts


# ===================================================================
# 12. Narrative Tracking and Evolution
# ===================================================================


def track_narratives(days: int = 14) -> list[dict[str, Any]]:
    """
    Track how news narratives (clusters) evolve over time by comparing
    current-period clusters against previous-period clusters using
    embedding centroids.
    """
    from backend.models.news import NewsArticle, NewsCluster, NewsClusterArticle

    db: Session = SessionLocal()
    narratives: list[dict[str, Any]] = []

    try:
        now = datetime.now(timezone.utc)
        current_start = now - timedelta(days=days)
        prev_start = now - timedelta(days=days * 2)

        current_clusters = (
            db.query(NewsCluster)
            .filter(NewsCluster.created_at >= current_start)
            .order_by(NewsCluster.article_count.desc())
            .limit(200)
            .all()
        )
        prev_clusters = (
            db.query(NewsCluster)
            .filter(
                NewsCluster.created_at >= prev_start,
                NewsCluster.created_at < current_start,
            )
            .order_by(NewsCluster.article_count.desc())
            .limit(200)
            .all()
        )

        if not current_clusters:
            return narratives

        all_cluster_ids = [c.id for c in current_clusters] + [c.id for c in prev_clusters]
        all_links = db.query(NewsClusterArticle).filter(
            NewsClusterArticle.cluster_id.in_(all_cluster_ids)
        ).all()
        cid_to_aids: dict[int, list[int]] = {}
        all_needed_aids: set[int] = set()
        for lnk in all_links:
            cid_to_aids.setdefault(lnk.cluster_id, []).append(lnk.article_id)
            all_needed_aids.add(lnk.article_id)

        emb_articles: dict[int, list[float]] = {}
        if all_needed_aids:
            for a in (
                db.query(NewsArticle.id, NewsArticle.embedding_vector)
                .filter(
                    NewsArticle.id.in_(all_needed_aids),
                    NewsArticle.embedding_vector.isnot(None),
                )
                .all()
            ):
                emb_articles[a[0]] = a[1]

        def _cluster_centroid_fast(cluster_id: int) -> np.ndarray | None:
            aids = cid_to_aids.get(cluster_id, [])
            vecs = [emb_articles[aid] for aid in aids if aid in emb_articles]
            if not vecs:
                return None
            return np.array(vecs, dtype=np.float32).mean(axis=0)

        prev_centroids: list[tuple[NewsCluster, np.ndarray]] = []
        for pc in prev_clusters:
            centroid = _cluster_centroid_fast(pc.id)
            if centroid is not None:
                prev_centroids.append((pc, centroid))

        for cluster in current_clusters:
            current_centroid = _cluster_centroid_fast(cluster.id)

            count = cluster.article_count or 0
            sent = round(cluster.avg_sentiment or 0, 3)
            countries = cluster.countries_involved or []
            cat = cluster.dominant_category or "general"

            # Infer status from article distribution when no previous period
            status = "stable"
            if count >= 20 and sent < -0.3:
                status = "escalating"
            elif count >= 10:
                status = "growing"
            elif count <= 2:
                status = "emerging"

            narrative_entry: dict[str, Any] = {
                "narrative": cluster.cluster_label or "Unlabeled",
                "cluster_id": cluster.id,
                "article_count": count,
                "sentiment": sent,
                "countries": countries,
                "category": cat,
                "first_seen": (
                    cluster.first_article_date.isoformat()
                    if cluster.first_article_date else None
                ),
                "latest": (
                    cluster.latest_article_date.isoformat()
                    if cluster.latest_article_date else None
                ),
                "status": status,
                "article_count_change": count,
                "sentiment_shift": 0.0,
                "countries_added": countries,
                "matched_previous": None,
            }

            # Try to match against previous clusters
            if current_centroid is not None and prev_centroids:
                best_sim = 0.0
                best_prev: NewsCluster | None = None
                for pc, pc_centroid in prev_centroids:
                    sim = _cosine_similarity(current_centroid, pc_centroid)
                    if sim > best_sim:
                        best_sim = sim
                        best_prev = pc

                if best_sim >= 0.7 and best_prev is not None:
                    prev_count = best_prev.article_count or 0
                    curr_count = cluster.article_count or 0
                    count_change = curr_count - prev_count

                    prev_sentiment = best_prev.avg_sentiment or 0
                    curr_sentiment = cluster.avg_sentiment or 0
                    sentiment_shift = round(curr_sentiment - prev_sentiment, 3)

                    prev_countries = set(best_prev.countries_involved or [])
                    curr_countries = set(cluster.countries_involved or [])
                    new_countries = list(curr_countries - prev_countries)

                    if count_change > 2:
                        status = "growing"
                    elif count_change < -2:
                        status = "declining"
                    else:
                        status = "stable"

                    narrative_entry.update({
                        "status": status,
                        "article_count_change": count_change,
                        "sentiment_shift": sentiment_shift,
                        "countries_added": new_countries,
                        "matched_previous": best_prev.cluster_label,
                        "similarity": round(best_sim, 3),
                        "first_seen": (
                            best_prev.first_article_date.isoformat()
                            if best_prev.first_article_date else narrative_entry["first_seen"]
                        ),
                    })

            narratives.append(narrative_entry)

        # Sort: evolving/growing first, then by article count
        status_priority = {"escalating": 0, "growing": 1, "declining": 2, "emerging": 3, "new": 4, "stable": 5}
        narratives.sort(
            key=lambda n: (
                status_priority.get(n["status"], 9),
                -abs(n["article_count_change"]),
            )
        )

    except Exception:
        logger.exception("Narrative tracking failed")
        raise
    finally:
        db.close()

    logger.info("Narrative tracking: %d narratives tracked", len(narratives))
    return narratives


# ===================================================================
# 12b. Entity Relationship Extraction (Knowledge Graph)
# ===================================================================


_SPACY_TYPE_MAP = {"PERSON": "person", "ORG": "organization", "GPE": "location",
                   "NORP": "group", "EVENT": "event", "FAC": "organization",
                   "PRODUCT": "organization", "WORK_OF_ART": "event"}

_REL_TYPE_MAP = {
    ("person", "organization"): "affiliated_with",
    ("organization", "person"): "employs",
    ("person", "person"): "associated_with",
    ("organization", "organization"): "cooperates_with",
    ("person", "location"): "operates_in",
    ("organization", "location"): "operates_in",
    ("person", "group"): "member_of",
    ("organization", "group"): "affiliated_with",
}


def build_entity_relationships(days: int = 14, min_cooccurrence: int = 3) -> int:
    """
    Build entity relationships from article co-occurrence.
    Two entities mentioned in the same article = potential relationship.
    Strength scales with co-occurrence frequency.
    """
    from backend.models.entities import Entity, EntityRelationship
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    created = 0

    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.processed.is_(True),
                NewsArticle.entities_extracted.isnot(None),
                NewsArticle.published_at >= cutoff,
            )
            .all()
        )

        logger.info("Building entity relationships from %d articles", len(articles))

        entity_cache: dict[str, Entity | None] = {}

        def _resolve(name: str, etype: str) -> Entity | None:
            key = (name.lower(), etype)
            if key not in entity_cache:
                entity_cache[key] = (
                    db.query(Entity)
                    .filter(
                        Entity.name.ilike(name),
                        Entity.entity_type == etype,
                        Entity.active.is_(True),
                    )
                    .first()
                )
            return entity_cache[key]

        pair_counts: dict[tuple[int, int], list[dict]] = defaultdict(list)

        for article in articles:
            ents_raw = article.entities_extracted
            if not isinstance(ents_raw, list):
                continue

            resolved: list[tuple[Entity, str]] = []
            seen_ids: set[int] = set()
            for er in ents_raw:
                text = (er.get("text") or "").strip()
                label = er.get("label", "")
                etype = _SPACY_TYPE_MAP.get(label)
                if not etype or len(text) < 3:
                    continue
                ent = _resolve(text, etype)
                if ent and ent.id not in seen_ids:
                    resolved.append((ent, etype))
                    seen_ids.add(ent.id)

            for i in range(len(resolved)):
                for j in range(i + 1, len(resolved)):
                    e1, t1 = resolved[i]
                    e2, t2 = resolved[j]
                    if e1.id == e2.id:
                        continue
                    a_id, b_id = (min(e1.id, e2.id), max(e1.id, e2.id))
                    pair_counts[(a_id, b_id)].append({
                        "url": article.source_url,
                        "title": (article.title or "")[:100],
                        "date": article.published_at.isoformat() if article.published_at else None,
                    })

        now = datetime.now(timezone.utc)
        entity_map: dict[int, Entity] = {}

        for (a_id, b_id), evidence_list in pair_counts.items():
            count = len(evidence_list)
            if count < min_cooccurrence:
                continue

            if a_id not in entity_map:
                entity_map[a_id] = db.query(Entity).get(a_id)
            if b_id not in entity_map:
                entity_map[b_id] = db.query(Entity).get(b_id)

            ent_a, ent_b = entity_map[a_id], entity_map[b_id]
            if not ent_a or not ent_b:
                continue

            rel_type = _REL_TYPE_MAP.get(
                (ent_a.entity_type, ent_b.entity_type),
                "associated_with"
            )

            strength = min(1.0, count / 20.0)
            confidence = min(1.0, count / 10.0)

            existing = (
                db.query(EntityRelationship)
                .filter(
                    EntityRelationship.source_entity_id == a_id,
                    EntityRelationship.target_entity_id == b_id,
                    EntityRelationship.relationship_type == rel_type,
                )
                .first()
            )

            if existing:
                existing.strength = max(existing.strength or 0, strength)
                existing.confidence = max(existing.confidence or 0, confidence)
                existing.last_seen = now
                existing.evidence = evidence_list[:10]
            else:
                rel = EntityRelationship(
                    source_entity_id=a_id,
                    target_entity_id=b_id,
                    relationship_type=rel_type,
                    strength=round(strength, 3),
                    confidence=round(confidence, 3),
                    evidence=evidence_list[:10],
                    first_seen=now,
                    last_seen=now,
                    active=True,
                )
                db.add(rel)
                created += 1

        db.commit()
        logger.info("Entity relationships built: %d new", created)

    except Exception:
        logger.exception("Entity relationship building failed")
        db.rollback()
    finally:
        db.close()

    return created


# ===================================================================
# 13. Anomaly Detection — articles/events deviating from country norms
# ===================================================================


def detect_anomalies(days: int = 14) -> list[dict[str, Any]]:
    """
    Find articles whose sentiment, severity, or event type profile
    deviates significantly from that country's baseline over the lookback
    period. Uses z-score for continuous features and inverse frequency
    for categorical rarity.
    """
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    anomalies: list[dict[str, Any]] = []

    try:
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=days)

        articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= start,
                NewsArticle.processed == True,
                NewsArticle.primary_country.isnot(None),
            )
            .all()
        )

        country_sents: dict[str, list[float]] = defaultdict(list)
        country_sevs: dict[str, list[float]] = defaultdict(list)
        country_types: dict[str, Counter] = defaultdict(Counter)

        for art in articles:
            cc = art.primary_country
            if art.sentiment_score is not None:
                country_sents[cc].append(float(art.sentiment_score))
            if art.severity is not None:
                country_sevs[cc].append(float(art.severity))
            if art.event_type:
                country_types[cc][art.event_type] += 1

        for art in articles:
            cc = art.primary_country
            anomaly_score = 0.0
            reasons = []

            sents = country_sents.get(cc, [])
            if art.sentiment_score is not None and len(sents) >= 5:
                mu = float(np.mean(sents))
                sd = float(np.std(sents))
                if sd > 0.01:
                    z = abs(art.sentiment_score - mu) / sd
                    if z > 2.0:
                        anomaly_score += min(1.0, z / 4.0)
                        direction = "negative" if art.sentiment_score < mu else "positive"
                        reasons.append(f"sentiment {z:.1f}σ more {direction} than {cc} norm")

            sevs = country_sevs.get(cc, [])
            if art.severity is not None and len(sevs) >= 5:
                mu = float(np.mean(sevs))
                sd = float(np.std(sevs))
                if sd > 0.01:
                    z = (art.severity - mu) / sd
                    if z > 2.0:
                        anomaly_score += min(1.0, z / 4.0)
                        reasons.append(f"severity {z:.1f}σ above {cc} avg")

            type_counts = country_types.get(cc, Counter())
            if art.event_type and type_counts:
                total = sum(type_counts.values())
                freq = type_counts.get(art.event_type, 0) / total
                if freq < 0.05 and total >= 10:
                    rarity = 1.0 - freq * 10
                    anomaly_score += rarity * 0.5
                    reasons.append(f"rare event type '{art.event_type}' ({freq*100:.1f}% of {cc} coverage)")

            if anomaly_score >= 0.5 and reasons:
                anomalies.append({
                    "article_id": art.id,
                    "title": art.title,
                    "country": cc,
                    "anomaly_score": round(min(1.0, anomaly_score), 3),
                    "reasons": reasons,
                    "sentiment": round(art.sentiment_score, 3) if art.sentiment_score is not None else None,
                    "severity": round(art.severity, 3) if art.severity is not None else None,
                    "event_type": art.event_type,
                    "published_at": art.published_at.isoformat() if art.published_at else None,
                })

        anomalies.sort(key=lambda a: a["anomaly_score"], reverse=True)
        anomalies = anomalies[:100]

    except Exception:
        logger.exception("Anomaly detection failed")
        raise
    finally:
        db.close()

    logger.info("Anomaly detection: %d anomalies found", len(anomalies))
    return anomalies


# ===================================================================
# 14. Sentiment Momentum — acceleration of sentiment shifts
# ===================================================================


def analyze_sentiment_momentum(days: int = 60) -> list[dict[str, Any]]:
    """
    Track sentiment velocity and acceleration per country.
    Not just 'is sentiment negative' but 'is it getting worse faster'.
    Splits the period into 3 windows and computes the derivative.
    Uses a longer lookback and tolerates sparse windows.
    """
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    results: list[dict[str, Any]] = []

    try:
        now = datetime.now(timezone.utc)
        w1_start = now - timedelta(days=days)
        w2_start = now - timedelta(days=days * 2 // 3)
        w3_start = now - timedelta(days=days // 3)

        articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= w1_start,
                NewsArticle.primary_country.isnot(None),
                NewsArticle.sentiment_score.isnot(None),
            )
            .all()
        )

        windows: dict[str, list[list[float]]] = defaultdict(lambda: [[], [], []])
        for art in articles:
            cc = art.primary_country
            sent = float(art.sentiment_score)
            if art.published_at >= w3_start:
                windows[cc][2].append(sent)
            elif art.published_at >= w2_start:
                windows[cc][1].append(sent)
            else:
                windows[cc][0].append(sent)

        for cc, (w1, w2, w3) in windows.items():
            populated = [w for w in (w1, w2, w3) if len(w) >= 2]
            if len(populated) < 2:
                continue

            avg1 = float(np.mean(w1)) if w1 else None
            avg2 = float(np.mean(w2)) if w2 else None
            avg3 = float(np.mean(w3)) if w3 else None

            avgs = [a for a in (avg1, avg2, avg3) if a is not None]
            if len(avgs) < 2:
                continue

            if avg1 is not None and avg3 is not None:
                current_velocity = (avg3 - avg1) / max(len(avgs) - 1, 1)
            else:
                current_velocity = avgs[-1] - avgs[0]

            if len(avgs) == 3:
                velocity_early = avgs[1] - avgs[0]
                velocity_late = avgs[2] - avgs[1]
                acceleration = velocity_late - velocity_early
            else:
                acceleration = 0.0

            vol_first = float(np.std(populated[0]))
            vol_last = float(np.std(populated[-1]))
            volatility_change = vol_last - vol_first

            momentum_score = abs(acceleration) + abs(current_velocity) * 0.5
            if momentum_score < 0.03:
                continue

            if acceleration < -0.03:
                trend = "deteriorating"
            elif acceleration > 0.03:
                trend = "improving"
            elif current_velocity < -0.03:
                trend = "declining"
            elif current_velocity > 0.03:
                trend = "rising"
            else:
                trend = "stable"

            results.append({
                "country": cc,
                "current_sentiment": round(avgs[-1], 3),
                "velocity": round(current_velocity, 3),
                "acceleration": round(acceleration, 3),
                "momentum_score": round(min(1.0, momentum_score), 3),
                "trend": trend,
                "volatility_change": round(volatility_change, 3),
                "article_counts": [len(w1), len(w2), len(w3)],
                "window_avgs": [round(a, 3) if a is not None else None for a in (avg1, avg2, avg3)],
            })

        results.sort(key=lambda r: r["momentum_score"], reverse=True)

    except Exception:
        logger.exception("Sentiment momentum analysis failed")
        raise
    finally:
        db.close()

    logger.info("Sentiment momentum: %d countries analyzed", len(results))
    return results


# ===================================================================
# 15. Cross-Domain Semantic Similarity — find thematically linked events
# ===================================================================


def find_cross_domain_patterns(days: int = 7, min_similarity: float = 0.75) -> list[dict[str, Any]]:
    """
    Use article embeddings to find semantically similar articles across
    different countries or domains. Reveals coordinated narratives or
    parallel developments that keyword matching would miss.
    """
    from backend.models.news import NewsArticle

    db: Session = SessionLocal()
    patterns: list[dict[str, Any]] = []

    try:
        start = datetime.now(timezone.utc) - timedelta(days=days)

        articles = (
            db.query(NewsArticle)
            .filter(
                NewsArticle.published_at >= start,
                NewsArticle.processed == True,
                NewsArticle.embedding_vector.isnot(None),
                NewsArticle.primary_country.isnot(None),
            )
            .order_by(NewsArticle.severity.desc().nullslast())
            .limit(500)
            .all()
        )

        if len(articles) < 10:
            return patterns

        embeddings = np.array(
            [a.embedding_vector for a in articles], dtype=np.float32
        )
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        normed = embeddings / norms

        sim_matrix = normed @ normed.T

        seen_pairs = set()
        cross_country_links: dict[tuple[str, str], list[dict]] = defaultdict(list)

        for i in range(len(articles)):
            for j in range(i + 1, len(articles)):
                if articles[i].primary_country == articles[j].primary_country:
                    continue
                sim = float(sim_matrix[i, j])
                if sim < min_similarity:
                    continue

                pair_key = tuple(sorted([articles[i].primary_country, articles[j].primary_country]))
                if len(cross_country_links[pair_key]) >= 5:
                    continue

                cross_country_links[pair_key].append({
                    "similarity": round(sim, 3),
                    "article_a": {"id": articles[i].id, "title": articles[i].title,
                                  "country": articles[i].primary_country,
                                  "event_type": articles[i].event_type},
                    "article_b": {"id": articles[j].id, "title": articles[j].title,
                                  "country": articles[j].primary_country,
                                  "event_type": articles[j].event_type},
                })

        for (cc_a, cc_b), links in sorted(
            cross_country_links.items(),
            key=lambda x: max(l["similarity"] for l in x[1]),
            reverse=True,
        ):
            avg_sim = float(np.mean([l["similarity"] for l in links]))
            categories = set()
            for l in links:
                if l["article_a"]["event_type"]:
                    categories.add(l["article_a"]["event_type"])
                if l["article_b"]["event_type"]:
                    categories.add(l["article_b"]["event_type"])

            patterns.append({
                "countries": [cc_a, cc_b],
                "link_count": len(links),
                "avg_similarity": round(avg_sim, 3),
                "max_similarity": round(max(l["similarity"] for l in links), 3),
                "categories": sorted(categories),
                "examples": links[:3],
            })

        patterns = patterns[:50]

    except Exception:
        logger.exception("Cross-domain pattern detection failed")
        raise
    finally:
        db.close()

    logger.info("Cross-domain patterns: %d country pairs linked", len(patterns))
    return patterns


# ===================================================================
# 16. Orchestrator
# ===================================================================


async def run_ml_analysis() -> dict[str, Any]:
    """
    Top-level orchestrator — called by the scheduler to run the full
    ML analysis pipeline.  Each stage is wrapped in try/except so a
    single failure does not block downstream stages.
    All CPU-heavy work runs in a thread so the event loop stays responsive.
    """
    import asyncio
    import gc

    logger.info("Starting ML analysis pipeline")
    results: dict[str, Any] = {}

    stages = [
        ("embeddings", generate_entity_embeddings),
        ("links", discover_entity_links),
        ("trends", detect_entity_trends),
        ("graph", analyze_knowledge_graph),
        ("trending_topics", extract_trending_topics),
        ("policy_impact", analyze_policy_impact),
        ("cyber_impact", analyze_cyber_business_impact),
        ("entity_resolution", resolve_entities),
        ("escalation", forecast_escalation),
        ("narratives", track_narratives),
        ("anomalies", detect_anomalies),
        ("sentiment_momentum", analyze_sentiment_momentum),
        ("cross_domain_patterns", find_cross_domain_patterns),
        ("entity_relationships", build_entity_relationships),
    ]

    for name, func in stages:
        try:
            result = await asyncio.to_thread(func)
            count = len(result) if isinstance(result, (list, dict)) else result
            logger.info("Stage %s complete: %s", name, count)
            results[name] = "ok"
        except Exception:
            logger.exception("Stage %s failed", name)
            results[name] = "failed"
        gc.collect()

    # Stage 15: CISA KEV cross-reference
    try:
        from backend.ingestion.cisa_kev import ingest_cisa_kev
        kev_count = await asyncio.to_thread(ingest_cisa_kev)
        logger.info("CISA KEV: %d CVEs flagged as known-exploited", kev_count)
        results["cisa_kev"] = "ok"
    except Exception:
        logger.exception("CISA KEV ingestion failed")
        results["cisa_kev"] = "failed"
    gc.collect()

    # Stage 16: Bilateral tension index
    try:
        from backend.analysis.bilateral_tension import build_bilateral_tension_index
        tensions = await asyncio.to_thread(build_bilateral_tension_index)
        logger.info("Bilateral tension index: %d pairs scored", len(tensions))
        results["bilateral_tensions"] = "ok"
    except Exception:
        logger.exception("Bilateral tension index failed")
        results["bilateral_tensions"] = "failed"
    gc.collect()

    logger.info("ML analysis pipeline complete")
    return results
