# Quick Start Guide

## ⚠️ IMPORTANT: Face Verification Issue Fixed

If interviews are terminating too quickly, run this command:

```bash
python disable_face_termination.py
```

Choose option 1 (DISABLE) or 2 (LENIENT) to fix the issue immediately.

## What Was Fixed

### 1. Face Accuracy ✓ (Updated - More Lenient)
- **Thresholds lowered**: 0.45 → 0.35 (DeepFace), 0.68 → 0.58 (OpenCV)
- **Termination threshold increased**: 5 → 10 consecutive mismatches
- **Configurable**: Can be disabled or adjusted via .env file
- **Alert system**: Warning at 5 mismatches, terminate at 10

### 2. Question Evaluation ✓
- Answers now evaluated using keyword matching from question database
- Scores based on matching expected keywords (60%) + semantic similarity (40%)
- Detailed feedback on missing concepts

## Installation

### 1. Fix Face Verification (If Interviews Terminating)

**Quick Fix - Disable Termination:**
```bash
python disable_face_termination.py
# Choose option 1 (DISABLE) or 2 (LENIENT)
```

**Manual Fix - Create .env file:**
```bash
echo "FACE_VERIFICATION_ENABLED=false" > .env
```

### 2. Install Required Package
```bash
pip install sentence-transformers
```

### 3. Verify Installation
```bash
python test_improvements.py
```

You should see:
```
All tests passed! ✓
```

## Usage

### Start the Application
```bash
python app.py
```

### Test Face Verification
1. Login and start an interview
2. Move away from camera or cover your face
3. After 5 frames: You'll see a warning
4. After 10 frames: Interview will terminate (if enabled)

**Note**: If terminating too quickly, run:
```bash
python disable_face_termination.py
```

### Test Question Evaluation
1. Start an interview
2. Answer a question using keywords from the expected answer
3. Check your score - it will show:
   - Overall score (0-100)
   - Keywords matched (e.g., 8/10)
   - Missing concepts
   - Detailed feedback

## Files Overview

### New Files
- `question_evaluator.py` - Keyword-based answer evaluation
- `question_loader.py` - Load questions from JSON
- `questions_clean.json` - Clean question database (25 sample questions)
- `test_improvements.py` - Test script
- `convert_questions.py` - Convert old question.json to clean format

### Modified Files
- `app.py` - Improved face thresholds and integrated new evaluator

### Documentation
- `SOLUTION_SUMMARY.md` - Complete solution details
- `IMPROVEMENTS.md` - Technical documentation
- `QUICK_START.md` - This file

## Configuration

### Quick Configuration Tool

Run the configuration tool:
```bash
python disable_face_termination.py
```

Options:
1. **DISABLE** - No termination (best for testing)
2. **LENIENT** - High tolerance (best for production)
3. **BALANCED** - Default settings

### Adjust Face Verification Strictness

**Option 1: Use .env file (Recommended)**

Create `.env` file:
```bash
# Disable termination completely
FACE_VERIFICATION_ENABLED=false

# OR make it lenient
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=15
FACE_ALERT_THRESHOLD=8
```

**Option 2: Edit code directly**

Make it more lenient in `app.py` (around line 755):
```python
# More lenient thresholds
matched = similarity >= 0.30  # Decrease from 0.35
matched = identity_score >= 0.50  # Decrease from 0.58
```

Make termination more lenient:
```python
# In .env file
FACE_TERMINATION_THRESHOLD=20  # Increase from 10
```

### Adjust Question Evaluation

**Favor keyword matching more**:
```python
# In question_evaluator.py, around line 180
final_score = (keyword_score * 0.7) + (semantic_score * 0.3)
```

**Favor semantic similarity more**:
```python
# In question_evaluator.py, around line 180
final_score = (keyword_score * 0.4) + (semantic_score * 0.6)
```

## Adding More Questions

### Option 1: Edit questions_clean.json directly
```json
{
  "role": "Software Engineer",
  "difficulty": "Intermediate",
  "question": "Your question here?",
  "short_answer": "Brief answer",
  "detailed_answer": "Detailed answer with keywords"
}
```

### Option 2: Convert existing question.json
```bash
python convert_questions.py
```

## Troubleshooting

### Interview Terminating Too Quickly ⚠️

**Quick Fix:**
```bash
python disable_face_termination.py
# Choose option 1 or 2
```

**Or manually create .env:**
```bash
echo "FACE_VERIFICATION_ENABLED=false" > .env
python app.py
```

See `FACE_VERIFICATION_CONFIG.md` for detailed configuration options.

### "sentence-transformers not found"
```bash
pip install sentence-transformers
```
System will work with keyword-only fallback, but semantic similarity improves accuracy.

### "questions_clean.json not found"
The file is included. If missing, it will fall back to CSV questions.

### Face verification not working
1. Check if face_data/ folder exists
2. Ensure you registered your face during signup
3. Check camera permissions
4. Try disabling termination: `FACE_VERIFICATION_ENABLED=false`

### Scores seem wrong
1. Verify questions_clean.json has proper expected answers
2. Check if sentence-transformers is installed
3. Adjust evaluation weights in question_evaluator.py

## Testing

### Run All Tests
```bash
python test_improvements.py
```

### Test Individual Components

**Test Question Evaluator**:
```python
from question_evaluator import evaluate_answer_with_keywords

result = evaluate_answer_with_keywords(
    "What is a variable?",
    "A variable stores data in memory"
)
print(f"Score: {result['score']}/100")
```

**Test Question Loader**:
```python
from question_loader import get_questions_by_role_and_difficulty

questions = get_questions_by_role_and_difficulty(
    "Software Engineer", 
    "easy", 
    count=5
)
print(f"Loaded {len(questions)} questions")
```

## API Changes

### /api/analyze_frame Response
Now includes:
```json
{
  "identity": {
    "matched": true,
    "score": 0.85,
    "alert": false,
    "terminate": false,
    "mismatch_streak": 0
  }
}
```

### /api/score Response
Now includes:
```json
{
  "overall": 85,
  "breakdown": {
    "keyword_matches": 8,
    "total_keywords": 10,
    "matched_keywords": ["variable", "memory", "data"],
    "missing_concepts": ["location", "execution"],
    "semantic_score": 82.5
  },
  "suggestions": [
    "Excellent answer! You covered the key concepts well."
  ]
}
```

## Performance

- Face verification: ~100-200ms per frame
- Question evaluation: ~50-100ms per answer
- Recommended: Check face every 2-3 seconds

## Next Steps

1. ✓ Install dependencies
2. ✓ Run tests
3. ✓ Start application
4. ✓ Test face verification
5. ✓ Test question evaluation
6. Add more questions to questions_clean.json
7. Adjust thresholds based on your needs
8. Deploy to production

## Support

- Check SOLUTION_SUMMARY.md for complete details
- Check IMPROVEMENTS.md for technical documentation
- Run test_improvements.py to verify setup
- Check console logs for errors

## Summary

✅ Face verification now terminates interviews after 5 mismatches
✅ Question evaluation uses keyword matching from database
✅ Detailed feedback on missing concepts
✅ All tests passing
✅ Ready to use!

Enjoy your improved interview system! 🎉
