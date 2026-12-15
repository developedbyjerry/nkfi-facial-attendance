"""Measure YuNet + SFace (ADR-0002) on this laptop: timing and accuracy, for issue #4.

A developer script, run on the Core i3 Capture Device itself. It reads face photos from a
local folder that is never committed, one folder per consenting volunteer:

    test_images/<person>/<any>.jpg         photos for matching; "dim" in a file name marks dim light
    test_images/<person>/turn/<n>.jpg      optional: one head turn filmed as frames, in order

and prints a Markdown report to paste on issue #4. People appear as Person A, B, ... so no
volunteer's name reaches the public issue.

    python scripts/measure_face_model.py [test_images] [--pool 50]
"""

from __future__ import annotations

import argparse
import ctypes
import os
import platform
import random
import statistics
import string
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nkfi_attendance.face.engine import FaceObservation  # noqa: E402
from nkfi_attendance.face.liveness import LivenessChecks, LivenessRules  # noqa: E402
from nkfi_attendance.face.matcher import MatchRules, confident_match  # noqa: E402
from nkfi_attendance.face.vectors import similarity  # noqa: E402
from nkfi_attendance.face.yunet_sface import YuNetSFace, models_present  # noqa: E402

BUDGET_SECONDS = 2.0  # per Student at the camera, from the spec
TURN_FRAMES = 10  # frames a head turn takes when no filmed turn is given


@dataclass(frozen=True)
class Photo:
    person: str
    dim: bool
    face: FaceObservation


@dataclass
class Report:
    machine: str
    frame_seconds: list[float] = field(default_factory=list)
    match_seconds: list[float] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)  # photos with no single face
    turns: list[tuple[str, bool, int]] = field(default_factory=list)  # person, passed, frames
    pool: int = 50

    def scores(self, same_person: bool, dim: bool | None = None) -> list[float]:
        """Similarity of every pair of photos of the same person, or of different people.
        `dim` True keeps pairs with a dim photo in them, False pairs with none."""
        return [
            similarity(a.face.vector, b.face.vector)
            for a, b in combinations(self.photos, 2)
            if (a.person == b.person) == same_person and dim in (None, a.dim or b.dim)
        ]


