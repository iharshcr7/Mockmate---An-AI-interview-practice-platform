from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Numeric, 
    ForeignKey, TIMESTAMP, CheckConstraint, DateTime
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class User(Base):
    __tablename__ = 'users'
    
    user_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default='candidate')
    
    # Education and Experience fields
    university = Column(String(200), nullable=True)
    qualification = Column(String(100), nullable=True)
    experience = Column(String(200), nullable=True)
    face_image_path = Column(String(255), nullable=True)
    face_registered_at = Column(DateTime, nullable=True)
    
    __table_args__ = (
        CheckConstraint("role IN ('candidate', 'admin', 'recruiter')", name='check_user_role'),
    )
    
    # Relationships
    interviews = relationship('Interview', back_populates='user', cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'user_id': self.user_id,
            'name': self.name,
            'email': self.email,
            'role': self.role,
            'university': self.university,
            'qualification': self.qualification,
            'experience': self.experience,
            'face_registered': bool(self.face_image_path),
            'face_registered_at': self.face_registered_at.isoformat() if self.face_registered_at else None,
        }


class Interview(Base):
    __tablename__ = 'interviews'
    
    interview_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    job_role = Column(String(100), nullable=False)
    difficulty = Column(String(20), default='medium')
    start_time = Column(DateTime, nullable=False, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    status = Column(String(50), default='scheduled')
    
    __table_args__ = (
        CheckConstraint("status IN ('scheduled', 'in_progress', 'completed')", name='check_interview_status'),
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name='check_interview_difficulty'),
    )
    
    # Relationships
    user = relationship('User', back_populates='interviews')
    responses = relationship('Response', back_populates='interview', cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'interview_id': self.interview_id,
            'user_id': self.user_id,
            'job_role': self.job_role,
            'difficulty': self.difficulty,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'status': self.status
        }


class Question(Base):
    __tablename__ = 'questions'
    
    question_id = Column(Integer, primary_key=True, autoincrement=True)
    job_role = Column(String(100), nullable=False, index=True)
    question_text = Column(Text, nullable=False)
    difficulty = Column(String(20), default='medium')
    
    __table_args__ = (
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name='check_question_difficulty'),
    )
    
    # Relationships
    responses = relationship('Response', back_populates='question')
    
    def to_dict(self):
        return {
            'question_id': self.question_id,
            'job_role': self.job_role,
            'question_text': self.question_text,
            'difficulty': self.difficulty
        }


class Response(Base):
    __tablename__ = 'responses'
    
    response_id = Column(Integer, primary_key=True, autoincrement=True)
    interview_id = Column(Integer, ForeignKey('interviews.interview_id', ondelete='CASCADE'), nullable=False)
    question_id = Column(Integer, ForeignKey('questions.question_id'), nullable=False)
    transcript = Column(Text, nullable=True)
    duration = Column(Numeric(5, 2), nullable=True)  # in seconds
    filler_count = Column(Integer, default=0)
    ai_score = Column(Numeric(5, 2), nullable=True)
    
    __table_args__ = (
        CheckConstraint('ai_score >= 0 AND ai_score <= 100', name='check_ai_score_range'),
    )
    
    # Relationships
    interview = relationship('Interview', back_populates='responses')
    question = relationship('Question', back_populates='responses')
    feedback = relationship('Feedback', back_populates='response', uselist=False, cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'response_id': self.response_id,
            'interview_id': self.interview_id,
            'question_id': self.question_id,
            'transcript': self.transcript,
            'duration': float(self.duration) if self.duration else None,
            'filler_count': self.filler_count,
            'ai_score': float(self.ai_score) if self.ai_score is not None else None
        }


class Feedback(Base):
    __tablename__ = 'feedback'
    
    feedback_id = Column(Integer, primary_key=True, autoincrement=True)
    response_id = Column(Integer, ForeignKey('responses.response_id', ondelete='CASCADE'), unique=True, nullable=False)
    grammar_score = Column(Numeric(5, 2), nullable=True)
    tone_score = Column(Numeric(5, 2), nullable=True)
    pace_score = Column(Numeric(5, 2), nullable=True)
    confidence_score = Column(Numeric(5, 2), nullable=True)
    structure_score = Column(Numeric(5, 2), nullable=True)
    suggestions = Column(Text, nullable=True)
    
    __table_args__ = (
        CheckConstraint('grammar_score BETWEEN 0 AND 100', name='check_grammar_score'),
        CheckConstraint('tone_score BETWEEN 0 AND 100', name='check_tone_score'),
        CheckConstraint('pace_score BETWEEN 0 AND 100', name='check_pace_score'),
        CheckConstraint('confidence_score BETWEEN 0 AND 100', name='check_confidence_score'),
        CheckConstraint('structure_score BETWEEN 0 AND 100', name='check_structure_score'),
    )
    
    # Relationships
    response = relationship('Response', back_populates='feedback')
    
    def to_dict(self):
        return {
            'feedback_id': self.feedback_id,
            'response_id': self.response_id,
            'grammar_score': float(self.grammar_score) if self.grammar_score else None,
            'tone_score': float(self.tone_score) if self.tone_score else None,
            'pace_score': float(self.pace_score) if self.pace_score else None,
            'confidence_score': float(self.confidence_score) if self.confidence_score else None,
            'structure_score': float(self.structure_score) if self.structure_score else None,
            'suggestions': self.suggestions
        }
