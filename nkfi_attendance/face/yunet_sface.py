"""The real Face Engine: OpenCV Zoo's YuNet detector and SFace recogniser through onnxruntime.

The decoding and the face alignment follow OpenCV's own FaceDetectorYN and FaceRecognizerSF,
so the vectors match what OpenCV would produce from the same models (ADR-0002).
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError

from nkfi_attendance.face.engine import FaceObservation

MODELS_DIR = Path(__file__).resolve().parent / "models"
YUNET = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE = MODELS_DIR / "face_recognition_sface_2021dec.onnx"
MODEL_VERSION = "yunet-2023mar+sface-2021dec"

# OpenCV's published cosine threshold for SFace: at or above it, two vectors are one person.
SAME_PERSON_SIMILARITY = 0.363

DETECTOR_SIZE = 640
MIN_SCORE = 0.9
STRIDES = (8, 16, 32)
# Where SFace expects the 5 landmarks in its 112 x 112 input (OpenCV's alignCrop).
SFACE_LANDMARKS = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float64,
)


def models_present() -> bool:
    return YUNET.is_file() and SFACE.is_file()


def _session(path: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.log_severity_level = 3  # the YuNet export warns about constant inputs; harmless
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


class YuNetSFace:
    model_version = MODEL_VERSION

    def __init__(self) -> None:
        self._yunet = _session(YUNET)
        self._sface = _session(SFACE)

    def observe(self, frame: bytes) -> FaceObservation:
        try:
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(frame))).convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError):
            return FaceObservation.no_face(self.model_version)
        face = self._detect(image)
        if face is None:
            return FaceObservation.no_face(self.model_version)
        box, landmarks, score = face
        vector = self._embed(image, landmarks)
        return FaceObservation(
            found=True,
            model_version=self.model_version,
            box=box,
            score=score,
            landmarks=tuple((float(x), float(y)) for x, y in landmarks),
            yaw=_yaw(landmarks),
            vector=tuple(float(v) for v in vector),
        )

    def _detect(
        self, image: Image.Image
    ) -> tuple[tuple[float, float, float, float], np.ndarray, float] | None:
        """The largest face YuNet is confident about, in the image's own pixels."""
        scale = DETECTOR_SIZE / max(image.size)
        resized = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
            Image.Resampling.BILINEAR,
        )
        canvas = np.zeros((DETECTOR_SIZE, DETECTOR_SIZE, 3), dtype=np.float32)
        canvas[: resized.height, : resized.width] = np.asarray(resized, dtype=np.float32)
        blob = canvas[:, :, ::-1].transpose(2, 0, 1)[np.newaxis]  # RGB to BGR, NCHW
        outputs = {
            o.name: np.asarray(v)
            for o, v in zip(
                self._yunet.get_outputs(),
                self._yunet.run(None, {"input": np.ascontiguousarray(blob)}),
                strict=True,
            )
        }
        best: tuple[float, np.ndarray, np.ndarray, float] | None = None
        for stride in STRIDES:
            cols = DETECTOR_SIZE // stride
            cls = np.clip(outputs[f"cls_{stride}"][0, :, 0], 0, 1)
            obj = np.clip(outputs[f"obj_{stride}"][0, :, 0], 0, 1)
            scores = np.sqrt(cls * obj)
            for i in np.flatnonzero(scores >= MIN_SCORE):
                row, col = divmod(int(i), cols)
                dx, dy, dw, dh = outputs[f"bbox_{stride}"][0, i]
                w, h = math.exp(dw) * stride, math.exp(dh) * stride
                cx, cy = (col + dx) * stride, (row + dy) * stride
                box = np.array([cx - w / 2, cy - h / 2, w, h])
                kps = outputs[f"kps_{stride}"][0, i].reshape(5, 2)
                landmarks = (kps + np.array([col, row])) * stride
                if best is None or w * h > best[0]:
                    best = (w * h, box, landmarks, float(scores[i]))
        if best is None:
            return None
        _, box, landmarks, score = best
        x, y, w, h = (float(v) / scale for v in box)
        return (x, y, w, h), landmarks / scale, score

    def _embed(self, image: Image.Image, landmarks: np.ndarray) -> np.ndarray:
        """Align the face to SFace's 112 x 112 template, then take its 128-number vector."""
        to_template = _similarity_transform(landmarks, SFACE_LANDMARKS)
        back = np.linalg.inv(np.vstack([to_template, [0.0, 0.0, 1.0]]))[:2]
        aligned = image.transform(
            (112, 112),
            Image.Transform.AFFINE,
            tuple(float(v) for v in back.flatten()),
            resample=Image.Resampling.BILINEAR,
        )
        blob = np.asarray(aligned, dtype=np.float32).transpose(2, 0, 1)[np.newaxis]  # RGB
        vector = np.asarray(self._sface.run(None, {"data": np.ascontiguousarray(blob)})[0])[0]
        return vector / (np.linalg.norm(vector) or 1.0)


def _similarity_transform(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """The 2 x 3 rotation, uniform scale and shift that best maps src points onto dst
    (Umeyama's method, as OpenCV's estimateAffinePartial2D settles on for clean landmarks)."""
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    src_c, dst_c = src - src_mean, dst - dst_mean
    u, s, vt = np.linalg.svd(dst_c.T @ src_c / len(src))
    d = np.eye(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        d[1, 1] = -1
    rotation = u @ d @ vt
    scale = (s * np.diag(d)).sum() / src_c.var(axis=0).sum()
    shift = dst_mean - scale * rotation @ src_mean
    return np.hstack([scale * rotation, shift[:, np.newaxis]])


def _yaw(landmarks: np.ndarray) -> float:
    """A rough head yaw in degrees from where the nose sits between the eyes: 0 facing the
    camera, negative turned to the Student's right. Good enough to see a head turn; the
    Liveness Check tunes its thresholds on real frames."""
    right_eye, left_eye, nose = landmarks[0], landmarks[1], landmarks[2]
    eye_gap = float(np.linalg.norm(left_eye - right_eye)) or 1.0
    offset = (nose[0] - (right_eye[0] + left_eye[0]) / 2) / eye_gap
    return math.degrees(math.asin(max(-1.0, min(1.0, 2 * offset))))