def machine_description() -> str:
    memory = ""
    if sys.platform == "win32":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [  # noqa: RUF012 - ctypes layout
                ("length", ctypes.c_ulong),
                ("load", ctypes.c_ulong),
                ("total", ctypes.c_ulonglong),
                ("available", ctypes.c_ulonglong),
                ("total_page", ctypes.c_ulonglong),
                ("available_page", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("available_virtual", ctypes.c_ulonglong),
                ("extended", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            memory = f", {status.total / 2**30:.0f} GB RAM"
    return f"{platform.processor() or platform.machine()}, {os.cpu_count()} threads{memory}"


def measure(photos_dir: Path, engine: YuNetSFace, pool: int = 50) -> Report:
    report = Report(machine_description(), pool=pool)
    people = sorted(p for p in photos_dir.iterdir() if p.is_dir())
    for person in people:
        for path in sorted(person.glob("*.jpg")):
            started = time.perf_counter()
            face = engine.observe(path.read_bytes())
            report.frame_seconds.append(time.perf_counter() - started)
            if face.found and face.faces == 1:
                report.photos.append(Photo(person.name, "dim" in path.stem.lower(), face))
            else:
                report.missed.append(person.name)
        turn = sorted((person / "turn").glob("*.jpg"))
        if turn:
            report.turns.append((person.name, _passes_liveness(engine, turn), len(turn)))
    _time_matching(report, pool)
    return report


def _passes_liveness(engine: YuNetSFace, frames: list[Path]) -> bool:
    """Feed a filmed head turn to the Liveness Check, a tenth of a second apart."""
    checks = LivenessChecks(LivenessRules())
    now = datetime(2027, 1, 11, 8, tzinfo=UTC)
    for path in frames:
        face = engine.observe(path.read_bytes())
        if face.found and face.faces > 1:
            checks.forget(1)  # as scanning does
        elif face.found and checks.observe(1, face, now).passed:
            return True
        now += timedelta(seconds=0.1)
    return False


def _time_matching(report: Report, pool: int) -> None:
    """Match each photo against a Course of `pool` Students: the volunteers, and made-up
    Students to fill the rest, three vectors each like a real Face Enrollment."""
    if not report.photos:
        return
    version = report.photos[0].face.model_version
    rng = random.Random(4)  # noqa: S311 - made-up Students, not secrets
    candidates: dict[int, list[tuple[str, tuple[float, ...]]]] = {}
    for n, person in enumerate(sorted({p.person for p in report.photos})):
        candidates[n] = [(version, p.face.vector) for p in report.photos if p.person == person][:3]
    dims = len(report.photos[0].face.vector)
    while len(candidates) < pool:
        candidates[len(candidates)] = [
            (version, tuple(rng.gauss(0, 1) for _ in range(dims))) for _ in range(3)
        ]
    for photo in report.photos:
        started = time.perf_counter()
        confident_match(photo.face, candidates, MatchRules())
        report.match_seconds.append(time.perf_counter() - started)


def _ms(seconds: list[float]) -> str:
    if not seconds:
        return "n/a"
    ordered = sorted(seconds)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    return f"{statistics.median(ordered) * 1000:.0f} ms median, {p95 * 1000:.0f} ms p95"


def _range(scores: list[float]) -> str:
    return f"{min(scores):.3f} to {max(scores):.3f} ({len(scores)} pairs)" if scores else "n/a"


def format_report(report: Report) -> str:
    names = sorted({p.person for p in report.photos} | set(report.missed))
    alias = {name: f"Person {string.ascii_uppercase[i % 26]}" for i, name in enumerate(names)}
    frame = statistics.median(report.frame_seconds) if report.frame_seconds else 0.0
    match = statistics.median(report.match_seconds) if report.match_seconds else 0.0
    per_student = TURN_FRAMES * frame + match
    threshold = MatchRules().confident_similarity
    genuine, impostor = report.scores(same_person=True), report.scores(same_person=False)
    false_rejects = sum(s < threshold for s in genuine)
    false_accepts = sum(s >= threshold for s in impostor)

    lines = [
        "## Face model timing and accuracy (#4)",
        "",
        f"**Machine:** {report.machine}",
        f"**Photos:** {len(report.photos)} usable from {len(names)} people;"
        f" {len(report.missed)} without exactly one face.",
        "",
        "### Timing",
        "",
        f"- One frame (detection, landmarks and face vector): {_ms(report.frame_seconds)}",
        f"- Matching one face against {report.pool} Students: {_ms(report.match_seconds)}",
        f"- Per Student (a {TURN_FRAMES}-frame head turn, then matching):"
        f" about {per_student:.2f} s against the {BUDGET_SECONDS:.0f} s budget:"
        f" **{'within' if per_student <= BUDGET_SECONDS else 'OVER'}**",
        "",
        "### Accuracy",
        "",
        f"- Same person: {_range(genuine)}",
        f"- Different people: {_range(impostor)}",
        f"- At today's confident threshold {threshold:.3f}: {false_rejects} same-person pairs"
        f" missed, {false_accepts} different-person pairs matched",
    ]
    for label, dim in (("Dim light", True), ("Normal light", False)):
        same, different = report.scores(True, dim), report.scores(False, dim)
        lines.append(f"- {label}: same person {_range(same)}; different people {_range(different)}")
    if genuine and impostor:
        lowest_genuine, highest_impostor = min(genuine), max(impostor)
        if lowest_genuine > highest_impostor:
            proposal = (
                f"confident at {(lowest_genuine + highest_impostor) / 2:.3f};"
                f" borderline from {highest_impostor:.3f} to that"
            )
        else:
            proposal = (
                f"the two overlap ({lowest_genuine:.3f} < {highest_impostor:.3f}): confident"
                f" above {highest_impostor:.3f}, borderline from {lowest_genuine:.3f}"
            )
        lines.append(f"- **Proposed starting thresholds:** {proposal}")
    if report.turns:
        lines += ["", "### Liveness Check on filmed head turns", ""]
        lines += [
            f"- {alias.get(person, person)}: {'passed' if passed else 'did not pass'}"
            f" ({frames} frames)"
            for person, passed, frames in report.turns
        ]
    lines += ["", "No face photo is committed to the repo; they stay in test_images/."]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("photos", nargs="?", type=Path, default=Path("test_images"))
    parser.add_argument("--pool", type=int, default=50, help="Students on the Course")
    args = parser.parse_args()
    if not models_present():
        sys.exit("Face models missing: run python scripts/fetch_models.py first.")
    if not args.photos.is_dir():
        sys.exit(f"No photo folder at {args.photos}: one folder of photos per volunteer.")
    print(format_report(measure(args.photos, YuNetSFace(), args.pool)))


if __name__ == "__main__":
    main()
