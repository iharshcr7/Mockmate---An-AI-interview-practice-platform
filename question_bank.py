"""
Question bank and answer evaluation utilities.

This module keeps the public functions already used by the Flask app:
- get_random_questions()
- get_difficulty_for_question()
- evaluate_answer_for_question()

The answer evaluation now uses a hybrid pipeline:
1. semantic similarity with Sentence Transformers when available
2. must-have concept coverage
3. simple contradiction penalty
4. weighted final score
5. short human-readable feedback
"""

from __future__ import annotations

import csv
import os
import random
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except Exception:
    SentenceTransformer = None  # type: ignore[assignment]
    SENTENCE_TRANSFORMERS_AVAILABLE = False


_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "may", "might", "must", "can", "could", "of", "in", "to",
    "for", "with", "on", "at", "from", "by", "about", "as", "into",
    "through", "during", "before", "after", "above", "below", "between",
    "out", "off", "over", "under", "again", "further", "then", "once",
    "and", "but", "or", "nor", "not", "so", "yet", "both", "either",
    "neither", "each", "every", "all", "any", "few", "more", "most",
    "other", "some", "such", "no", "only", "own", "same", "than", "too",
    "very", "just", "because", "if", "when", "while", "how", "what",
    "which", "who", "whom", "this", "that", "these", "those", "it", "its",
    "i", "me", "my", "we", "our", "you", "your", "he", "him", "his",
    "she", "her", "they", "them", "their", "also", "like", "etc",
    "using", "used", "use", "without", "within", "upon",
}

_CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Software Questions.csv")
_EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_EMBED_MODEL = None


def _normalize_question(text: str) -> str:
    return (text or "").strip().lower()


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9\+\#\.]+", _normalize_text(text))


def _extract_keywords(answer_text: str) -> List[str]:
    text = _normalize_text(answer_text)
    tokens = re.split(r"[,;.\-:()\[\]\"]+", text)
    keywords: List[str] = []
    for token in tokens:
        words = token.strip().split()
        if 2 <= len(words) <= 4:
            phrase = " ".join(w for w in words if w not in _STOP_WORDS)
            if len(phrase) > 3:
                keywords.append(phrase)
        for word in words:
            if word and word not in _STOP_WORDS and len(word) > 2:
                keywords.append(word)

    seen = set()
    unique: List[str] = []
    for keyword in keywords:
        if keyword not in seen:
            seen.add(keyword)
            unique.append(keyword)
    return unique[:12]


def _split_concepts(answer_text: str) -> List[str]:
    raw_parts = re.split(r"[.;]\s+|,\s+|\band\b|\bor\b", answer_text or "")
    concepts: List[str] = []
    for part in raw_parts:
        cleaned = _normalize_text(part)
        if len(cleaned) >= 4 and cleaned not in concepts:
            concepts.append(cleaned)
    if not concepts:
        concepts = _extract_keywords(answer_text)
    return concepts[:8]


def _get_embed_model():
    global _EMBED_MODEL
    if not SENTENCE_TRANSFORMERS_AVAILABLE:
        return None
    if _EMBED_MODEL is None:
        _EMBED_MODEL = SentenceTransformer(_EMBED_MODEL_NAME)
    return _EMBED_MODEL


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    denom = (np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / denom)


def _lexical_similarity(text_a: str, text_b: str) -> float:
    tokens_a = {token for token in _tokenize(text_a) if token not in _STOP_WORDS}
    tokens_b = {token for token in _tokenize(text_b) if token not in _STOP_WORDS}
    if not tokens_a or not tokens_b:
        return 0.0
    overlap = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return overlap / union if union else 0.0


def _semantic_similarity(text_a: str, text_b: str) -> Tuple[float, str]:
    model = _get_embed_model()
    if model is not None:
        try:
            embeddings = model.encode([text_a, text_b], convert_to_numpy=True)
            similarity = _cosine_similarity(embeddings[0], embeddings[1])
            similarity = max(0.0, min(1.0, (similarity + 1.0) / 2.0))
            return similarity, "sentence_transformer"
        except Exception:
            pass
    return _lexical_similarity(text_a, text_b), "lexical_fallback"


def _concept_coverage_score(user_answer: str, must_concepts: List[str]) -> Tuple[float, List[str], List[str]]:
    if not must_concepts:
        return 1.0, [], []

    covered: List[str] = []
    missing: List[str] = []
    answer_text = _normalize_text(user_answer)
    for concept in must_concepts:
        concept_text = _normalize_text(concept)
        similarity, _ = _semantic_similarity(answer_text, concept_text)
        keyword_overlap = _lexical_similarity(answer_text, concept_text)
        concept_hit = (concept_text in answer_text) or similarity >= 0.62 or keyword_overlap >= 0.18
        if concept_hit:
            covered.append(concept)
        else:
            missing.append(concept)

    return len(covered) / len(must_concepts), covered, missing


