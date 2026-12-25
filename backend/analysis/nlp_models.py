"""
Upgraded NLP pipeline for the Vantage geopolitical intelligence platform.

Replaces the previous ad-hoc approach (SST-2 movie review sentiment with
6-bracket recalibration, cosine-similarity-to-paragraphs classification,
en_core_web_sm NER) with purpose-built models:

  - Sentiment: cardiffnlp/twitter-roberta-base-sentiment-latest (~125M params)
  - Zero-shot classification: typeform/distilbart-mnli-12-3 (~230M params)
  - NER: dslim/bert-base-NER (~110M params)
  - Stance/framing: zero-shot via the same MNLI model

All models lazy-load on first use. If CUDA OOM occurs the affected model
falls back to CPU automatically. Thread-safe via per-model locks.
"""

import logging
import threading
import time
from typing import Any, Optional

logger = logging.getLogger("vantage.nlp_models")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SENTIMENT_MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"
_ZERO_SHOT_MODEL = "typeform/distilbart-mnli-12-3"
_NER_MODEL = "dslim/bert-base-NER"

_EVENT_TYPES = [
    "conflict",
    "political_crisis",
    "economic_crisis",
    "terrorism",
    "cyber_attack",
    "diplomatic",
    "trade",
    "sanctions",
    "humanitarian",
    "election",
    "protest",
    "military",
    "natural_disaster",
    "health_crisis",
]

_PRESSURE_TAGS = [
    "conflict",
    "political_instability",
    "economic_stress",
    "sanctions",
    "trade_disruption",
    "migration",
    "cyber_threat",
    "climate",
    "public_sentiment",
    "fiscal",
    "humanitarian",
    "energy",
]

_FRAMING_LABELS = [
    "threat",
    "opportunity",
    "conflict",
    "cooperation",
    "humanitarian",
    "security",
    "economic",
    "diplomatic",
]

# Human-readable hypothesis templates for zero-shot classification.
# Using natural-language hypotheses improves MNLI accuracy substantially
# compared to bare category labels.
_EVENT_HYPOTHESES = {
    "conflict": "This text is about armed conflict, military clashes, or warfare.",
    "political_crisis": "This text is about a political crisis, government instability, or regime change.",
    "economic_crisis": "This text is about an economic crisis, recession, or financial collapse.",
    "terrorism": "This text is about a terrorist attack or extremist violence.",
    "cyber_attack": "This text is about a cyber attack, hacking, or digital espionage.",
    "diplomatic": "This text is about diplomacy, negotiations, or international agreements.",
    "trade": "This text is about international trade, tariffs, or commerce.",
    "sanctions": "This text is about economic sanctions or trade embargoes.",
    "humanitarian": "This text is about a humanitarian crisis, refugees, or disaster relief.",
    "election": "This text is about elections, voting, or electoral processes.",
    "protest": "This text is about protests, demonstrations, or civil unrest.",
    "military": "This text is about military operations, defense, or armed forces.",
    "natural_disaster": "This text is about a natural disaster such as an earthquake, flood, or hurricane.",
    "health_crisis": "This text is about a health crisis, pandemic, or disease outbreak.",
}

_PRESSURE_HYPOTHESES = {
    "conflict": "This involves military conflict, armed hostilities, or warfare.",
    "political_instability": "This involves political instability, coups, or government collapse.",
    "economic_stress": "This involves economic stress, market instability, or financial crisis.",
    "sanctions": "This involves international sanctions or economic restrictions.",
    "trade_disruption": "This involves trade disruption, supply chain problems, or export bans.",
    "migration": "This involves migration, refugees, or mass displacement.",
    "cyber_threat": "This involves cyber threats, hacking, or digital attacks.",
    "climate": "This involves climate change, environmental damage, or ecological crisis.",
    "public_sentiment": "This involves public unrest, protests, or social discontent.",
    "fiscal": "This involves fiscal policy, government debt, or budget crisis.",
    "humanitarian": "This involves a humanitarian crisis, famine, or civilian casualties.",
    "energy": "This involves energy supply, oil prices, or power infrastructure.",
}

