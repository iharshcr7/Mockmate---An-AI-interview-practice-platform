from __future__ import annotations

import base64
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

try:
    from deepface import DeepFace
    DEEPFACE_AVAILABLE = True
except Exception:
    DeepFace = None  # type: ignore[assignment]
    DEEPFACE_AVAILABLE = False


CASCADE = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"))


def decode_data_uri_image(data_uri: str) -> Optional[np.ndarray]:
    if not data_uri or "," not in data_uri:
        return None
    try:
        payload = data_uri.split(",", 1)[1]
        raw = base64.b64decode(payload)
        arr = np.frombuffer(raw, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


def extract_face(image: np.ndarray) -> Optional[np.ndarray]:
    if image is None or image.size == 0:
        return None
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    faces = CASCADE.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(80, 80))
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda item: item[2] * item[3])
    pad_w = int(w * 0.15)
    pad_h = int(h * 0.15)
    x0 = max(0, x - pad_w)
    y0 = max(0, y - pad_h)
    x1 = min(image.shape[1], x + w + pad_w)
    y1 = min(image.shape[0], y + h + pad_h)
    face = gray[y0:y1, x0:x1]
    if face.size == 0:
        return None
    face = cv2.resize(face, (128, 128))
    return cv2.equalizeHist(face)


def get_face_analyzer():
    return "deepface" if DEEPFACE_AVAILABLE else None


def extract_face_embedding(image: np.ndarray) -> Optional[np.ndarray]:
    if not DEEPFACE_AVAILABLE:
        return None
    rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    try:
        results = DeepFace.represent(
            img_path=rgb_image,
            model_name="Facenet512",
            detector_backend="opencv",
            enforce_detection=True,
        )
    except Exception:
        return None
    if not results:
        return None
    if isinstance(results, list):
        candidate = max(
            results,
            key=lambda item: (item.get("facial_area", {}).get("w", 0) * item.get("facial_area", {}).get("h", 0)),
        )
    else:
        candidate = results
    embedding = candidate.get("embedding")
    if embedding is None:
        return None
    vector = np.asarray(embedding, dtype=np.float32)
    norm = np.linalg.norm(vector)
    if norm == 0:
        return None
    return vector / norm


def save_face_image(face: np.ndarray, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), face)


def load_face_image(path: str | Path) -> Optional[np.ndarray]:
    path = Path(path)
    if not path.exists():
        return None
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None
    if image.shape != (128, 128):
        image = cv2.resize(image, (128, 128))
    return cv2.equalizeHist(image)


def save_face_embedding(embedding: np.ndarray, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, embedding.astype(np.float32))


def load_face_embedding(path: str | Path) -> Optional[np.ndarray]:
    path = Path(path)
    if not path.exists():
        return None
    vector = np.load(path)
    if vector.ndim != 1:
        return None
    norm = np.linalg.norm(vector)
    if norm == 0:
        return None
    return vector.astype(np.float32) / norm


def compare_embeddings(registered_embedding: np.ndarray, live_embedding: np.ndarray) -> float:
    return float(np.dot(registered_embedding, live_embedding))


def compare_faces(registered_face: np.ndarray, live_face: np.ndarray) -> Tuple[float, dict]:
    registered = registered_face.astype(np.float32) / 255.0
    live = live_face.astype(np.float32) / 255.0

    mse = float(np.mean((registered - live) ** 2))
    mse_score = max(0.0, 1.0 - (mse / 0.18))

    corr = float(cv2.matchTemplate(registered, live, cv2.TM_CCOEFF_NORMED)[0][0])
    corr_score = max(0.0, min(1.0, (corr + 1.0) / 2.0))

    hist1 = cv2.calcHist([registered_face], [0], None, [32], [0, 256])
    hist2 = cv2.calcHist([live_face], [0], None, [32], [0, 256])
    cv2.normalize(hist1, hist1)
    cv2.normalize(hist2, hist2)
    hist_corr = float(cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL))
    hist_score = max(0.0, min(1.0, (hist_corr + 1.0) / 2.0))

    score = (0.45 * corr_score) + (0.35 * hist_score) + (0.20 * mse_score)
    return score, {
        "mse_score": round(mse_score, 4),
        "corr_score": round(corr_score, 4),
        "hist_score": round(hist_score, 4),
    }
