from __future__ import annotations

import base64
import os
import tempfile
from pathlib import Path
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
    import torch
    from fer.fer import FER
    from ultralytics import YOLO
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    print("Warning: ML libraries not installed. Video analysis features will be disabled.")

from database import get_db_session, init_db
from models import User, Interview, Question, Response, Feedback

try:
    from face_auth_utils import (
        compare_embeddings,
        compare_faces,
        decode_data_uri_image,
        extract_face,
        extract_face_embedding,
        load_face_embedding,
        load_face_image,
        save_face_embedding,
        save_face_image,
    )
    FACE_AUTH_AVAILABLE = True
except Exception:
    FACE_AUTH_AVAILABLE = False

try:
    from anti_spoof import AntiSpoofService
except Exception:
    AntiSpoofService = None  # type: ignore[misc,assignment]

try:
    # Local question bank loaded from CSV
    from question_bank import (
        QUESTION_BANK,
        evaluate_answer_for_question,
        get_random_questions,
        get_difficulty_for_question,
        get_question_object,
    )  # type: ignore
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
    def get_random_questions(count=5, difficulty="medium"):
        import random
        pool = list(QUESTION_BANK.get("Software Engineer", []))
        random.shuffle(pool)
        return pool[:count]
    def get_difficulty_for_question(question: str) -> str:
        return "medium"
    def get_question_object(question: str) -> Dict[str, Any]:
        return {
            "question": question,
            "category": "Software Engineering",
            "difficulty": "medium",
            "ideal_answer": "",
            "must_concepts": [],
        }

# Import new keyword-based evaluator
try:
    from question_evaluator import evaluate_answer_with_keywords
    KEYWORD_EVALUATOR_AVAILABLE = True
except Exception:
    KEYWORD_EVALUATOR_AVAILABLE = False
    def evaluate_answer_with_keywords(question: str, user_answer: str):
        return {"score": 0, "feedback": "Evaluator not available"}

# Import question loader for question.json
try:
    from question_loader import get_questions_by_role_and_difficulty, get_all_roles
    QUESTION_LOADER_AVAILABLE = True
except Exception:
    QUESTION_LOADER_AVAILABLE = False
    def get_questions_by_role_and_difficulty(role: str, difficulty: str, count: int = 5):
        return []
    def get_all_roles():
        return ["Software Engineer"]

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


def get_face_image_path(user_id: int) -> Path:
    return Path("face_data") / f"user_{user_id}.jpg"


def get_face_embedding_path(user_id: int) -> Path:
    return Path("face_data") / f"user_{user_id}.npy"


