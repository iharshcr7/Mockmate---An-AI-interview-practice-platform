"""
Enhanced question evaluation system that uses question.json structure
with keyword matching and semantic analysis.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Tuple

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except Exception:
    SentenceTransformer = None
    SENTENCE_TRANSFORMERS_AVAILABLE = False

import numpy as np


_QUESTION_JSON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions_clean.json")
_EMBED_MODEL = None
_EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def _get_embed_model():
    """Lazy load sentence transformer model"""
    global _EMBED_MODEL
    if not SENTENCE_TRANSFORMERS_AVAILABLE:
        return None
    if _EMBED_MODEL is None:
        _EMBED_MODEL = SentenceTransformer(_EMBED_MODEL_NAME)
    return _EMBED_MODEL


def _normalize_text(text: str) -> str:
    """Normalize text for comparison"""
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _extract_keywords(text: str) -> List[str]:
    """Extract meaningful keywords from text"""
    # Remove common stop words
    stop_words = {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "should",
        "could", "may", "might", "must", "can", "of", "in", "to", "for", "with",
        "on", "at", "from", "by", "about", "as", "into", "through", "during",
        "and", "but", "or", "if", "when", "where", "how", "what", "which", "who"
    }
    
    text = _normalize_text(text)
    words = re.findall(r'\b[a-z]{3,}\b', text)
    keywords = [w for w in words if w not in stop_words]
    return keywords


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Calculate cosine similarity between two vectors"""
    denom = (np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / denom)


def _semantic_similarity(text_a: str, text_b: str) -> Tuple[float, str]:
    """Calculate semantic similarity using sentence transformers"""
    model = _get_embed_model()
    if model is not None:
        try:
            embeddings = model.encode([text_a, text_b], convert_to_numpy=True)
            similarity = _cosine_similarity(embeddings[0], embeddings[1])
            # Normalize to 0-1 range
            similarity = max(0.0, min(1.0, (similarity + 1.0) / 2.0))
            return similarity, "sentence_transformer"
        except Exception:
            pass
    
    # Fallback to keyword matching
    keywords_a = set(_extract_keywords(text_a))
    keywords_b = set(_extract_keywords(text_b))
    if not keywords_a or not keywords_b:
        return 0.0, "lexical_fallback"
    
    overlap = len(keywords_a & keywords_b)
    union = len(keywords_a | keywords_b)
    return (overlap / union if union else 0.0), "lexical_fallback"


def load_question_data() -> Dict[str, Any]:
    """Load question data from question.json"""
    try:
        with open(_QUESTION_JSON_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Build a lookup dictionary
        question_lookup = {}
        for item in data:
            if isinstance(item, dict) and 'question' in item:
                q_text = _normalize_text(item['question'])
                question_lookup[q_text] = item
        
        return question_lookup
    except Exception as e:
        print(f"Error loading question.json: {e}")
        return {}


_QUESTION_LOOKUP = load_question_data()


def find_question_data(question_text: str) -> Dict[str, Any]:
    """Find question data from question.json"""
    normalized = _normalize_text(question_text)
    
    # Exact match
    if normalized in _QUESTION_LOOKUP:
        return _QUESTION_LOOKUP[normalized]
    
    # Fuzzy match - find closest question
    best_match = None
    best_score = 0.0
    
    for q_key, q_data in _QUESTION_LOOKUP.items():
        similarity, _ = _semantic_similarity(normalized, q_key)
        if similarity > best_score:
            best_score = similarity
            best_match = q_data
    
    # Return best match if similarity is high enough
    if best_match and best_score > 0.7:
        return best_match
    
    return {}


def evaluate_answer_with_keywords(question_text: str, user_answer: str) -> Dict[str, Any]:
    """
    Evaluate answer using question.json structure with keyword matching
    """
    user_answer = (user_answer or "").strip()
    
    if not user_answer or len(user_answer.split()) < 3:
        return {
            "question": question_text,
            "score": 0,
            "max_score": 100,
            "percentage": 0,
            "keyword_matches": 0,
            "total_keywords": 0,
            "semantic_score": 0.0,
            "feedback": "Answer is too short or empty. Please provide a detailed response.",
            "matched_keywords": [],
            "missing_keywords": []
        }
    
    # Find question data
    q_data = find_question_data(question_text)
    
    if not q_data:
        # Fallback to basic evaluation
        return {
            "question": question_text,
            "score": 50,
            "max_score": 100,
            "percentage": 50,
            "keyword_matches": 0,
            "total_keywords": 0,
            "semantic_score": 0.5,
            "feedback": "Question not found in database. Basic evaluation applied.",
            "matched_keywords": [],
            "missing_keywords": []
        }
    
    # Get expected answer
    short_answer = q_data.get('short_answer', '')
    detailed_answer = q_data.get('detailed_answer', '')
    expected_answer = detailed_answer if detailed_answer else short_answer
    
    # Extract keywords from expected answer
    expected_keywords = _extract_keywords(expected_answer)
    user_keywords = _extract_keywords(user_answer)
    
    # Calculate keyword matching score
    matched_keywords = []
    for keyword in expected_keywords:
        if keyword in user_keywords or keyword in _normalize_text(user_answer):
            matched_keywords.append(keyword)
    
    keyword_score = (len(matched_keywords) / len(expected_keywords) * 100) if expected_keywords else 0
    
    # Calculate semantic similarity
    semantic_sim, engine = _semantic_similarity(user_answer, expected_answer)
    semantic_score = semantic_sim * 100
    
    # Combined score (60% keywords, 40% semantic)
    final_score = (keyword_score * 0.6) + (semantic_score * 0.4)
    final_score = min(100, max(0, final_score))
    
    # Generate feedback
    missing_keywords = [kw for kw in expected_keywords if kw not in matched_keywords]
    
    if final_score >= 80:
        feedback = "Excellent answer! You covered the key concepts well."
    elif final_score >= 60:
        feedback = "Good answer, but could be improved. "
        if missing_keywords:
            feedback += f"Consider mentioning: {', '.join(missing_keywords[:3])}."
    elif final_score >= 40:
        feedback = "Partial answer. "
        if missing_keywords:
            feedback += f"Missing important concepts: {', '.join(missing_keywords[:3])}."
    else:
        feedback = "Answer needs significant improvement. "
        if missing_keywords:
            feedback += f"Key concepts to cover: {', '.join(missing_keywords[:3])}."
    
    return {
        "question": question_text,
        "score": round(final_score, 2),
        "max_score": 100,
        "percentage": round(final_score, 2),
        "keyword_matches": len(matched_keywords),
        "total_keywords": len(expected_keywords),
        "semantic_score": round(semantic_score, 2),
        "feedback": feedback,
        "matched_keywords": matched_keywords[:5],
        "missing_keywords": missing_keywords[:5],
        "difficulty": q_data.get('difficulty', 'Unknown'),
        "role": q_data.get('role', 'Unknown')
    }
