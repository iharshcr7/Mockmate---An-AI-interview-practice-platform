# Interview System Improvements

## Overview
This document describes the improvements made to the interview system to address face accuracy issues and enhance question evaluation with keyword matching.

## Changes Made

### 1. Face Accuracy Improvements

#### Problem
- Face verification during interviews was not terminating sessions when face didn't match
- Thresholds were too lenient, allowing mismatches to continue

#### Solution
- **Improved Face Matching Thresholds**:
  - DeepFace embedding similarity threshold increased from 0.38 to 0.45 (more strict)
  - OpenCV fallback threshold increased from 0.62 to 0.68 (more strict)
  
- **Interview Termination Logic**:
  - Added mismatch streak counter that tracks consecutive face mismatches
  - Alert triggered after 3 consecutive mismatches
  - **Interview automatically terminates after 5 consecutive mismatches**
  - Returns `terminate: true` in the identity result when threshold is reached

#### Implementation Details
Location: `app.py` - `/api/analyze_frame` endpoint

```python
# Improved thresholds
matched = similarity >= 0.45  # DeepFace (was 0.38)
matched = identity_score >= 0.68  # OpenCV fallback (was 0.62)

# Termination logic
should_terminate = mismatch_streak >= 5
identity_result["terminate"] = should_terminate
```

### 2. Question Evaluation with Keyword Matching

#### Problem
- Question evaluation didn't properly use the question.json structure
- No keyword matching against expected answers
- Scoring was based only on semantic similarity without checking specific concepts

#### Solution
Created a new evaluation system that:
- Loads questions from question.json with role, difficulty, and expected answers
- Extracts keywords from expected answers
- Matches user answer keywords against expected keywords
- Combines keyword matching (60%) with semantic similarity (40%)
- Provides detailed feedback on missing concepts

#### New Files Created

**1. question_evaluator.py**
- `evaluate_answer_with_keywords()`: Main evaluation function
- Keyword extraction and matching
- Semantic similarity using Sentence Transformers
- Detailed feedback generation
- Returns:
  - Score (0-100)
  - Keyword matches count
  - Missing keywords
  - Semantic score
  - Detailed feedback

**2. question_loader.py**
- `load_questions_from_json()`: Loads and organizes questions by role and difficulty
- `get_questions_by_role_and_difficulty()`: Gets random questions for interview
- `get_all_roles()`: Lists available roles
- `get_question_count_by_role_difficulty()`: Counts available questions

#### Integration in app.py

The `/api/score` endpoint now:
1. Uses `evaluate_answer_with_keywords()` for evaluation
2. Matches user answer against expected keywords from question.json
3. Provides detailed feedback on missing concepts
4. Returns keyword matching statistics

The `/interview` endpoint now:
1. Loads questions from question.json based on role and difficulty
2. Falls back to CSV questions if needed
3. Ensures proper question selection

## Usage

### Face Verification During Interview

The frontend should monitor the `identity` field in `/api/analyze_frame` response:

```javascript
const response = await fetch('/api/analyze_frame', {
  method: 'POST',
  body: JSON.stringify({ image: dataUri })
});

const data = await response.json();

if (data.identity.alert) {
  // Show warning to user
  console.warn('Face mismatch detected');
}

if (data.identity.terminate) {
  // Terminate interview
  alert('Interview terminated: Face verification failed');
  window.location.href = '/home';
}
```

### Question Evaluation

The evaluation now returns detailed keyword matching information:

```javascript
const scoreResponse = await fetch('/api/score', {
  method: 'POST',
  body: JSON.stringify({
    transcript: userAnswer,
    duration_sec: duration,
    expressions: []
  })
});

const result = await scoreResponse.json();

console.log('Score:', result.overall);
console.log('Keyword matches:', result.breakdown.keyword_matches);
console.log('Total keywords:', result.breakdown.total_keywords);
console.log('Missing keywords:', result.breakdown.missing_concepts);
console.log('Feedback:', result.suggestions);
```

## Question.json Structure

The system expects questions in this format:

```json
{
  "role": "Software Engineer",
  "difficulty": "Beginner",
  "question": "What is a variable?",
  "short_answer": "Stores data.",
  "detailed_answer": "A variable is a named memory location used to store and modify data during program execution."
}
```

Supported difficulties:
- `Beginner` / `Easy`
- `Intermediate` / `Medium`
- `Advanced` / `Hard`

## Dependencies

The new evaluation system uses:
- `sentence-transformers` (optional, for semantic similarity)
- Falls back to keyword matching if not available

Install with:
```bash
pip install sentence-transformers
```

## Testing

### Test Face Verification
1. Start an interview
2. Move away from camera or cover face
3. After 3 frames, you should see a warning
4. After 5 frames, interview should terminate

### Test Question Evaluation
1. Start an interview
2. Answer a question with keywords from the expected answer
3. Check the score breakdown for keyword matches
4. Try answering without key concepts to see feedback

## Configuration

### Face Matching Thresholds
Edit in `app.py`:
```python
# DeepFace threshold (0.0 to 1.0, higher = stricter)
matched = similarity >= 0.45

# OpenCV fallback threshold (0.0 to 1.0, higher = stricter)
matched = identity_score >= 0.68
```

### Termination Threshold
Edit in `app.py`:
```python
# Number of consecutive mismatches before termination
should_terminate = mismatch_streak >= 5
```

### Evaluation Weights
Edit in `question_evaluator.py`:
```python
# Keyword vs semantic weight (must sum to 1.0)
final_score = (keyword_score * 0.6) + (semantic_score * 0.4)
```

## Troubleshooting

### Face verification too strict
- Lower the thresholds in app.py
- Increase termination threshold (e.g., from 5 to 7)

### Face verification too lenient
- Increase the thresholds in app.py
- Decrease termination threshold (e.g., from 5 to 3)

### Questions not loading from JSON
- Check question.json format
- Verify file path in question_loader.py
- Check console for error messages

### Evaluation scores too low
- Adjust keyword/semantic weights
- Check if expected answers have enough keywords
- Verify sentence-transformers is installed

## Future Enhancements

Potential improvements:
1. Add configurable thresholds via environment variables
2. Implement grace period for temporary face occlusion
3. Add more sophisticated NLP for answer evaluation
4. Support custom question banks per organization
5. Add real-time feedback during answer recording