def create_app() -> Flask:
    # Serve CSS directly from /styles
    app = Flask(__name__, static_folder="styles", static_url_path="/styles")
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-me")
    
    # Face verification configuration
    FACE_VERIFICATION_ENABLED = os.environ.get("FACE_VERIFICATION_ENABLED", "true").lower() == "true"
    FACE_TERMINATION_THRESHOLD = int(os.environ.get("FACE_TERMINATION_THRESHOLD", "10"))
    FACE_ALERT_THRESHOLD = int(os.environ.get("FACE_ALERT_THRESHOLD", "5"))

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
        anti_spoof_model_dir = os.environ.get("ANTI_SPOOF_MODEL_DIR", os.path.join("resources", "anti_spoof_models"))
        anti_spoof_detector_dir = os.environ.get("ANTI_SPOOF_DETECTOR_DIR", os.path.join("resources", "detection_model"))
        if AntiSpoofService is not None:
            try:
                app.anti_spoof = AntiSpoofService(  # type: ignore[attr-defined]
                    model_dir=anti_spoof_model_dir,
                    detector_dir=anti_spoof_detector_dir,
                    device_id=int(os.environ.get("ANTI_SPOOF_DEVICE_ID", "0")),
                )
                if getattr(app.anti_spoof, "enabled", False):
                    print(f"Anti-spoofing enabled using models in: {anti_spoof_model_dir}")
                else:
                    print(
                        "Anti-spoofing disabled: model files not found. "
                        f"Expected .pth files in '{anti_spoof_model_dir}' and detector files in '{anti_spoof_detector_dir}'."
                    )
            except Exception as e:
                print(f"Anti-spoof init warning: {e}")
                app.anti_spoof = None  # type: ignore[attr-defined]
        else:
            app.anti_spoof = None  # type: ignore[attr-defined]
    else:
        app.yolo = None  # type: ignore[attr-defined]
        app.fer = None  # type: ignore[attr-defined]
        app.anti_spoof = None  # type: ignore[attr-defined]

    # Whisper model cache (lazy load on first use)
    app.whisper_model = None  # type: ignore[attr-defined]
    app.registered_face_cache = {}  # type: ignore[attr-defined]

    def is_face_verified(user: User) -> bool:
        if not user.face_image_path:
            return True
        return session.get("face_verified_user_id") == user.user_id

    def get_registered_face_for_user(user: User):
        if not FACE_AUTH_AVAILABLE or not user.face_image_path:
            return None
        cache = getattr(app, "registered_face_cache", {})
        cache_key = f"{user.user_id}:{user.face_image_path}"
        if cache_key in cache:
            return cache[cache_key]
        registered_face = load_face_image(user.face_image_path)
        if registered_face is not None:
            cache[cache_key] = registered_face
            app.registered_face_cache = cache  # type: ignore[attr-defined]
        return registered_face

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

    @app.route("/face-register")
    @login_required
    def face_register_page():
        return render_template("face_register.html")

    @app.route("/face-auth")
    @login_required
    def face_auth_page():
        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session["user_id"]).first()
            if not user:
                return redirect(url_for("login"))
            if not user.face_image_path:
                return redirect(url_for("dashboard"))
            return render_template("face_auth.html")
        finally:
            db.close()
    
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
            session['face_verified_user_id'] = new_user.user_id
            session.modified = True
            
            return jsonify({
                'success': True,
                'user': new_user.to_dict(),
                'next_url': url_for('face_register_page')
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
            session.pop('face_verified_user_id', None)
            session.modified = True
            
            return jsonify({
                'success': True,
                'user': user.to_dict(),
                'next_url': url_for('face_auth_page') if user.face_image_path else url_for('dashboard')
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

    @app.post("/api/face/register")
    @login_required
    def register_face():
        if not FACE_AUTH_AVAILABLE:
            return jsonify({"error": "face_auth_unavailable"}), 501
        payload = request.get_json(silent=True) or {}
        data_uri = payload.get("image")
        image = decode_data_uri_image(data_uri or "")
        if image is None:
            return jsonify({"error": "bad_image"}), 400

        face = extract_face(image)
        if face is None:
            return jsonify({"error": "face_not_found"}), 400
        try:
            embedding = extract_face_embedding(image)
        except Exception:
            embedding = None

        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session["user_id"]).first()
            if not user:
                return jsonify({"error": "user_not_found"}), 404

            face_path = get_face_image_path(user.user_id)
            save_face_image(face, face_path)
            if embedding is not None:
                save_face_embedding(embedding, get_face_embedding_path(user.user_id))
            user.face_image_path = str(face_path).replace("\\", "/")
            user.face_registered_at = datetime.utcnow()
            db.commit()

            session["face_verified_user_id"] = user.user_id
            session.modified = True
            return jsonify({"success": True, "next_url": url_for("dashboard")}), 200
        except Exception as e:
            db.rollback()
            return jsonify({"error": str(e)}), 500
        finally:
            db.close()

    @app.post("/api/face/skip")
    @login_required
    def skip_face_registration():
        session["face_verified_user_id"] = session["user_id"]
        session.modified = True
        return jsonify({"success": True, "next_url": url_for("dashboard")}), 200

    @app.post("/api/face/verify")
    @login_required
    def verify_face():
        if not FACE_AUTH_AVAILABLE:
            return jsonify({"error": "face_auth_unavailable"}), 501
        payload = request.get_json(silent=True) or {}
        data_uri = payload.get("image")
        image = decode_data_uri_image(data_uri or "")
        if image is None:
            return jsonify({"error": "bad_image"}), 400

        live_face = extract_face(image)
        if live_face is None:
            return jsonify({"error": "face_not_found"}), 400
        try:
            live_embedding = extract_face_embedding(image)
        except Exception:
            live_embedding = None

        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session["user_id"]).first()
            if not user:
                return jsonify({"error": "user_not_found"}), 404
            if not user.face_image_path:
                session["face_verified_user_id"] = user.user_id
                return jsonify({"success": True, "score": 1.0, "next_url": url_for("dashboard")}), 200

            registered_face = load_face_image(user.face_image_path)
            if registered_face is None:
                return jsonify({"error": "registered_face_missing"}), 400

            embedding_path = get_face_embedding_path(user.user_id)
            registered_embedding = load_face_embedding(embedding_path)

            if registered_embedding is not None and live_embedding is not None:
                similarity = compare_embeddings(registered_embedding, live_embedding)
                score = max(0.0, min(1.0, (similarity + 1.0) / 2.0))
                metrics = {"engine": "deepface", "cosine_similarity": round(similarity, 4)}
                matched = similarity >= 0.38
            else:
                score, fallback_metrics = compare_faces(registered_face, live_face)
                metrics = {"engine": "opencv_fallback", **fallback_metrics}
                matched = score >= 0.62
            if matched:
                session["face_verified_user_id"] = user.user_id
                session.modified = True

            return jsonify({
                "success": matched,
                "score": round(score, 4),
                "metrics": metrics,
                "next_url": url_for("dashboard") if matched else None,
                "error": None if matched else "face_mismatch",
            }), 200
        finally:
            db.close()

    @app.route("/home")
    @login_required
    def dashboard():
        db = get_db_session()
        try:
            user = db.query(User).filter(User.user_id == session['user_id']).first()
            if not user:
                session.clear()
                return redirect(url_for("login"))
            if not is_face_verified(user):
                return redirect(url_for("face_auth_page"))
            return render_template("home.html")
        finally:
            db.close()
    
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
            # Try to get questions from question.json first
            selected = []
            if QUESTION_LOADER_AVAILABLE:
                selected = get_questions_by_role_and_difficulty(role, difficulty, requested_count)
            
            # Fallback to CSV-based questions if question.json doesn't have enough
            if not selected or len(selected) < requested_count:
                if role == "Software Engineer":
                    csv_questions = get_random_questions(count=requested_count, difficulty=difficulty)
                    # Add CSV questions that aren't already in selected
                    for q in csv_questions:
                        if q not in selected:
                            selected.append(q)
                            if len(selected) >= requested_count:
                                break
                else:
                    # For non-SE roles, fall back to QUESTION_BANK
                    import random as _rand
                    pool = list(QUESTION_BANK.get(role) or next(iter(QUESTION_BANK.values())))
                    _rand.shuffle(pool)
                    for q in pool:
                        if q not in selected:
                            selected.append(q)
                            if len(selected) >= requested_count:
                                break

            # Ensure each question exists in the DB so we can track responses
            question_ids: List[int] = []
            for q_text in selected:
                existing = db.query(Question).filter(
                    Question.job_role == role,
                    Question.question_text == q_text
                ).first()
                if existing:
                    question_ids.append(existing.question_id)
                else:
                    q_diff = get_difficulty_for_question(q_text)
                    new_q = Question(
                        job_role=role,
                        question_text=q_text,
                        difficulty=q_diff,
                    )
                    db.add(new_q)
                    db.flush()
                    question_ids.append(new_q.question_id)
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
    @login_required
    def analyze_frame():
        if not ML_AVAILABLE:
            return jsonify({
                "error": "ml_not_available",
                "faces": 0,
                "happy": 0.0,
                "detections": [],
                "anti_spoof": {"enabled": False, "status": "disabled", "label": "unknown", "score": 0.0},
                "identity": {"enabled": False, "status": "disabled", "matched": None, "score": 0.0, "alert": False},
            }), 200
        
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
        primary_face_box = None
        if emotions:
            primary_face = max(
                emotions,
                key=lambda e: (e.get("box", [0, 0, 0, 0])[2] * e.get("box", [0, 0, 0, 0])[3]),
            )
            box = primary_face.get("box")
            if isinstance(box, list) and len(box) == 4:
                primary_face_box = [int(v) for v in box]
        
        # Debug output
        if emotions:
            print(f"Detected {faces} face(s), happy score: {happy:.3f}")
            for i, e in enumerate(emotions):
                emo = e.get("emotions", {})
                print(f"  Face {i+1}: happy={emo.get('happy', 0):.2f}, neutral={emo.get('neutral', 0):.2f}")

        anti_spoof_result = {"enabled": False, "status": "disabled", "label": "unknown", "score": 0.0}
        anti_spoof_service = getattr(app, "anti_spoof", None)
        if anti_spoof_service is not None:
            try:
                anti_spoof_result = anti_spoof_service.predict(img_small, faces=emotions)
            except Exception as e:
                print(f"Anti-spoof inference error: {e}")
                anti_spoof_result = {
                    "enabled": True,
                    "status": "error",
                    "label": "unknown",
                    "score": 0.0,
                    "reason": "inference_failed",
                }

        identity_result = {"enabled": False, "status": "disabled", "matched": None, "score": 0.0, "alert": False}
        if FACE_AUTH_AVAILABLE:
            db = get_db_session()
            try:
                user = db.query(User).filter(User.user_id == session["user_id"]).first()
                if user and user.face_image_path:
                    identity_result = {
                        "enabled": True,
                        "status": "pending",
                        "matched": None,
                        "score": 0.0,
                        "alert": False,
                    }
                    registered_face = get_registered_face_for_user(user)
                    live_face = extract_face(img_small)
                    if registered_face is None:
                        identity_result["status"] = "registered_face_missing"
                    elif live_face is None:
                        identity_result["status"] = "face_not_found"
                        session["identity_mismatch_streak"] = 0
                    else:
                        embedding_path = get_face_embedding_path(user.user_id)
                        registered_embedding = load_face_embedding(embedding_path)
                        try:
                            live_embedding = extract_face_embedding(img_small)
                        except Exception:
                            live_embedding = None
                        if registered_embedding is not None and live_embedding is not None:
                            similarity = compare_embeddings(registered_embedding, live_embedding)
                            identity_score = max(0.0, min(1.0, (similarity + 1.0) / 2.0))
                            identity_metrics = {"engine": "deepface", "cosine_similarity": round(similarity, 4)}
                            # Balanced threshold - not too strict, not too lenient
                            matched = similarity >= 0.35
                        else:
                            identity_score, fallback_metrics = compare_faces(registered_face, live_face)
                            identity_metrics = {"engine": "opencv_fallback", **fallback_metrics}
                            # Balanced threshold for fallback method
                            matched = identity_score >= 0.58
                        mismatch_streak = int(session.get("identity_mismatch_streak", 0))
                        if matched:
                            mismatch_streak = 0
                        else:
                            mismatch_streak += 1
                        session["identity_mismatch_streak"] = mismatch_streak
                        
                        # Use configurable thresholds
                        should_terminate = FACE_VERIFICATION_ENABLED and mismatch_streak >= FACE_TERMINATION_THRESHOLD
                        show_alert = mismatch_streak >= FACE_ALERT_THRESHOLD
                        
                        identity_result = {
                            "enabled": True,
                            "status": "ok",
                            "matched": matched,
                            "score": round(identity_score, 4),
                            "metrics": identity_metrics,
                            "alert": show_alert,
                            "terminate": should_terminate,
                            "mismatch_streak": mismatch_streak,
                        }
                elif user:
                    identity_result = {
                        "enabled": False,
                        "status": "not_registered",
                        "matched": None,
                        "score": 0.0,
                        "alert": False,
                    }
            finally:
                db.close()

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
            "anti_spoof": anti_spoof_result,
            "identity": identity_result,
            "primary_face_box": primary_face_box,
            "analysis_frame_size": [img_small.shape[1], img_small.shape[0]],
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

        # Hybrid technical answer evaluation using keyword matching from question.json
        questions: List[str] = session.get("questions", [])
        q_index = session.get("q_index", 0)
        current_question = questions[q_index] if questions and q_index < len(questions) else ""
        
        # Use new keyword-based evaluator if available
        if KEYWORD_EVALUATOR_AVAILABLE:
            keyword_result = evaluate_answer_with_keywords(current_question, transcript)
            overall = int(round(keyword_result.get("score", 0.0)))
            correctness_result = {
                "final_score": keyword_result.get("score", 0.0) / 10.0,  # Convert to 0-10 scale
                "feedback": keyword_result.get("feedback", ""),
                "missing_concepts": keyword_result.get("missing_keywords", []),
                "semantic_score": keyword_result.get("semantic_score", 0.0) / 10.0,
                "keyword_matches": keyword_result.get("keyword_matches", 0),
                "total_keywords": keyword_result.get("total_keywords", 0),
                "matched_keywords": keyword_result.get("matched_keywords", []),
            }
        else:
            # Fallback to old evaluation
            question_obj = get_question_object(current_question)
            correctness_result = evaluate_answer_for_question(question_obj, transcript)
            overall = int(round(float(correctness_result.get("final_score", 0.0)) * 10))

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
            str(correctness_result.get("feedback") or "Improve correctness and completeness."),
            "Aim for 60-90s per answer.",
            "Reduce fillers by pausing.",
        ]
        missing_concepts = correctness_result.get("missing_concepts") or correctness_result.get("missing_keywords") or []
        if missing_concepts:
            suggestions.append("Cover these missing concepts: " + ", ".join(missing_concepts[:3]) + ".")
        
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
                "semantic_score": correctness_result.get("semantic_score", 0.0),
                "concept_score": correctness_result.get("concept_score", 0.0),
                "penalty": correctness_result.get("penalty", 0.0),
                "final_score_10": correctness_result.get("final_score", 0.0),
                "missing_concepts": missing_concepts,
                "similarity_engine": correctness_result.get("similarity_engine", "keyword_based"),
                "keyword_matches": correctness_result.get("keyword_matches", 0),
                "total_keywords": correctness_result.get("total_keywords", 0),
                "matched_keywords": correctness_result.get("matched_keywords", []),
            },
            "suggestions": suggestions,
            "evaluation": correctness_result,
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

        suffix = ".webm"
        try:
            # Support data URI
            if "," in audio_b64:
                header, audio_b64 = audio_b64.split(",", 1)
                if "audio/wav" in header or "audio/wave" in header:
                    suffix = ".wav"
                elif "audio/mp3" in header or "audio/mpeg" in header:
                    suffix = ".mp3"
                elif "audio/ogg" in header:
                    suffix = ".ogg"
                elif "audio/webm" in header:
                    suffix = ".webm"
            audio_bytes = base64.b64decode(audio_b64)
        except Exception:
            return jsonify({"error": "decode_failed"}), 400

        model = get_whisper_model()
        if model is None:
            return jsonify({"error": "whisper_not_loaded"}), 500

        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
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