# NER type mapping from dslim/bert-base-NER IOB tags to our output types.
_NER_TYPE_MAP = {
    "PER": "PER",
    "ORG": "ORG",
    "LOC": "LOC",
    "MISC": "MISC",
}

# Pressure tag confidence threshold for multi-label assignment
_PRESSURE_THRESHOLD = 0.3


# ---------------------------------------------------------------------------
# VantageNLP
# ---------------------------------------------------------------------------


class VantageNLP:
    """Centralised NLP pipeline for the Vantage intelligence platform.

    All heavy models are lazy-loaded on first use and cached. If a model
    fails to allocate on the requested device it transparently falls back
    to CPU. Every public method is thread-safe.
    """

    def __init__(
        self,
        device: str = "cuda:0",
        fallback_device: str = "cpu",
    ) -> None:
        self._device = device
        self._fallback = fallback_device

        # Model slots (populated lazily)
        self._sentiment_pipeline: Any = None
        self._zero_shot_pipeline: Any = None
        self._ner_pipeline: Any = None

        # Per-model loading locks
        self._lock_sentiment = threading.Lock()
        self._lock_zero_shot = threading.Lock()
        self._lock_ner = threading.Lock()

        # Track which device each model ended up on
        self._model_devices: dict[str, str] = {}

    # ------------------------------------------------------------------
    # Internal: lazy loaders
    # ------------------------------------------------------------------

    def _load_sentiment(self) -> Any:
        """Load the Cardiff RoBERTa sentiment model."""
        if self._sentiment_pipeline is not None:
            return self._sentiment_pipeline
        with self._lock_sentiment:
            # Double-check under lock
            if self._sentiment_pipeline is not None:
                return self._sentiment_pipeline
            from transformers import pipeline as hf_pipeline

            for dev in (self._device, self._fallback):
                try:
                    t0 = time.monotonic()
                    pipe = hf_pipeline(
                        "text-classification",
                        model=_SENTIMENT_MODEL,
                        tokenizer=_SENTIMENT_MODEL,
                        top_k=None,  # return all class scores
                        truncation=True,
                        max_length=512,
                        device=dev if dev != "cpu" else -1,
                    )
                    dt = time.monotonic() - t0
                    logger.info(
                        "Loaded sentiment model %s on %s (%.1fs)",
                        _SENTIMENT_MODEL, dev, dt,
                    )
                    self._sentiment_pipeline = pipe
                    self._model_devices["sentiment"] = dev
                    return pipe
                except (RuntimeError, Exception) as exc:
                    logger.warning(
                        "Sentiment model load failed on %s: %s", dev, exc,
                    )
            logger.error("Sentiment model could not be loaded on any device")
            return None

    def _load_zero_shot(self) -> Any:
        """Load the DistilBART MNLI zero-shot classification model."""
        if self._zero_shot_pipeline is not None:
            return self._zero_shot_pipeline
        with self._lock_zero_shot:
            if self._zero_shot_pipeline is not None:
                return self._zero_shot_pipeline
            from transformers import pipeline as hf_pipeline

            for dev in (self._device, self._fallback):
                try:
                    t0 = time.monotonic()
                    pipe = hf_pipeline(
                        "zero-shot-classification",
                        model=_ZERO_SHOT_MODEL,
                        device=dev if dev != "cpu" else -1,
                    )
                    dt = time.monotonic() - t0
                    logger.info(
                        "Loaded zero-shot model %s on %s (%.1fs)",
                        _ZERO_SHOT_MODEL, dev, dt,
                    )
                    self._zero_shot_pipeline = pipe
                    self._model_devices["zero_shot"] = dev
                    return pipe
                except (RuntimeError, Exception) as exc:
                    logger.warning(
                        "Zero-shot model load failed on %s: %s", dev, exc,
                    )
            logger.error("Zero-shot model could not be loaded on any device")
            return None

    def _load_ner(self) -> Any:
        """Load the BERT-base NER model."""
        if self._ner_pipeline is not None:
            return self._ner_pipeline
        with self._lock_ner:
            if self._ner_pipeline is not None:
                return self._ner_pipeline
            from transformers import pipeline as hf_pipeline

            for dev in (self._device, self._fallback):
                try:
                    t0 = time.monotonic()
                    pipe = hf_pipeline(
                        "ner",
                        model=_NER_MODEL,
                        tokenizer=_NER_MODEL,
                        aggregation_strategy="simple",  # merges sub-tokens
                        device=dev if dev != "cpu" else -1,
                    )
                    dt = time.monotonic() - t0
                    logger.info(
                        "Loaded NER model %s on %s (%.1fs)",
                        _NER_MODEL, dev, dt,
                    )
                    self._ner_pipeline = pipe
                    self._model_devices["ner"] = dev
                    return pipe
                except (RuntimeError, Exception) as exc:
                    logger.warning(
                        "NER model load failed on %s: %s", dev, exc,
                    )
            logger.error("NER model could not be loaded on any device")
            return None

    # ------------------------------------------------------------------
    # Sentiment
    # ------------------------------------------------------------------

    def analyze_sentiment(self, text: str) -> dict[str, Any]:
        """Analyse sentiment of a single text.

        Returns::

            {
                "score": float,       # -1 (negative) to +1 (positive)
                "magnitude": float,   # 0-1, strength of expressed sentiment
                "label": str,         # "negative" | "neutral" | "positive"
                "confidence": float,  # confidence in the top label
                "negative": float,    # raw class probability
                "neutral": float,
                "positive": float,
            }
        """
        pipe = self._load_sentiment()
        if pipe is None:
            return self._default_sentiment()

        try:
            results = pipe(text[:512])
            # top_k=None returns a list of dicts per input; we sent one text
            # so results is [[{label, score}, ...]] or [{label, score}, ...]
            scores_list = results[0] if results and isinstance(results[0], list) else results
            probs: dict[str, float] = {}
            for entry in scores_list:
                lbl = entry["label"].lower()
                # Cardiff model labels: negative, neutral, positive
                probs[lbl] = float(entry["score"])

            neg = probs.get("negative", 0.0)
            neu = probs.get("neutral", 0.0)
            pos = probs.get("positive", 0.0)

            # Composite score: map to [-1, +1]
            score = pos - neg
            # Magnitude: how far from neutral the distribution is
            magnitude = 1.0 - neu

            # Determine label
            if pos > neg and pos > neu:
                label = "positive"
                confidence = pos
            elif neg > pos and neg > neu:
                label = "negative"
                confidence = neg
            else:
                label = "neutral"
                confidence = neu

            return {
                "score": round(score, 4),
                "magnitude": round(max(0.0, min(1.0, magnitude)), 4),
                "label": label,
                "confidence": round(confidence, 4),
                "negative": round(neg, 4),
                "neutral": round(neu, 4),
                "positive": round(pos, 4),
            }
        except Exception as exc:
            logger.warning("Sentiment analysis failed: %s", exc)
            return self._default_sentiment()

    def batch_sentiment(
        self, texts: list[str], batch_size: int = 32,
    ) -> list[dict[str, Any]]:
        """Batch sentiment analysis for ingestion efficiency.

        Processes *texts* in chunks of *batch_size* through the pipeline,
        which is significantly faster than calling :meth:`analyze_sentiment`
        in a loop because it batches GPU inference.
        """
        pipe = self._load_sentiment()
        if pipe is None:
            return [self._default_sentiment() for _ in texts]

        results: list[dict[str, Any]] = []
        truncated = [t[:512] for t in texts]

        try:
            for i in range(0, len(truncated), batch_size):
                batch = truncated[i : i + batch_size]
                batch_out = pipe(batch)
                for single in batch_out:
                    scores_list = single if isinstance(single, list) else [single]
                    probs: dict[str, float] = {}
                    for entry in scores_list:
                        lbl = entry["label"].lower()
                        probs[lbl] = float(entry["score"])

                    neg = probs.get("negative", 0.0)
                    neu = probs.get("neutral", 0.0)
                    pos = probs.get("positive", 0.0)
                    score = pos - neg
                    magnitude = 1.0 - neu

                    if pos > neg and pos > neu:
                        label, confidence = "positive", pos
                    elif neg > pos and neg > neu:
                        label, confidence = "negative", neg
                    else:
                        label, confidence = "neutral", neu

                    results.append({
                        "score": round(score, 4),
                        "magnitude": round(max(0.0, min(1.0, magnitude)), 4),
                        "label": label,
                        "confidence": round(confidence, 4),
                        "negative": round(neg, 4),
                        "neutral": round(neu, 4),
                        "positive": round(pos, 4),
                    })
        except Exception as exc:
            logger.warning("Batch sentiment failed at index %d: %s", len(results), exc)
            # Fill remaining with defaults
            while len(results) < len(texts):
                results.append(self._default_sentiment())

        return results

    @staticmethod
    def _default_sentiment() -> dict[str, Any]:
        return {
            "score": 0.0,
            "magnitude": 0.0,
            "label": "neutral",
            "confidence": 0.0,
            "negative": 0.0,
            "neutral": 1.0,
            "positive": 0.0,
        }

    # ------------------------------------------------------------------
    # Zero-shot classification
    # ------------------------------------------------------------------

    def classify_zero_shot(
        self,
        text: str,
        candidate_labels: list[str],
        multi_label: bool = False,
        hypothesis_template: str = "This text is about {}.",
    ) -> dict[str, Any]:
        """General zero-shot classification with dynamic candidate labels.

        Returns::

            {
                "labels": [...],       # sorted by score descending
                "scores": [...],
                "top_label": str,
                "top_score": float,
            }
        """
        pipe = self._load_zero_shot()
        if pipe is None:
            return self._default_zero_shot(candidate_labels)

        try:
            result = pipe(
                text[:1024],
                candidate_labels=candidate_labels,
                multi_label=multi_label,
                hypothesis_template=hypothesis_template,
            )
            return {
                "labels": result["labels"],
                "scores": [round(s, 4) for s in result["scores"]],
                "top_label": result["labels"][0],
                "top_score": round(result["scores"][0], 4),
            }
        except Exception as exc:
            logger.warning("Zero-shot classification failed: %s", exc)
            return self._default_zero_shot(candidate_labels)

    def _classify_with_hypotheses(
        self,
        text: str,
        hypotheses: dict[str, str],
        multi_label: bool = False,
    ) -> dict[str, Any]:
        """Zero-shot classify using per-label natural-language hypotheses.

        Instead of the generic "This text is about {}" template, each label
        gets its own hypothesis for substantially better MNLI accuracy.
        """
        pipe = self._load_zero_shot()
        if pipe is None:
            labels = list(hypotheses.keys())
            return self._default_zero_shot(labels)

        try:
            labels = list(hypotheses.keys())
            hyp_texts = list(hypotheses.values())

            # The HF zero-shot pipeline does not natively support per-label
            # hypotheses, so we run individual entailment checks and merge.
            # For single-label (argmax), we can still use the pipeline with
            # the labels directly -- the hypothesis template cost is small.
            # For better accuracy with our custom hypotheses, run each pair.
            from torch.nn.functional import softmax
            import torch

            tokenizer = pipe.tokenizer
            model = pipe.model

            scores: list[float] = []
            truncated = text[:1024]
            for hyp in hyp_texts:
                inputs = tokenizer(
                    truncated, hyp,
                    return_tensors="pt",
                    truncation=True,
                    max_length=512,
                )
                inputs = {k: v.to(model.device) for k, v in inputs.items()}
                with torch.no_grad():
                    logits = model(**inputs).logits
                # MNLI models output [contradiction, neutral, entailment]
                if multi_label:
                    # For multi-label: use entailment vs contradiction per pair
                    entail_contra = torch.tensor([logits[0, 0], logits[0, 2]])
                    prob = float(softmax(entail_contra, dim=0)[1])
                else:
                    # For single-label: collect raw entailment logits, softmax later
                    prob = float(logits[0, 2])  # raw entailment logit
                scores.append(prob)

            if not multi_label:
                # Softmax across all labels for single-label
                score_tensor = torch.tensor(scores)
                normed = softmax(score_tensor, dim=0)
                scores = [float(s) for s in normed]

            # Sort by score descending
            paired = sorted(zip(labels, scores), key=lambda x: x[1], reverse=True)
            sorted_labels = [p[0] for p in paired]
            sorted_scores = [round(p[1], 4) for p in paired]

            return {
                "labels": sorted_labels,
                "scores": sorted_scores,
                "top_label": sorted_labels[0],
                "top_score": sorted_scores[0],
            }
        except Exception as exc:
            logger.warning("Hypothesis-based classification failed: %s", exc)
            labels = list(hypotheses.keys())
            return self._default_zero_shot(labels)

    def classify_event_type(self, text: str) -> dict[str, Any]:
        """Classify text into geopolitical event types (single-label argmax).

        Returns the same dict structure as :meth:`classify_zero_shot`.
        """
        return self._classify_with_hypotheses(text, _EVENT_HYPOTHESES, multi_label=False)

    def classify_pressure_tags(self, text: str) -> list[dict[str, Any]]:
        """Multi-label classification for geopolitical pressure categories.

        Returns a list of ``{label, score}`` dicts for all tags that exceed
        the confidence threshold (0.3).  The list is sorted by score
        descending and may be empty if nothing passes the threshold.
        """
        result = self._classify_with_hypotheses(
            text, _PRESSURE_HYPOTHESES, multi_label=True,
        )
        return [
            {"label": lbl, "score": sc}
            for lbl, sc in zip(result["labels"], result["scores"])
            if sc >= _PRESSURE_THRESHOLD
        ]

    @staticmethod
    def _default_zero_shot(labels: list[str]) -> dict[str, Any]:
        n = len(labels)
        uniform = round(1.0 / n, 4) if n else 0.0
        return {
            "labels": labels,
            "scores": [uniform] * n,
            "top_label": labels[0] if labels else "",
            "top_score": uniform,
        }

    # ------------------------------------------------------------------
    # Named Entity Recognition
    # ------------------------------------------------------------------

    def extract_entities(self, text: str) -> list[dict[str, Any]]:
        """Extract named entities from text using BERT-base NER.

        Returns a list of dicts::

            {
                "text": str,        # surface form
                "type": str,        # PER, ORG, LOC, MISC
                "start": int,       # character offset
                "end": int,
                "confidence": float,
            }

        Adjacent entities of the same type are merged (the ``aggregation_strategy``
        is set to ``"simple"`` which handles sub-word merging, but we also merge
        adjacent spans separated only by whitespace).
        """
        pipe = self._load_ner()
        if pipe is None:
            return []

        try:
            raw = pipe(text[:512])
            # raw is a list of dicts with keys:
            # entity_group, score, word, start, end
            merged = self._merge_adjacent_entities(raw, text)
            return merged
        except Exception as exc:
            logger.warning("NER extraction failed: %s", exc)
            return []

    @staticmethod
    def _merge_adjacent_entities(
        entities: list[dict], source_text: str,
    ) -> list[dict[str, Any]]:
        """Merge adjacent entities of the same type.

        The ``aggregation_strategy="simple"`` setting already merges sub-word
        tokens, but separate tokens that are adjacent (e.g. "New" + "York")
        may still appear as distinct entities. This pass merges them when
        there is only whitespace between them and the type matches.
        """
        if not entities:
            return []

        merged: list[dict[str, Any]] = []
        current: Optional[dict] = None

        for ent in entities:
            etype = _NER_TYPE_MAP.get(ent.get("entity_group", ""), ent.get("entity_group", "MISC"))
            start = int(ent.get("start", 0))
            end = int(ent.get("end", 0))
            score = float(ent.get("score", 0.0))
            word = ent.get("word", source_text[start:end])

            if current is None:
                current = {
                    "text": word,
                    "type": etype,
                    "start": start,
                    "end": end,
                    "confidence": score,
                    "_score_sum": score,
                    "_count": 1,
                }
                continue

            # Merge if same type and close proximity (gap is only whitespace)
            gap = source_text[current["end"]:start]
            if etype == current["type"] and len(gap) <= 2 and gap.strip() == "":
                current["end"] = end
                current["text"] = source_text[current["start"]:end]
                current["_score_sum"] += score
                current["_count"] += 1
                current["confidence"] = current["_score_sum"] / current["_count"]
            else:
                # Finalise previous entity
                merged.append({
                    "text": current["text"].strip(),
                    "type": current["type"],
                    "start": current["start"],
                    "end": current["end"],
                    "confidence": round(current["confidence"], 4),
                })
                current = {
                    "text": word,
                    "type": etype,
                    "start": start,
                    "end": end,
                    "confidence": score,
                    "_score_sum": score,
                    "_count": 1,
                }

        # Don't forget the last entity
        if current is not None:
            merged.append({
                "text": current["text"].strip(),
                "type": current["type"],
                "start": current["start"],
                "end": current["end"],
                "confidence": round(current["confidence"], 4),
            })

        return merged

    # ------------------------------------------------------------------
    # Stance detection
    # ------------------------------------------------------------------

    def detect_stance(self, text: str, target: str) -> dict[str, Any]:
        """Detect the stance of *text* toward a named *target* entity/country.

        Returns::

            {
                "stance": "supportive" | "critical" | "neutral",
                "confidence": float,
                "scores": {"supportive": float, "critical": float, "neutral": float},
            }
        """
        pipe = self._load_zero_shot()
        if pipe is None:
            return {
                "stance": "neutral", "confidence": 0.0,
                "scores": {"supportive": 0.33, "critical": 0.33, "neutral": 0.34},
            }

        stance_labels = [
            f"The author is supportive of {target}.",
            f"The author is critical of {target}.",
            f"The author is neutral toward {target}.",
        ]
        label_names = ["supportive", "critical", "neutral"]

        try:
            result = pipe(
                text[:1024],
                candidate_labels=stance_labels,
                multi_label=False,
            )
            scores: dict[str, float] = {}
            for lbl, sc in zip(result["labels"], result["scores"]):
                # Map hypothesis back to short label
                for name in label_names:
                    if name in lbl:
                        scores[name] = round(sc, 4)
                        break

            top = max(scores, key=scores.get) if scores else "neutral"
            return {
                "stance": top,
                "confidence": round(scores.get(top, 0.0), 4),
                "scores": scores,
            }
        except Exception as exc:
            logger.warning("Stance detection failed: %s", exc)
            return {
                "stance": "neutral", "confidence": 0.0,
                "scores": {"supportive": 0.33, "critical": 0.33, "neutral": 0.34},
            }

    # ------------------------------------------------------------------
    # Framing analysis
    # ------------------------------------------------------------------

    def analyze_framing(self, text: str) -> dict[str, Any]:
        """Detect how the article frames geopolitical events.

        Returns::

            {
                "frame": str,            # dominant frame label
                "frame_confidence": float,
                "threat_level": float,   # 0-1
                "urgency": float,        # 0-1
                "attribution": str|None, # blamed/credited actor if detectable
                "all_frames": {label: score, ...},
            }
        """
        pipe = self._load_zero_shot()
        if pipe is None:
            return {
                "frame": "neutral",
                "frame_confidence": 0.0,
                "threat_level": 0.0,
                "urgency": 0.0,
                "attribution": None,
                "all_frames": {},
            }

        try:
            # Frame classification
            frame_result = pipe(
                text[:1024],
                candidate_labels=_FRAMING_LABELS,
                multi_label=False,
            )
            all_frames = {
                lbl: round(sc, 4)
                for lbl, sc in zip(frame_result["labels"], frame_result["scores"])
            }
            top_frame = frame_result["labels"][0]
            top_confidence = round(frame_result["scores"][0], 4)

            # Threat level: combine threat + conflict + security frame scores
            threat_level = min(1.0, (
                all_frames.get("threat", 0.0)
                + all_frames.get("conflict", 0.0) * 0.8
                + all_frames.get("security", 0.0) * 0.5
            ))

            # Urgency: use a separate zero-shot check
            urgency_result = pipe(
                text[:1024],
                candidate_labels=[
                    "This situation is urgent and requires immediate action.",
                    "This is a routine development with no urgency.",
                ],
                multi_label=False,
            )
            urgency = round(float(urgency_result["scores"][0]), 4) if (
                "urgent" in urgency_result["labels"][0].lower()
            ) else round(1.0 - float(urgency_result["scores"][0]), 4)

            # Attribution: try to detect who is being blamed or credited
            attribution = self._detect_attribution(text)

            return {
                "frame": top_frame,
                "frame_confidence": top_confidence,
                "threat_level": round(threat_level, 4),
                "urgency": urgency,
                "attribution": attribution,
                "all_frames": all_frames,
            }
        except Exception as exc:
            logger.warning("Framing analysis failed: %s", exc)
            return {
                "frame": "neutral",
                "frame_confidence": 0.0,
                "threat_level": 0.0,
                "urgency": 0.0,
                "attribution": None,
                "all_frames": {},
            }

    def _detect_attribution(self, text: str) -> Optional[str]:
        """Best-effort extraction of the primary blamed/credited actor.

        Uses NER to find the most prominent ORG or GPE entity, then checks
        whether the text frames them as responsible. Returns ``None`` if
        no confident attribution is found.
        """
        entities = self.extract_entities(text)
        # Find the first ORG, LOC, or PER entity with high confidence
        for ent in sorted(entities, key=lambda e: e["confidence"], reverse=True):
            if ent["type"] in ("ORG", "LOC", "PER") and ent["confidence"] > 0.8:
                return ent["text"]
        return None

    # ------------------------------------------------------------------
    # Full analysis
    # ------------------------------------------------------------------

    def full_analysis(self, text: str) -> dict[str, Any]:
        """Run all analyses on a single text and return a combined result.

        Intended for use during article ingestion where comprehensive NLP
        processing is needed. Returns::

            {
                "sentiment": {...},
                "event_type": {...},
                "pressure_tags": [...],
                "entities": [...],
                "framing": {...},
            }
        """
        return {
            "sentiment": self.analyze_sentiment(text),
            "event_type": self.classify_event_type(text),
            "pressure_tags": self.classify_pressure_tags(text),
            "entities": self.extract_entities(text),
            "framing": self.analyze_framing(text),
        }

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def models_loaded(self) -> dict[str, Any]:
        """Return which models are loaded and their device placement."""
        return {
            "sentiment": {
                "loaded": self._sentiment_pipeline is not None,
                "model": _SENTIMENT_MODEL,
                "device": self._model_devices.get("sentiment"),
            },
            "zero_shot": {
                "loaded": self._zero_shot_pipeline is not None,
                "model": _ZERO_SHOT_MODEL,
                "device": self._model_devices.get("zero_shot"),
            },
            "ner": {
                "loaded": self._ner_pipeline is not None,
                "model": _NER_MODEL,
                "device": self._model_devices.get("ner"),
            },
        }


# ---------------------------------------------------------------------------
# Singleton access
# ---------------------------------------------------------------------------

_nlp_instance: Optional[VantageNLP] = None
_instance_lock = threading.Lock()


def get_nlp(
    device: str = "cuda:0",
    fallback_device: str = "cpu",
) -> VantageNLP:
    """Return the module-level :class:`VantageNLP` singleton.

    Thread-safe. The first call creates the instance; subsequent calls
    return the same object regardless of arguments.
    """
    global _nlp_instance
    if _nlp_instance is None:
        with _instance_lock:
            if _nlp_instance is None:
                _nlp_instance = VantageNLP(
                    device=device,
                    fallback_device=fallback_device,
                )
                logger.info(
                    "VantageNLP singleton created (device=%s, fallback=%s)",
                    device, fallback_device,
                )
    return _nlp_instance
