"""
Quick script to disable face verification termination
"""

import os

def disable_face_termination():
    """Create .env file with face termination disabled"""
    env_content = """# Face Verification - DISABLED
FACE_VERIFICATION_ENABLED=false

# This disables automatic interview termination due to face mismatch
# Face verification will still run but won't terminate interviews
"""
    
    with open('.env', 'w') as f:
        f.write(env_content)
    
    print("✓ Face verification termination DISABLED")
    print("\nCreated .env file with:")
    print("  FACE_VERIFICATION_ENABLED=false")
    print("\nInterviews will no longer terminate due to face mismatch.")
    print("Restart the application for changes to take effect:")
    print("  python app.py")


def enable_lenient_mode():
    """Create .env file with lenient face verification"""
    env_content = """# Face Verification - LENIENT MODE
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=15
FACE_ALERT_THRESHOLD=8

# Lenient settings:
# - Allows 15 consecutive mismatches before termination
# - Shows warning after 8 mismatches
# - Good for production with varied lighting/angles
"""
    
    with open('.env', 'w') as f:
        f.write(env_content)
    
    print("✓ Face verification set to LENIENT mode")
    print("\nCreated .env file with:")
    print("  FACE_VERIFICATION_ENABLED=true")
    print("  FACE_TERMINATION_THRESHOLD=15")
    print("  FACE_ALERT_THRESHOLD=8")
    print("\nThis allows more tolerance for temporary face occlusion.")
    print("Restart the application for changes to take effect:")
    print("  python app.py")


def enable_balanced_mode():
    """Create .env file with balanced face verification"""
    env_content = """# Face Verification - BALANCED MODE
FACE_VERIFICATION_ENABLED=true
FACE_TERMINATION_THRESHOLD=10
FACE_ALERT_THRESHOLD=5

# Balanced settings (default):
# - Allows 10 consecutive mismatches before termination
# - Shows warning after 5 mismatches
# - Good balance between security and user experience
"""
    
    with open('.env', 'w') as f:
        f.write(env_content)
    
    print("✓ Face verification set to BALANCED mode")
    print("\nCreated .env file with:")
    print("  FACE_VERIFICATION_ENABLED=true")
    print("  FACE_TERMINATION_THRESHOLD=10")
    print("  FACE_ALERT_THRESHOLD=5")
    print("\nThis is the default balanced setting.")
    print("Restart the application for changes to take effect:")
    print("  python app.py")


def main():
    print("=" * 60)
    print("Face Verification Configuration")
    print("=" * 60)
    print("\nChoose a configuration mode:")
    print("\n1. DISABLE - No termination (recommended for testing)")
    print("2. LENIENT - High tolerance (recommended for production)")
    print("3. BALANCED - Default settings")
    print("4. EXIT")
    
    choice = input("\nEnter choice (1-4): ").strip()
    
    if choice == "1":
        disable_face_termination()
    elif choice == "2":
        enable_lenient_mode()
    elif choice == "3":
        enable_balanced_mode()
    elif choice == "4":
        print("Exiting...")
    else:
        print("Invalid choice. Exiting...")


if __name__ == "__main__":
    main()