def _contradiction_penalty(question_obj: Dict[str, Any], user_answer: str) -> float:
    answer = _normalize_text(user_answer)
    if not answer:
        return 0.0

    penalty = 0.0
    contradictions = question_obj.get("contradictions", [])
    for rule in contradictions:
        wrong_phrases = [_normalize_text(item) for item in rule.get("wrong_phrases", [])]
        if any(phrase and phrase in answer for phrase in wrong_phrases):
            penalty = max(penalty, float(rule.get("penalty", 1.0)))

    if "always" in answer and "never" in answer:
        penalty = max(penalty, 0.5)

    return min(2.0, penalty)


def _build_feedback(
    semantic_score: float,
    concept_score: float,
    final_score: float,
    missing_concepts: List[str],
    user_answer: str,
) -> str:
    words = [word for word in _tokenize(user_answer) if any(ch.isalpha() for ch in word)]
    feedback_parts: List[str] = []

    if final_score >= 8:
        feedback_parts.append("Your answer is relevant and mostly correct.")
    elif final_score >= 6:
        feedback_parts.append("Your answer is partially correct but can be stronger.")
    elif semantic_score < 4:
        feedback_parts.append("Your answer seems off-topic or weakly connected to the question.")
    else:
        feedback_parts.append("Your answer needs more correctness and technical depth.")

    if missing_concepts:
        feedback_parts.append("Missing key concepts: " + ", ".join(missing_concepts[:3]) + ".")

    if len(words) < 20:
        feedback_parts.append("Your answer is too short and lacks depth.")
    elif concept_score < 5:
        feedback_parts.append("Add more core technical points to make the answer complete.")

    return " ".join(feedback_parts)


_QUESTION_OVERRIDES: Dict[str, Dict[str, Any]] = {
    _normalize_question("What is a merge conflict, and how do you resolve it?"): {
        "category": "Version Control",
        "ideal_answer": (
            "A merge conflict happens when Git cannot automatically combine changes from different branches "
            "because the same lines or closely related parts were modified differently. You resolve it by "
            "reviewing the conflicting files, choosing the correct final code, testing the result, and then "
            "marking the conflict as resolved with a commit."
        ),
        "must_concepts": [
            "conflicting changes in the same code area",
            "manual resolution of conflicted files",
            "select or combine the correct final code",
            "test and commit after resolving",
        ],
        "contradictions": [
            {"wrong_phrases": ["merge conflict is a compiler error", "git automatically resolves every conflict"], "penalty": 1.5},
        ],
    },
    _normalize_question("Explain the difference between stack and heap memory."): {
        "category": "Memory Management",
        "ideal_answer": (
            "Stack memory stores function call frames and local variables, is usually managed automatically, "
            "and is very fast but limited in size. Heap memory is used for dynamically allocated data, has a "
            "longer lifetime until freed or garbage collected, and offers more flexibility but with higher "
            "management overhead."
        ),
        "must_concepts": [
            "stack stores local variables or function call frames",
            "heap is for dynamic allocation",
            "stack is automatically managed",
            "heap has slower access or more overhead",
        ],
        "contradictions": [
            {"wrong_phrases": ["stack is dynamic memory", "heap stores only function calls"], "penalty": 1.5},
        ],
    },
    _normalize_question("How do NoSQL databases handle data scaling compared to traditional SQL databases?"): {
        "category": "Databases",
        "ideal_answer": (
            "NoSQL databases are typically designed for horizontal scaling through sharding and distribution "
            "across multiple servers, which makes them suitable for large-scale workloads. Traditional SQL "
            "databases often scale vertically first, though some also support replication and sharding, and "
            "they usually emphasize strong consistency and structured relational queries."
        ),
        "must_concepts": [
            "NoSQL often scales horizontally",
            "distribution or sharding across servers",
            "SQL commonly scales vertically first",
            "tradeoff with consistency or relational structure",
        ],
        "contradictions": [
            {"wrong_phrases": ["nosql only scales vertically", "sql cannot scale at all"], "penalty": 1.5},
        ],
    },
}


def _default_question_object(question: str, answer: str, difficulty: str) -> Dict[str, Any]:
    norm = _normalize_question(question)
    override = _QUESTION_OVERRIDES.get(norm, {})
    ideal_answer = override.get("ideal_answer") or answer or ""
    return {
        "question": question,
        "category": override.get("category", "Software Engineering"),
        "difficulty": difficulty,
        "ideal_answer": ideal_answer,
        "must_concepts": override.get("must_concepts", _split_concepts(ideal_answer)),
        "contradictions": override.get("contradictions", []),
    }


