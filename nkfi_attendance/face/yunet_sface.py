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
# Overlap above which two detections are the same face (as OpenCV's FaceDetectorYN).
NMS_OVERLAP = 0.3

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
        detections = self._detect(image)
        if not detections:
            return FaceObservation.no_face(self.model_version)
        box, landmarks, score = max(detections, key=lambda d: d[0][2] * d[0][3])
        aligned = _align(image, landmarks)
        vector = self._embed(aligned)
        return FaceObservation(
            found=True,
            model_version=self.model_version,
            box=box,
            score=score,
            faces=len(detections),
            sharpness=_sharpness(aligned),
            landmarks=tuple((float(x), float(y)) for x, y in landmarks),
            yaw=_yaw(landmarks),
            vector=tuple(float(v) for v in vector),
        )

    def _detect(self, image: Image.Image) -> list[Detection]:
        """Every face YuNet is confident about, in the image's own pixels."""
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
        candidates: list[Detection] = []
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
                kps = outputs[f"kps_{stride}"][0, i].reshape(5, 2)
                candidates.append(
                    (
                        ((cx - w / 2) / scale, (cy - h / 2) / scale, w / scale, h / scale),
                        (kps + np.array([col, row])) * stride / scale,
                        float(scores[i]),
                    )
                )
        return _suppress_overlaps(candidates)

    def _embed(self, aligned: Image.Image) -> np.ndarray:
        """SFace's 128-number vector for an aligned face, scaled to length 1."""
        blob = np.asarray(aligned, dtype=np.float32).transpose(2, 0, 1)[np.newaxis]  # RGB
        vector = np.asarray(self._sface.run(None, {"data": np.ascontiguousarray(blob)})[0])[0]
        return vector / (np.linalg.norm(vector) or 1.0)


Box = tuple[float, float, float, float]
Detection = tuple[Box, np.ndarray, float]  # box, 5 landmarks, score


def _suppress_overlaps(candidates: list[Detection]) -> list[Detection]:
    """One detection per face: the most confident of each overlapping group."""
    kept: list[Detection] = []
    for candidate in sorted(candidates, key=lambda d: d[2], reverse=True):
        if all(_overlap(candidate[0], k[0]) <= NMS_OVERLAP for k in kept):
            kept.append(candidate)
    return kept


def _overlap(a: Box, b: Box) -> float:
    """Intersection over union of two boxes."""
    w = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    union = a[2] * a[3] + b[2] * b[3] - w * h
    return w * h / union if union else 0.0


def _align(image: Image.Image, landmarks: np.ndarray) -> Image.Image:
    """The face warped onto SFace's 112 x 112 template, as OpenCV's alignCrop does."""
    to_template = _similarity_transform(landmarks, SFACE_LANDMARKS)
    back = np.linalg.inv(np.vstack([to_template, [0.0, 0.0, 1.0]]))[:2]
    return image.transform(
        (112, 112),
        Image.Transform.AFFINE,
        tuple(float(v) for v in back.flatten()),
        resample=Image.Resampling.BILINEAR,
    )


def _sharpness(aligned: Image.Image) -> float:
    """Variance of the aligned face's Laplacian. Measured on 640-pixel portraits: about 700
    to 1,800 when sharp, about 45 to 50 after a 4-pixel blur, about 10 after an 8-pixel blur."""
    g = np.asarray(aligned.convert("L"), dtype=np.float32)
    laplacian = g[1:-1, :-2] + g[1:-1, 2:] + g[:-2, 1:-1] + g[2:, 1:-1] - 4 * g[1:-1, 1:-1]
    return float(laplacian.var())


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
    eyes = left_eye - right_eye
    eye_gap = float(np.linalg.norm(eyes)) or 1.0
    # Along the line through the eyes, not the frame's x axis, so a tilted head or photo
    # doesn't read as turned.
    offset = float(np.dot(nose - (right_eye + left_eye) / 2, eyes)) / eye_gap**2
    return math.degrees(math.asin(max(-1.0, min(1.0, 2 * offset))))
