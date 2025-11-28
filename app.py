from __future__ import annotations

import base64
import os
import tempfile
from typing import Any, Dict, List
from datetime import datetime
from functools import wraps

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv not required if environment variables are set another way

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash

# Optional ML imports (for video analysis features)
try:
    import cv2
    import numpy as np
    from fer.fer import FER
    from ultralytics import YOLO
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    print("Warning: ML libraries not installed. Video analysis features will be disabled.")

from database import get_db_session, init_db
from models import User, Interview, Question, Response, Feedback

try:
    # Local question bank (root-level file added by this patch)
    from question_bank import QUESTION_BANK, evaluate_answer_for_question  # type: ignore
except Exception:
    # Fallback if file is missing
    QUESTION_BANK = {
        "Software Engineer": [
            "Tell me about a challenging bug you resolved and your approach.",
            "Describe a system you designed. What were key trade-offs?",
            "How do you ensure code quality and maintainability?",
            "Explain a time you improved performance. What changed and why?",
            "Walk through an example of collaborating across teams to deliver a feature.",
        ],
    }
    def evaluate_answer_for_question(question: str, user_answer: str):
        return {"correctness": 0}

# Optional Whisper import for server-side transcription
try:
    import whisper  # type: ignore
    WHISPER_AVAILABLE = True
except Exception:
    WHISPER_AVAILABLE = False


# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'authentication_required'}), 401
        return f(*args, **kwargs)
    return decorated_function