def _load_csv() -> Tuple[
    Dict[str, List[str]],
    Dict[str, List[str]],
    Dict[str, str],
    Dict[str, Dict[str, Any]],
]:
    by_difficulty: Dict[str, List[str]] = {"easy": [], "medium": [], "hard": []}
    keyword_map: Dict[str, List[str]] = {}
    difficulty_map: Dict[str, str] = {}
    question_map: Dict[str, Dict[str, Any]] = {}
    seen_questions: set[str] = set()

    with open(_CSV_FILE, encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            question = (row.get("Question") or "").strip()
            answer = (row.get("Answer") or "").strip()
            difficulty = (row.get("Difficulty") or "Medium").strip().lower()
            if not question:
                continue
            if difficulty not in by_difficulty:
                difficulty = "medium"

            norm = _normalize_question(question)
            if norm in seen_questions:
                continue
            seen_questions.add(norm)

            by_difficulty[difficulty].append(question)
            keyword_map[norm] = _extract_keywords(answer)
            difficulty_map[norm] = difficulty
            question_map[norm] = _default_question_object(question, answer, difficulty)

    return by_difficulty, keyword_map, difficulty_map, question_map


_BY_DIFFICULTY, _KEYWORD_MAP, _DIFFICULTY_MAP, _QUESTION_MAP = _load_csv()
_ALL_QUESTIONS = _BY_DIFFICULTY["easy"] + _BY_DIFFICULTY["medium"] + _BY_DIFFICULTY["hard"]

QUESTION_BANK: Dict[str, List[str]] = {
    "Software Engineer": _ALL_QUESTIONS,
    "Data Scientist": [
        "Walk me through an ML project end-to-end.",
        "How do you select features and avoid leakage?",
        "Describe an instance of model drift and mitigation steps.",
        "Explain trade-offs between precision and recall in context.",
        "How do you communicate insights to non-technical stakeholders?",
    ],
    "Product Manager": [
        "How do you prioritize features under constraints?",
        "Tell me about a product you launched and outcomes.",
        "Describe a conflict with stakeholders and how you resolved it.",
        "How do you define success metrics for a product?",
        "Walk me through a time you made a hard trade-off.",
    ],
}

QUESTION_KEYWORDS: Dict[str, List[str]] = _KEYWORD_MAP


def get_random_questions(count: int = 5, difficulty: str = "medium") -> List[str]:
    difficulty = difficulty.lower()
    pool = list(_BY_DIFFICULTY.get(difficulty, []))
    random.shuffle(pool)
    selected = pool[:count]
    if len(selected) < count:
        remaining = count - len(selected)
        others = [q for d, qs in _BY_DIFFICULTY.items() if d != difficulty for q in qs if q not in selected]
        random.shuffle(others)
        selected.extend(others[:remaining])
    return selected


def get_difficulty_for_question(question: str) -> str:
    return _DIFFICULTY_MAP.get(_normalize_question(question), "medium")


def get_question_object(question: str) -> Dict[str, Any]:
    norm = _normalize_question(question)
    if norm in _QUESTION_MAP:
        return dict(_QUESTION_MAP[norm])
    return _default_question_object(question, "", get_difficulty_for_question(question))


def evaluate_answer(question: str, expected_keywords: List[str], user_answer: str) -> Dict[str, object]:
    answer_text = _normalize_text(user_answer)
    words = [w for w in answer_text.split() if w]
    keywords = [kw.strip().lower() for kw in (expected_keywords or []) if kw.strip()]

    greeting_only = {"hello", "hi", "hey", "ok", "okay", "yes", "yeah", "yup", "hmm"}
    if len(words) < 4 or set(words).issubset(greeting_only):
        return {"question": question, "correctness": 0, "matched_keywords": 0, "total_keywords": len(keywords)}

    matched = sum(1 for kw in keywords if kw in answer_text)
    ratio = matched / len(keywords) if keywords else 0.0
    return {
        "question": question,
        "correctness": int(ratio * 100),
        "matched_keywords": matched,
        "total_keywords": len(keywords),
    }


def evaluate_answer_for_question(question_obj: Any, user_answer: str) -> Dict[str, object]:
    if isinstance(question_obj, str):
        question_data = get_question_object(question_obj)
    else:
        question_data = dict(question_obj or {})

    question_text = question_data.get("question", "")
    ideal_answer = question_data.get("ideal_answer", "")
    must_concepts = list(question_data.get("must_concepts", []))
    answer_text = (user_answer or "").strip()

    if not answer_text:
        return {
            "question": question_text,
            "semantic_score": 0.0,
            "concept_score": 0.0,
            "penalty": 0.0,
            "final_score": 0.0,
            "feedback": "No answer was provided.",
            "missing_concepts": must_concepts,
            "covered_concepts": [],
            "similarity_engine": "none",
            "correctness": 0,
        }

    semantic_similarity, similarity_engine = _semantic_similarity(answer_text, ideal_answer)
    semantic_score = round(semantic_similarity * 10, 2)

    coverage_ratio, covered_concepts, missing_concepts = _concept_coverage_score(answer_text, must_concepts)
    concept_score = round(coverage_ratio * 10, 2)

    penalty = round(_contradiction_penalty(question_data, answer_text), 2)
    final_score = round(max(0.0, min(10.0, (0.65 * semantic_score) + (0.30 * concept_score) - penalty)), 2)

    feedback = _build_feedback(
        semantic_score=semantic_score,
        concept_score=concept_score,
        final_score=final_score,
        missing_concepts=missing_concepts,
        user_answer=answer_text,
    )

    return {
        "question": question_text,
        "semantic_score": semantic_score,
        "concept_score": concept_score,
        "penalty": penalty,
        "final_score": final_score,
        "feedback": feedback,
        "missing_concepts": missing_concepts,
        "covered_concepts": covered_concepts,
        "similarity_engine": similarity_engine,
        "correctness": int(round(final_score * 10)),
    }
