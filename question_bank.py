QUESTION_BANK = {
    "Software Engineer": [
        "Tell me about a challenging bug you resolved and your approach.",
        "Describe a system you designed. What were key trade-offs?",
        "How do you ensure code quality and maintainability?",
        "Explain a time you improved performance. What changed and why?",
        "Walk through an example of collaborating across teams to deliver a feature.",
    ],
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

from typing import Dict, List


def evaluate_answer(
    question: str,
    expected_keywords: List[str],
    user_answer: str,
) -> Dict[str, object]:
    """
    Semantic correctness only.
    - Counts expected keyword matches in the user's answer.
    - Short/greeting-only answers get 0.
    """
    answer_text = (user_answer or "").strip().lower()
    words = [w for w in answer_text.split() if w]
    keywords = [kw.strip().lower() for kw in (expected_keywords or []) if kw.strip()]

    # Greeting/short answer guardrails
    greeting_only = {"hello", "hi", "hey", "ok", "okay", "yes", "yeah", "yup", "hmm"}
    if len(words) < 4 or (set(words).issubset(greeting_only)):
        return {
            "question": question,
            "correctness": 0,
            "matched_keywords": 0,
            "total_keywords": len(keywords),
        }

    matched = sum(1 for kw in keywords if kw in answer_text)
    if matched == 0 or not keywords:
        correctness = 0
    else:
        correctness = int((matched / len(keywords)) * 100)

    return {
        "question": question,
        "correctness": correctness,
        "matched_keywords": matched,
        "total_keywords": len(keywords),
    }


# Keyword hints for each question (normalized by full question text)
QUESTION_KEYWORDS: Dict[str, List[str]] = {
    # Software Engineer
    "tell me about a challenging bug you resolved and your approach.": [
        "root cause", "debug", "reproduce", "fix", "testing", "impact"
    ],
    "describe a system you designed. what were key trade-offs?": [
        "scalability", "consistency", "availability", "latency", "throughput", "trade-offs"
    ],
    "how do you ensure code quality and maintainability?": [
        "testing", "code review", "linting", "refactor", "ci", "documentation"
    ],
    "explain a time you improved performance. what changed and why?": [
        "profiling", "bottleneck", "optimization", "latency", "throughput", "metrics"
    ],
    "walk through an example of collaborating across teams to deliver a feature.": [
        "collaboration", "communication", "stakeholder", "requirements", "delivery", "handoff"
    ],

    # Data Scientist
    "walk me through an ml project end-to-end.": [
        "problem", "data", "features", "model", "train", "evaluate", "deploy", "monitor"
    ],
    "how do you select features and avoid leakage?": [
        "feature selection", "leakage", "train test split", "cross validation", "domain"
    ],
    "describe an instance of model drift and mitigation steps.": [
        "drift", "monitoring", "retrain", "data shift", "thresholds", "alerts"
    ],
    "explain trade-offs between precision and recall in context.": [
        "precision", "recall", "threshold", "false positive", "false negative", "context"
    ],
    "how do you communicate insights to non-technical stakeholders?": [
        "storytelling", "visualization", "simplify", "business impact", "audience"
    ],

    # Product Manager
    "how do you prioritize features under constraints?": [
        "prioritize", "impact", "effort", "constraints", "roadmap", "raci"
    ],
    "tell me about a product you launched and outcomes.": [
        "launch", "metrics", "outcomes", "users", "impact", "learned"
    ],
    "describe a conflict with stakeholders and how you resolved it.": [
        "conflict", "stakeholder", "alignment", "communication", "compromise", "resolution"
    ],
    "how do you define success metrics for a product?": [
        "kpis", "metrics", "north star", "adoption", "retention", "engagement"
    ],
    "walk me through a time you made a hard trade-off.": [
        "trade-off", "impact", "risk", "decision", "data", "constraints"
    ],
}


def _normalize_question(text: str) -> str:
    return (text or "").strip().lower()


def evaluate_answer_for_question(
    question: str,
    user_answer: str,
) -> Dict[str, object]:
    """
    Convenience wrapper that pulls expected keywords for the given question
    and evaluates the answer using the same scoring logic.
    """
    expected = QUESTION_KEYWORDS.get(_normalize_question(question), [])
    return evaluate_answer(
        question=question,
        expected_keywords=expected,
        user_answer=user_answer,
    )
