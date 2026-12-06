from dataclasses import dataclass
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass(frozen=True)
class TopicMatch:
    topic_id: str
    confidence: float
    method: str


def _normalize_ocr_text(text: str) -> str:
    """Split camelCase/merged OCR boundaries like 'LaplaceTransformRegion'."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "")
    spaced = re.sub(r"([A-Z]{2,})([A-Z][a-z])", r"\1 \2", spaced)
    return spaced


class TfidfTopicMapper:
    """Word + character n-gram TF-IDF cosine similarity + phrase matcher resilient to OCR noise."""

    def __init__(self, topics: list):
        self.topics = list(topics)
        self._word_vec: TfidfVectorizer | None = None
        self._word_mat = None
        self._char_vec: TfidfVectorizer | None = None
        self._char_mat = None

        if self.topics:
            corpus = [
                _normalize_ocr_text(
                    f"{t.topic_name} {t.topic_name} {t.unit_name} {t.description}"
                )
                for t in self.topics
            ]
            self._word_vec = TfidfVectorizer(
                ngram_range=(1, 2),
                stop_words="english",
                sublinear_tf=True,
            )
            self._char_vec = TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
            )
            try:
                self._word_mat = self._word_vec.fit_transform(corpus)
                self._char_mat = self._char_vec.fit_transform(corpus)
            except ValueError:
                self._word_vec = None
                self._char_vec = None

    def map_text(self, text: str, top_k: int = 3) -> list[TopicMatch]:
        cleaned = _normalize_ocr_text(text).strip()
        if not cleaned or not self.topics:
            return []

        tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", cleaned.lower()))
        lower_text = cleaned.lower()

        word_sims = [0.0] * len(self.topics)
        char_sims = [0.0] * len(self.topics)
        if self._word_vec is not None and self._word_mat is not None:
            word_sims = [
                float(s)
                for s in cosine_similarity(self._word_vec.transform([cleaned]), self._word_mat)[0]
            ]
        if self._char_vec is not None and self._char_mat is not None:
            char_sims = [
                float(s)
                for s in cosine_similarity(self._char_vec.transform([cleaned]), self._char_mat)[0]
            ]

        ranked: list[TopicMatch] = []
        for idx, topic in enumerate(self.topics):
            topic_text = _normalize_ocr_text(f"{topic.topic_name} {topic.description}").lower()
            topic_tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", topic_text))
            overlap_ratio = (
                len(tokens & topic_tokens) / max(1, min(len(topic_tokens), 6))
                if topic_tokens
                else 0.0
            )
            exact_name_bonus = 0.28 if topic.topic_name.lower() in lower_text else 0.0

            w_cos = word_sims[idx]
            c_cos = char_sims[idx]
            raw_score = (
                0.45 * min(1.0, w_cos * 1.45)
                + 0.25 * min(1.0, c_cos * 1.35)
                + 0.30 * min(1.0, overlap_ratio)
                + exact_name_bonus
            )
            if raw_score >= 0.14 or w_cos >= 0.12 or c_cos >= 0.28:
                confidence = round(min(0.97, max(0.45, 0.35 + raw_score * 0.65)), 2)
                ranked.append(
                    TopicMatch(
                        topic_id=topic.id,
                        confidence=confidence,
                        method="tfidf_cosine",
                    )
                )

        ranked.sort(key=lambda m: m.confidence, reverse=True)
        return ranked[:top_k]


def evaluate_topic_mapping_f1(
    topics: list, labelled_samples: list[tuple[str, str]]
) -> dict[str, float]:
    """Compute top-1 accuracy and macro F1 on a manually labelled (text, topic_id) set."""
    if not labelled_samples or not topics:
        return {"accuracy": 0.0, "macro_f1": 0.0, "samples": 0}

    mapper = TfidfTopicMapper(topics)
    topic_ids = {t.id for t in topics}
    tp: dict[str, int] = {tid: 0 for tid in topic_ids}
    fp: dict[str, int] = {tid: 0 for tid in topic_ids}
    fn: dict[str, int] = {tid: 0 for tid in topic_ids}
    correct = 0

    for text, true_tid in labelled_samples:
        matches = mapper.map_text(text, top_k=1)
        pred_tid = matches[0].topic_id if matches else None
        if pred_tid == true_tid:
            correct += 1
            if true_tid in tp:
                tp[true_tid] += 1
        else:
            if pred_tid and pred_tid in fp:
                fp[pred_tid] += 1
            if true_tid in fn:
                fn[true_tid] += 1

    f1s: list[float] = []
    for tid in topic_ids:
        if tp[tid] + fp[tid] + fn[tid] == 0:
            continue
        prec = tp[tid] / max(1, tp[tid] + fp[tid])
        rec = tp[tid] / max(1, tp[tid] + fn[tid])
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)

    return {
        "accuracy": round(correct / len(labelled_samples), 3),
        "macro_f1": round(sum(f1s) / max(1, len(f1s)), 3),
        "samples": len(labelled_samples),
    }
