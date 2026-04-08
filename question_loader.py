"""
Load questions from question.json based on role and difficulty
"""

from __future__ import annotations

import json
import os
import random
from typing import List, Dict, Any


_QUESTION_JSON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions_clean.json")


def load_questions_from_json() -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """
    Load questions from question.json and organize by role and difficulty
    Returns: {role: {difficulty: [questions]}}
    """
    try:
        with open(_QUESTION_JSON_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        organized = {}
        
        for item in data:
            if not isinstance(item, dict) or 'question' not in item:
                continue
            
            role = item.get('role', 'Software Engineer')
            difficulty = item.get('difficulty', 'Intermediate').lower()
            
            # Normalize difficulty names
            if difficulty == 'beginner':
                difficulty = 'easy'
            elif difficulty == 'intermediate':
                difficulty = 'medium'
            elif difficulty == 'advanced':
                difficulty = 'hard'
            
            if role not in organized:
                organized[role] = {'easy': [], 'medium': [], 'hard': []}
            
            if difficulty not in organized[role]:
                organized[role][difficulty] = []
            
            organized[role][difficulty].append(item)
        
        return organized
    except Exception as e:
        print(f"Error loading questions from JSON: {e}")
        return {}


def get_questions_by_role_and_difficulty(role: str, difficulty: str, count: int = 5) -> List[str]:
    """
    Get random questions for a specific role and difficulty
    """
    questions_data = load_questions_from_json()
    
    # Normalize inputs
    difficulty = difficulty.lower()
    if difficulty == 'beginner':
        difficulty = 'easy'
    elif difficulty == 'intermediate':
        difficulty = 'medium'
    elif difficulty == 'advanced':
        difficulty = 'hard'
    
    # Get questions for the role and difficulty
    if role in questions_data and difficulty in questions_data[role]:
        available_questions = questions_data[role][difficulty]
        
        # Shuffle and select
        random.shuffle(available_questions)
        selected = available_questions[:count]
        
        # Extract just the question text
        question_texts = [q['question'] for q in selected]
        
        # If we don't have enough, add from other difficulties
        if len(question_texts) < count and role in questions_data:
            remaining = count - len(question_texts)
            other_difficulties = [d for d in ['easy', 'medium', 'hard'] if d != difficulty]
            
            for other_diff in other_difficulties:
                if remaining <= 0:
                    break
                if other_diff in questions_data[role]:
                    other_questions = questions_data[role][other_diff]
                    random.shuffle(other_questions)
                    for q in other_questions:
                        if q['question'] not in question_texts:
                            question_texts.append(q['question'])
                            remaining -= 1
                            if remaining <= 0:
                                break
        
        return question_texts
    
    return []


def get_all_roles() -> List[str]:
    """Get all available roles from question.json"""
    questions_data = load_questions_from_json()
    return list(questions_data.keys())


def get_question_count_by_role_difficulty(role: str, difficulty: str) -> int:
    """Get the count of questions available for a role and difficulty"""
    questions_data = load_questions_from_json()
    
    difficulty = difficulty.lower()
    if difficulty == 'beginner':
        difficulty = 'easy'
    elif difficulty == 'intermediate':
        difficulty = 'medium'
    elif difficulty == 'advanced':
        difficulty = 'hard'
    
    if role in questions_data and difficulty in questions_data[role]:
        return len(questions_data[role][difficulty])
    
    return 0