def create_app() -> Flask:
    # Serve CSS directly from /styles
    app = Flask(__name__, static_folder="styles", static_url_path="/styles")
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-me")

    # Ensure tables exist (no-op if already created)
    try:
        init_db()
    except Exception as e:
        # Avoid crashing startup; will surface in API if still misconfigured
        print(f"Database init warning: {e}")

    # Load models once per process (only if ML libraries are available)
    if ML_AVAILABLE:
        weights_path = os.environ.get("YOLO_WEIGHTS", "yolov8n.pt")
        app.yolo = YOLO(weights_path)  # type: ignore[attr-defined]
        # Use FER without MTCNN for better smile detection (MTCNN can be too strict)
        app.fer = FER(mtcnn=False)  # type: ignore[attr-defined]
    else:
        app.yolo = None  # type: ignore[attr-defined]
        app.fer = None  # type: ignore[attr-defined]

    # Whisper model cache (lazy load on first use)
    app.whisper_model = None  # type: ignore[attr-defined]

    @app.route("/")
    def home():
        return render_template("index.html")

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/help")
    def help_page():
        return render_template("help.html")

    @app.route("/trydemo")
    def trydemo():
        return render_template("trydemo.html")

    @app.route("/login")
    def login():
        return render_template("login.html")

    @app.route("/signup")
    def signup():
        return render_template("signup.html")
    
    @app.post("/api/signup")
    def api_signup():
        data = request.get_json(silent=True) or {}
        name = data.get('name', '').strip()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '').strip()
        university = data.get('university', '').strip() or None
        qualification = data.get('qualification', '').strip() or None
        experience = data.get('experience', '').strip() or None
        
        if not all([name, email, password]):
            return jsonify({'error': 'All fields are required'}), 400
        
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        
        db = get_db_session()
        try:
            # Check if user already exists
            existing_user = db.query(User).filter(User.email == email).first()
            if existing_user:
                return jsonify({'error': 'Email already registered'}), 400
            
            # Create new user
            new_user = User(
                name=name,
                email=email,
                password_hash=generate_password_hash(password),
                role='candidate',
                university=university,
                qualification=qualification,
                experience=experience
            )
            db.add(new_user)
            db.commit()
            db.refresh(new_user)
            
            # Log the user in
            session['user_id'] = new_user.user_id
            session['user_name'] = new_user.name
            session['user_email'] = new_user.email
            session.modified = True
            
            return jsonify({
                'success': True,
                'user': new_user.to_dict()
            }), 201
        except Exception as e:
            db.rollback()
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.post("/api/login")
    def api_login():
        data = request.get_json(silent=True) or {}
        email = data.get('email', '').strip().lower()
        password = data.get('password', '').strip()
        
        if not all([email, password]):
            return jsonify({'error': 'Email and password are required'}), 400
        
        db = get_db_session()
        try:
            user = db.query(User).filter(User.email == email).first()
            
            if not user or not check_password_hash(user.password_hash, password):
                return jsonify({'error': 'Invalid email or password'}), 401
            
            # Set session
            session['user_id'] = user.user_id
            session['user_name'] = user.name
            session['user_email'] = user.email
            session.modified = True
            
            return jsonify({
                'success': True,
                'user': user.to_dict()
            }), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.post("/api/logout")
    def api_logout():
        session.clear()
        return jsonify({'success': True}), 200
    
    @app.get("/api/me")
    @login_required
    def api_me():
        """Get current logged in user info"""
        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session['user_id']).first()
            if not user:
                return jsonify({'error': 'User not found'}), 404
            return jsonify(user.to_dict()), 200
        finally:
            db.close()

    @app.route("/home")
    def dashboard():
        return render_template("home.html")
    
    @app.route("/profile", endpoint='user_profile')
    @login_required
    def profile_page():
        """User profile page"""
        return render_template("profile.html")
    
    @app.route("/interview-history", endpoint='interview_history_page')
    @login_required
    def interview_history_view():
        """Interview history page"""
        return render_template("interview_history.html")

    @app.route("/interview-answers")
    @login_required
    def interview_answers_page():
        """Page to view interview answers"""
        return render_template("answers.html")

    @app.route("/interview-feedback")
    @login_required
    def interview_feedback_page():
        """Page to view interview feedback"""
        return render_template("feedback.html")
    
    @app.route("/history")
    def history():
        return render_template("history.html")

    # Serve assets (images) from /assets path
    from flask import send_from_directory

    @app.route('/assets/<path:filename>')
    def assets(filename: str):
        return send_from_directory('assets', filename)

    @app.get("/interview")
    @login_required
    def interview():
        role = request.args.get("role") or "Software Engineer"
        difficulty = request.args.get("difficulty") or "medium"
        
        # Map frontend difficulty values to database values
        difficulty_map = {
            'beginner': 'easy',
            'easy': 'easy',
            'intermediate': 'medium',
            'medium': 'medium',
            'advanced': 'hard',
            'hard': 'hard'
        }
        difficulty = difficulty_map.get(difficulty.lower(), 'medium')
        
        topics = request.args.get("topics") or ""
        try:
            requested_count = max(1, min(10, int(request.args.get("count", 5))))
        except ValueError:
            requested_count = 5
        limit_note = None

        db = get_db_session()
        try:
            # Fetch questions from database (preferred: match difficulty)
            db_questions = db.query(Question).filter(
                Question.job_role == role,
                Question.difficulty == difficulty
            ).limit(requested_count).all()

            # If still short, allow any difficulty for this role
            if len(db_questions) < requested_count:
                more_needed = requested_count - len(db_questions)
                fallback_db = db.query(Question).filter(
                    Question.job_role == role,
                    Question.question_id.notin_([q.question_id for q in db_questions])
                ).limit(more_needed).all()
                db_questions.extend(fallback_db)

            selected = [q.question_text for q in db_questions]
            question_ids = [q.question_id for q in db_questions]

            # Fallback to question bank to fill remaining slots
            if len(selected) < requested_count:
                questions = QUESTION_BANK.get(role) or next(iter(QUESTION_BANK.values()))
                # Avoid duplicates with existing selected texts
                for q_text in questions:
                    if len(selected) >= requested_count:
                        break
                    if q_text in selected:
                        continue
                    existing = db.query(Question).filter(
                        Question.job_role == role,
                        Question.question_text == q_text
                    ).first()
                    if existing:
                        question_ids.append(existing.question_id)
                        selected.append(q_text)
                        continue

                    new_q = Question(
                        job_role=role,
                        question_text=q_text,
                        difficulty=difficulty
                    )
                    db.add(new_q)
                    db.flush()  # assign primary key without full commit
                    question_ids.append(new_q.question_id)
                    selected.append(q_text)

                db.commit()

            # If we still have fewer questions than requested, inform the user
            if len(selected) < requested_count:
                limit_note = f"Only {len(selected)} questions are available for {role} right now."
            
            # Create interview record
            new_interview = Interview(
                user_id=session['user_id'],
                job_role=role,
                difficulty=difficulty,
                start_time=datetime.utcnow(),
                status='in_progress'
            )
            db.add(new_interview)
            db.commit()
            db.refresh(new_interview)
            
            # Store in session
            session["interview_id"] = new_interview.interview_id
            session["role"] = role
            session["difficulty"] = difficulty
            session["topics"] = topics
            session["questions"] = selected
            session["question_ids"] = question_ids
            session["q_index"] = 0
            session["expressions"] = []  # store sampled smiles if desired
            session["responses"] = []  # track responses for each question
            session.modified = True

            return render_template(
                "interview.html",
                role=role,
                total=len(selected),
                index=1,
                question=selected[0],
                limit_note=limit_note,
            )
        except Exception as e:
            db.rollback()
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()

    @app.post("/api/next_question")
    def next_question():
        questions: List[str] = session.get("questions", [])
        if not questions:
            return jsonify({"error": "no_session"}), 400
        q_index = int(session.get("q_index", 0)) + 1
        if q_index >= len(questions):
            return jsonify({"done": True})
        session["q_index"] = q_index
        session.modified = True
        return jsonify({
            "done": False,
            "index": q_index + 1,
            "total": len(questions),
            "question": questions[q_index],
        })

    @app.post("/api/prev_question")
    def prev_question():
        questions: List[str] = session.get("questions", [])
        if not questions:
            return jsonify({"error": "no_session"}), 400
        current = int(session.get("q_index", 0))
        q_index = max(0, current - 1)
        session["q_index"] = q_index
        session.modified = True
        return jsonify({
            "index": q_index + 1,
            "total": len(questions),
            "question": questions[q_index],
        })

    @app.post("/api/analyze_frame")
    def analyze_frame():
        if not ML_AVAILABLE:
            return jsonify({"error": "ml_not_available", "faces": 0, "happy": 0.0, "detections": []}), 200
        
        payload = request.get_json(silent=True) or {}
        data_uri = payload.get("image")
        if not data_uri or "," not in data_uri:
            return jsonify({"error": "bad_image"}), 400

        try:
            b64 = data_uri.split(",", 1)[1]
            frame_bytes = base64.b64decode(b64)
            arr = np.frombuffer(frame_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        except Exception:
            return jsonify({"error": "decode_failed"}), 400

        # Downscale for speed
        h, w = img.shape[:2]
        scale = 640.0 / max(h, w)
        img_small = cv2.resize(img, (int(w * scale), int(h * scale))) if scale < 1 else img

        # YOLO detection (optional contextual info)
        try:
            yres = app.yolo.predict(img_small, verbose=False, conf=0.25, imgsz=640)
            dets: List[Dict[str, Any]] = []
            if yres:
                r0 = yres[0]
                names = r0.names
                xyxy = getattr(r0.boxes, 'xyxy', None)
                cls = getattr(r0.boxes, 'cls', None)
                conf = getattr(r0.boxes, 'conf', None)
                if xyxy is not None and cls is not None and conf is not None:
                    for b, c, s in zip(xyxy.tolist(), cls.tolist(), conf.tolist()):
                        dets.append({
                            "box": [float(v) for v in b],
                            "label": names.get(int(c), str(int(c))),
                            "conf": float(s),
                        })
        except Exception:
            dets = []

        # Use FER directly on full frame for better detection
        try:
            # Convert to RGB for FER
            rgb_frame = cv2.cvtColor(img_small, cv2.COLOR_BGR2RGB)
            emotions = app.fer.detect_emotions(rgb_frame) or []
        except Exception as e:
            print(f"FER detection error: {e}")
            emotions = []

        faces = len(emotions)
        happy_vals = [e.get("emotions", {}).get("happy", 0.0) for e in emotions]
        happy = float(sum(happy_vals) / len(happy_vals)) if happy_vals else 0.0
        
        # Debug output
        if emotions:
            print(f"Detected {faces} face(s), happy score: {happy:.3f}")
            for i, e in enumerate(emotions):
                emo = e.get("emotions", {})
                print(f"  Face {i+1}: happy={emo.get('happy', 0):.2f}, neutral={emo.get('neutral', 0):.2f}")

        # Optionally store a small sample in session
        samples: List[float] = session.get("expressions", [])
        samples.append(round(happy, 3))
        if len(samples) > 100:
            samples = samples[-100:]
        session["expressions"] = samples
        session.modified = True

        return jsonify({
            "faces": faces,
            "happy": round(happy, 3),
            "detections": dets[:5],
        })

    @app.post("/api/score")
    def score():
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        transcript: str = (payload.get("transcript") or "").strip()
        duration_sec: float = float(payload.get("duration_sec") or 0)
        expressions: List[float] = payload.get("expressions") or session.get("expressions", [])

        if not transcript:
            return jsonify({"error": "missing_input"}), 400
        if duration_sec < 0:
            duration_sec = 0

        words = [w for w in transcript.split() if any(c.isalpha() for c in w)]
        word_count = len(words)
        wpm = (word_count / duration_sec) * 60 if duration_sec else 0

        filler_words = {"um", "uh", "like", "you know", "so", "actually", "basically", "literally", "kind of", "sort of", "okay", "ok"}
        lower = transcript.lower()
        filler_count = sum(lower.count(fw) for fw in filler_words)

        smile_ratio = float(sum(expressions) / len(expressions)) if expressions else 0.0

        # Strict semantic correctness using keywords per question
        questions: List[str] = session.get("questions", [])
        q_index = session.get("q_index", 0)
        current_question = questions[q_index] if questions and q_index < len(questions) else ""
        correctness_result = evaluate_answer_for_question(current_question, transcript)
        overall = int(correctness_result.get("correctness", 0))

        # Calculate grammar score (simple approximation based on sentence structure)
        sentences = [s.strip() for s in transcript.split('.') if s.strip()]
        grammar_score = min(100, 60 + len(sentences) * 5)  # More complete sentences = better grammar
        tone_score = min(100, 50 + min(100, int(smile_ratio * 100)) * 0.5)  # Based on confidence heuristic
        # Pace/confidence/structure are still tracked for feedback display
        target_wpm = 130
        pace_score = max(0, 100 - int(abs(target_wpm - wpm)))
        structure_score = 70 + (10 if any(p in lower for p in ["first", "second", "overall", "for example"]) else 0)
        confidence_score = min(100, 60 + int(40 * max(min(smile_ratio, 1), 0)))
        
        suggestions = [
            "Aim for 60-90s per answer.",
            "Reduce fillers by pausing.",
            "Use STAR: Situation, Task, Action, Result.",
        ]
        
        # Save to database if interview_id exists in session
        interview_id = session.get("interview_id")
        q_index = session.get("q_index", 0)
        question_ids = session.get("question_ids", [])
        
        if interview_id and question_ids and q_index < len(question_ids):
            db = get_db_session()
            try:
                question_id = question_ids[q_index]
                
                # Create response record
                new_response = Response(
                    interview_id=interview_id,
                    question_id=question_id,
                    transcript=transcript,
                    duration=round(duration_sec, 2),
                    filler_count=filler_count,
                    ai_score=overall
                )
                db.add(new_response)
                db.commit()
                db.refresh(new_response)
                
                # Create feedback record
                new_feedback = Feedback(
                    response_id=new_response.response_id,
                    grammar_score=grammar_score,
                    tone_score=tone_score,
                    pace_score=pace_score,
                    confidence_score=confidence_score,
                    structure_score=structure_score,
                    suggestions="\n".join(suggestions)
                )
                db.add(new_feedback)
                db.commit()
                
                # Track responses in session
                responses = session.get("responses", [])
                responses.append(new_response.response_id)
                session["responses"] = responses
                session.modified = True
                
            except Exception as e:
                db.rollback()
                print(f"Error saving response: {e}")
            finally:
                db.close()

        return jsonify({
            "overall": overall,
            "breakdown": {
                "wpm": round(wpm, 1),
                "word_count": word_count,
                "filler_count": filler_count,
                "smile_ratio": round(smile_ratio, 3),
                "duration_sec": round(duration_sec, 1),
                "pace_score": pace_score,
                "confidence_score": confidence_score,
                "structure_score": structure_score,
                "grammar_score": grammar_score,
                "tone_score": tone_score,
            },
            "suggestions": suggestions,
        })
    
    @app.post("/api/complete_interview")
    @login_required
    def complete_interview():
        """Mark the current interview as completed"""
        interview_id = session.get("interview_id")
        if not interview_id:
            return jsonify({'error': 'No active interview'}), 400
        
        db = get_db_session()
        try:
            interview = db.query(Interview).filter(
                Interview.interview_id == interview_id
            ).first()
            
            if not interview:
                return jsonify({'error': 'Interview not found'}), 404
            
            interview.end_time = datetime.utcnow()
            interview.status = 'completed'
            db.commit()
            
            # Clear interview session data
            session.pop('interview_id', None)
            session.pop('questions', None)
            session.pop('question_ids', None)
            session.pop('q_index', None)
            session.pop('responses', None)
            session.modified = True
            
            return jsonify({
                'success': True,
                'interview': interview.to_dict()
            }), 200
        except Exception as e:
            db.rollback()
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.get("/api/interview_history")
    @login_required
    def interview_history():
        """Get interview history for the logged-in user"""
        db = get_db_session()
        try:
            user_id = session['user_id']
            
            # Get all interviews for the user
            interviews = db.query(Interview).filter(
                Interview.user_id == user_id
            ).order_by(Interview.start_time.desc()).all()
            
            result = []
            for interview in interviews:
                # Get response count and average score
                responses = db.query(Response).filter(
                    Response.interview_id == interview.interview_id
                ).all()
                
                avg_score = None
                if responses:
                    scores = [r.ai_score for r in responses if r.ai_score is not None]
                    if scores:
                        avg_score = sum(float(s) for s in scores) / len(scores)
                
                interview_data = interview.to_dict()
                interview_data['response_count'] = len(responses)
                interview_data['average_score'] = round(avg_score, 2) if avg_score else None
                result.append(interview_data)
            
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.get("/api/interview_detail/<int:interview_id>")
    @login_required
    def interview_detail(interview_id: int):
        """Get detailed information about a specific interview"""
        db = get_db_session()
        try:
            user_id = session['user_id']
            
            # Get interview (ensure it belongs to the user)
            interview = db.query(Interview).filter(
                Interview.interview_id == interview_id,
                Interview.user_id == user_id
            ).first()
            
            if not interview:
                return jsonify({'error': 'Interview not found'}), 404
            
            # Get all responses with questions and feedback (ordered newest-last)
            responses = db.query(Response).filter(
                Response.interview_id == interview_id
            ).order_by(Response.response_id.asc()).all()
            
            # Keep the latest non-empty transcript per question_id to avoid duplicates/empties
            latest_by_qid = {}
            for response in responses:
                if not response.transcript or not response.transcript.strip():
                    continue
                latest_by_qid[response.question_id] = response

            responses_data = []
            for response in latest_by_qid.values():
                response_dict = response.to_dict()
                
                # Add question details
                if response.question:
                    response_dict['question'] = response.question.to_dict()
                
                # Add feedback details
                if response.feedback:
                    response_dict['feedback'] = response.feedback.to_dict()
                
                responses_data.append(response_dict)
            
            result = interview.to_dict()
            result['responses'] = responses_data
            
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()

    def get_whisper_model():
        if not WHISPER_AVAILABLE:
            return None
        if getattr(app, "whisper_model", None) is None:
            model_name = os.environ.get("WHISPER_MODEL", "base")
            app.whisper_model = whisper.load_model(model_name)  # type: ignore[attr-defined]
        return app.whisper_model  # type: ignore[attr-defined]

    @app.post("/api/transcribe")
    @login_required
    def api_transcribe():
        """Transcribe audio using Whisper (expects base64-encoded audio blob)."""
        if not WHISPER_AVAILABLE:
            return jsonify({"error": "whisper_not_available"}), 501

        data = request.get_json(silent=True) or {}
        audio_b64 = data.get("audio")
        if not audio_b64:
            return jsonify({"error": "missing_audio"}), 400

        try:
            # Support data URI
            if "," in audio_b64:
                audio_b64 = audio_b64.split(",", 1)[1]
            audio_bytes = base64.b64decode(audio_b64)
        except Exception:
            return jsonify({"error": "decode_failed"}), 400

        model = get_whisper_model()
        if model is None:
            return jsonify({"error": "whisper_not_loaded"}), 500

        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
                tmp.write(audio_bytes)
                tmp.flush()
                result = model.transcribe(tmp.name)
            text = (result.get("text") or "").strip()
            return jsonify({"transcript": text, "engine": "whisper"}), 200
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    
    @app.get("/api/dashboard_stats")
    @login_required
    def dashboard_stats():
        """Get dashboard statistics for the logged-in user"""
        db = get_db_session()
        try:
            user_id = session['user_id']
            print(f"\n=== Dashboard Stats Request ===")
            print(f"User ID: {user_id}")
            
            # Get total interviews
            total_interviews = db.query(Interview).filter(
                Interview.user_id == user_id,
                Interview.status == 'completed'
            ).count()
            print(f"Total completed interviews: {total_interviews}")
            
            # Get recent interviews (last 3)
            recent_interviews = db.query(Interview).filter(
                Interview.user_id == user_id,
                Interview.status == 'completed'
            ).order_by(Interview.end_time.desc()).limit(3).all()
            
            recent_list = []
            for interview in recent_interviews:
                # Calculate time ago
                if interview.end_time:
                    delta = datetime.utcnow() - interview.end_time
                    if delta.days == 0:
                        time_ago = "Today"
                    elif delta.days == 1:
                        time_ago = "Yesterday"
                    elif delta.days < 7:
                        time_ago = f"{delta.days} days ago"
                    elif delta.days < 30:
                        weeks = delta.days // 7
                        time_ago = f"{weeks} week{'s' if weeks > 1 else ''} ago"
                    else:
                        time_ago = interview.end_time.strftime("%b %d, %Y")
                else:
                    time_ago = "Unknown"
                
                recent_list.append({
                    'interview_id': interview.interview_id,
                    'job_role': interview.job_role,
                    'time_ago': time_ago,
                    'difficulty': interview.difficulty
                })
            
            # Calculate progress (based on completed interviews vs goal)
            # Assuming goal is 10 interviews per month
            goal = 10
            progress_percentage = min(100, int((total_interviews / goal) * 100))

            # Build suggestions from the most recent feedback entries
            suggestions: List[str] = []
            feedback_rows = db.query(Feedback).join(Response).join(Interview).filter(
                Interview.user_id == user_id,
                Interview.status == 'completed',
                Feedback.suggestions.isnot(None)
            ).order_by(Feedback.feedback_id.desc()).limit(20).all()

            for fb in feedback_rows:
                text = fb.suggestions or ""
                for line in text.splitlines():
                    cleaned = line.strip()
                    if not cleaned or cleaned in suggestions:
                        continue
                    suggestions.append(cleaned)
                    if len(suggestions) >= 4:
                        break
                if len(suggestions) >= 4:
                    break

            # If we still have fewer than 3 suggestions, derive guidance from aggregate scores
            if len(suggestions) < 3:
                all_responses = db.query(Response).join(Interview).filter(
                    Interview.user_id == user_id,
                    Interview.status == 'completed'
                ).all()

                pace_scores = [r.feedback.pace_score for r in all_responses if r.feedback and r.feedback.pace_score is not None]
                confidence_scores = [r.feedback.confidence_score for r in all_responses if r.feedback and r.feedback.confidence_score is not None]
                structure_scores = [r.feedback.structure_score for r in all_responses if r.feedback and r.feedback.structure_score is not None]
                filler_counts = [r.filler_count for r in all_responses if r.filler_count is not None]

                avg_pace = sum(pace_scores) / len(pace_scores) if pace_scores else 0
                avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0
                avg_structure = sum(structure_scores) / len(structure_scores) if structure_scores else 0
                avg_fillers = sum(filler_counts) / len(filler_counts) if filler_counts else 0

                if avg_pace and avg_pace < 70:
                    suggestions.append("Work on your speaking pace - aim for 120-150 words per minute.")
                if avg_confidence and avg_confidence < 70:
                    suggestions.append("Practice maintaining eye contact and smiling to boost confidence.")
                if avg_structure and avg_structure < 70:
                    suggestions.append("Use the STAR method (Situation, Task, Action, Result) to structure your answers.")
                if avg_fillers and avg_fillers > 3:
                    suggestions.append("Reduce filler words by pausing instead of saying 'um', 'uh', or 'like'.")

            if not suggestions:
                suggestions = [
                    "Focus on behavioral questions this week.",
                    "Try a timed test to improve response speed.",
                    "Record your next session for better feedback."
                ]
            
            result = {
                'total_interviews': total_interviews,
                'progress_percentage': progress_percentage,
                'recent_interviews': recent_list,
                'suggestions': suggestions[:4]  # Limit to 4 suggestions for the dashboard
            }
            print(f"Dashboard response: {result}")
            print("=== End Dashboard Stats ===")
            return jsonify(result), 200
        except Exception as e:
            print(f"Dashboard error: {str(e)}")
            import traceback
            traceback.print_exc()
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.get("/api/profile")
    @login_required
    def get_profile():
        """Get user profile information"""
        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session['user_id']).first()
            if not user:
                return jsonify({'error': 'User not found'}), 404
            
            # Get statistics
            total_interviews = db.query(Interview).filter(
                Interview.user_id == user.user_id,
                Interview.status == 'completed'
            ).count()
            
            # Get average score
            responses = db.query(Response).join(Interview).filter(
                Interview.user_id == user.user_id,
                Interview.status == 'completed'
            ).all()
            
            avg_score = None
            if responses:
                scores = [float(r.ai_score) for r in responses if r.ai_score is not None]
                if scores:
                    avg_score = round(sum(scores) / len(scores), 2)
            
            profile_data = user.to_dict()
            profile_data['stats'] = {
                'total_interviews': total_interviews,
                'average_score': avg_score,
                'total_responses': len(responses)
            }
            
            return jsonify(profile_data), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()
    
    @app.put("/api/profile")
    @login_required
    def update_profile():
        """Update user profile information"""
        db = get_db_session()
        try:
            data = request.get_json(silent=True) or {}
            user = db.query(User).filter(User.user_id == session['user_id']).first()
            
            if not user:
                return jsonify({'error': 'User not found'}), 404
            
            # Update allowed fields
            if 'name' in data:
                user.name = data['name'].strip()
            if 'university' in data:
                user.university = data['university'].strip() or None
            if 'qualification' in data:
                user.qualification = data['qualification'].strip() or None
            if 'experience' in data:
                user.experience = data['experience'].strip() or None
            
            db.commit()
            db.refresh(user)
            
            # Update session
            session['user_name'] = user.name
            session.modified = True
            
            return jsonify({
                'success': True,
                'user': user.to_dict()
            }), 200
        except Exception as e:
            db.rollback()
            return jsonify({'error': str(e)}), 500
        finally:
            db.close()

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
