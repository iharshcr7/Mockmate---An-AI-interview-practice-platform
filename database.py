import os
from contextlib import contextmanager
from urllib.parse import quote_plus
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, scoped_session
from models import Base

# Database configuration
# Build DSN safely so special characters in passwords (e.g., @) are encoded.
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "harsh")
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "3306")
DB_NAME = os.environ.get("DB_NAME", "interview_db")

encoded_pwd = quote_plus(DB_PASSWORD)
default_url = f"mysql+pymysql://{DB_USER}:{encoded_pwd}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Format: mysql+pymysql://username:password@host:port/database
DATABASE_URL = os.environ.get("DATABASE_URL", default_url)

# Create engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # Verify connections before using
    pool_recycle=3600,   # Recycle connections after 1 hour
    echo=False           # Set to True for SQL query logging
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Thread-safe session
db_session = scoped_session(SessionLocal)


def init_db():
    """Create all tables in the database"""
    Base.metadata.create_all(bind=engine)
    _ensure_user_columns()
    print("Database tables created successfully!")


def _ensure_user_columns():
    inspector = inspect(engine)
    if 'users' not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("users")}
    statements = []
    if "face_image_path" not in columns:
        statements.append("ALTER TABLE users ADD COLUMN face_image_path VARCHAR(255) NULL")
    if "face_registered_at" not in columns:
        statements.append("ALTER TABLE users ADD COLUMN face_registered_at DATETIME NULL")

    if not statements:
        return

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def drop_db():
    """Drop all tables from the database"""
    Base.metadata.drop_all(bind=engine)
    print("Database tables dropped!")


@contextmanager
def get_db():
    """
    Context manager for database sessions.
    Usage:
        with get_db() as db:
            user = db.query(User).first()
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_session():
    """
    Get a database session (for use in Flask routes).
    Remember to close the session after use or use try/finally.
    """
    return SessionLocal()
