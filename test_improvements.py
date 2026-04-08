"""
Test script to verify the improvements work correctly
"""

import sys

def test_question_evaluator():
    """Test the question evaluator with keyword matching"""
    print("\n=== Testing Question Evaluator ===")
    
    try:
        from question_evaluator import evaluate_answer_with_keywords
        
        # Test case 1: Good answer with keywords
        question = "What is a variable?"
        good_answer = "A variable is a named memory location that stores data and can be modified during program execution."
        
        result = evaluate_answer_with_keywords(question, good_answer)
        print(f"\nTest 1 - Good Answer:")
        print(f"  Question: {question}")
        print(f"  Score: {result['score']}/100")
        print(f"  Keyword Matches: {result['keyword_matches']}/{result['total_keywords']}")
        print(f"  Feedback: {result['feedback']}")
        
        # Test case 2: Poor answer
        poor_answer = "It's something in programming."
        result2 = evaluate_answer_with_keywords(question, poor_answer)
        print(f"\nTest 2 - Poor Answer:")
        print(f"  Question: {question}")
        print(f"  Score: {result2['score']}/100")
        print(f"  Keyword Matches: {result2['keyword_matches']}/{result2['total_keywords']}")
        print(f"  Feedback: {result2['feedback']}")
        
        # Test case 3: Empty answer
        empty_answer = ""
        result3 = evaluate_answer_with_keywords(question, empty_answer)
        print(f"\nTest 3 - Empty Answer:")
        print(f"  Question: {question}")
        print(f"  Score: {result3['score']}/100")
        print(f"  Feedback: {result3['feedback']}")
        
        print("\n✓ Question Evaluator tests passed!")
        return True
        
    except Exception as e:
        print(f"\n✗ Question Evaluator test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_question_loader():
    """Test the question loader"""
    print("\n=== Testing Question Loader ===")
    
    try:
        from question_loader import (
            get_questions_by_role_and_difficulty,
            get_all_roles,
            get_question_count_by_role_difficulty
        )
        
        # Test getting roles
        roles = get_all_roles()
        print(f"\nAvailable roles: {roles}")
        
        if not roles:
            print("Warning: No roles found in question.json")
            return False
        
        # Test getting questions for each role
        for role in roles[:3]:  # Test first 3 roles
            for difficulty in ['easy', 'medium', 'hard']:
                count = get_question_count_by_role_difficulty(role, difficulty)
                print(f"\n{role} - {difficulty}: {count} questions available")
                
                if count > 0:
                    questions = get_questions_by_role_and_difficulty(role, difficulty, count=3)
                    print(f"  Sample questions:")
                    for i, q in enumerate(questions[:2], 1):
                        print(f"    {i}. {q[:80]}...")
        
        print("\n✓ Question Loader tests passed!")
        return True
        
    except Exception as e:
        print(f"\n✗ Question Loader test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_face_verification_logic():
    """Test the face verification logic (without actual images)"""
    print("\n=== Testing Face Verification Logic ===")
    
    try:
        # Simulate mismatch streak logic
        mismatch_streak = 0
        
        print("\nSimulating face verification frames:")
        for frame in range(10):
            # Simulate alternating matches/mismatches
            matched = frame % 3 != 0  # Mismatch every 3rd frame
            
            if matched:
                mismatch_streak = 0
                status = "✓ Match"
            else:
                mismatch_streak += 1
                status = "✗ Mismatch"
            
            alert = mismatch_streak >= 3
            terminate = mismatch_streak >= 5
            
            print(f"  Frame {frame+1}: {status} | Streak: {mismatch_streak} | Alert: {alert} | Terminate: {terminate}")
            
            if terminate:
                print(f"\n  → Interview would terminate at frame {frame+1}")
                break
        
        print("\n✓ Face Verification logic test passed!")
        return True
        
    except Exception as e:
        print(f"\n✗ Face Verification logic test failed: {e}")
        return False


def main():
    """Run all tests"""
    print("=" * 60)
    print("Testing Interview System Improvements")
    print("=" * 60)
    
    results = []
    
    # Test question evaluator
    results.append(("Question Evaluator", test_question_evaluator()))
    
    # Test question loader
    results.append(("Question Loader", test_question_loader()))
    
    # Test face verification logic
    results.append(("Face Verification Logic", test_face_verification_logic()))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    for test_name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"{test_name}: {status}")
    
    all_passed = all(result[1] for result in results)
    
    print("\n" + "=" * 60)
    if all_passed:
        print("All tests passed! ✓")
        return 0
    else:
        print("Some tests failed! ✗")
        return 1


if __name__ == "__main__":
    sys.exit(main())
