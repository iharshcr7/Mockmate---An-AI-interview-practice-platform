"""
Test script to verify signup with profile fields and response saving
"""

import requests
import json

BASE_URL = "http://localhost:5000"

def test_signup():
    """Test signup with all fields"""
    print("Testing signup...")
    
    payload = {
        "name": "Test User",
        "email": "testuser@example.com",
        "password": "test123",
        "university": "Stanford University",
        "qualification": "Bachelor of Science in Computer Science",
        "experience": "2 Years"
    }
    
    response = requests.post(f"{BASE_URL}/api/signup", json=payload)
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    if response.status_code == 201:
        user = response.json().get('user', {})
        print(f"\n✓ Signup successful!")
        print(f"  User ID: {user.get('user_id')}")
        print(f"  Name: {user.get('name')}")
        print(f"  University: {user.get('university')}")
        print(f"  Qualification: {user.get('qualification')}")
        print(f"  Experience: {user.get('experience')}")
        return True
    else:
        print(f"\n✗ Signup failed: {response.json().get('error')}")
        return False

def test_complete_interview():
    """Instructions for completing an interview"""
    print("\n" + "="*60)
    print("TO SAVE RESPONSES AND FEEDBACK:")
    print("="*60)
    print("""
1. Start the Flask app:
   python app.py

2. Open browser and go to: http://localhost:5000

3. Signup or Login

4. Start an interview from the home page

5. For EACH question, make sure you:
   - Record your answer
   - Click "Submit Answer" or "Score" button
   - This calls /api/score which saves the response

6. When finished, click "Complete Interview"
   - This calls /api/complete_interview
   - Sets end_time for the interview

7. Verify in database:
   mysql> SELECT * FROM responses;
   mysql> SELECT * FROM feedback;
   mysql> SELECT interview_id, end_time, status FROM interviews;
""")

if __name__ == "__main__":
    print("="*60)
    print("TESTING SIGNUP WITH PROFILE FIELDS")
    print("="*60)
    print("\nMake sure Flask app is running: python app.py\n")
    
    try:
        test_signup()
        test_complete_interview()
    except requests.exceptions.ConnectionError:
        print("\n✗ Error: Cannot connect to Flask app")
        print("  Please start the app first: python app.py")
    except Exception as e:
        print(f"\n✗ Error: {e}")
