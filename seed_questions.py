"""
Seed script to populate the questions table from the CSV-based question bank.
Run this script once to initialize the questions in the database.
"""

from database import get_db, init_db
from models import Question
from question_bank import QUESTION_BANK, get_difficulty_for_question


def seed_questions():
    """Populate questions table from QUESTION_BANK (loaded from CSV)"""
    print("Initializing database tables...")
    init_db()

    print("Seeding questions...")

    with get_db() as db:
        # Check if questions already exist
        existing_count = db.query(Question).count()
        if existing_count > 0:
            print(f"Database already has {existing_count} questions.")
            response = input("Do you want to clear and re-seed? (yes/no): ")
            if response.lower() != 'yes':
                print("Seeding cancelled.")
                return

            # Clear existing questions
            db.query(Question).delete()
            db.commit()
            print("Existing questions cleared.")

        # Insert questions from QUESTION_BANK with correct difficulty from CSV
        questions_added = 0
        for job_role, questions_list in QUESTION_BANK.items():
            for question_text in questions_list:
                difficulty = get_difficulty_for_question(question_text)
                question = Question(
                    job_role=job_role,
                    question_text=question_text,
                    difficulty=difficulty,
                )
                db.add(question)
                questions_added += 1

        db.commit()
        print(f"Successfully added {questions_added} questions to the database!")

        # Display summary
        print("\nQuestions by role:")
        for role in QUESTION_BANK.keys():
            count = db.query(Question).filter(Question.job_role == role).count()
            print(f"  - {role}: {count} questions")

        # Display difficulty breakdown for Software Engineer
        print("\nSoftware Engineer difficulty breakdown:")
        for diff in ('easy', 'medium', 'hard'):
            count = db.query(Question).filter(
                Question.job_role == 'Software Engineer',
                Question.difficulty == diff,
            ).count()
            print(f"  - {diff}: {count} questions")


if __name__ == '__main__':
    seed_questions()
