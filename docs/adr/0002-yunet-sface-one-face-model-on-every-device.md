# YuNet + SFace: one face model on every device

Face vectors from different models can't be compared. If the PC and a later phone Capture Device used different models, every Student would have to redo Face Enrollment. We use one pair of ONNX models on every device: OpenCV Zoo's **YuNet** detector (MIT licence), whose 5 landmarks also drive the head-turn Liveness Check, and its **SFace** recogniser (Apache-2.0 licence, 128D vectors). Both can ship inside the public, MIT-licensed release, are light enough for a Core i3, and run with onnxruntime on the PC and onnxruntime-web or mobile on phones later. Every stored face vector records the model version that produced it. All model access goes through a single Face Engine boundary, so the model can be swapped without changing the rest of the app.

## Considered Options

- **InsightFace ArcFace (e.g. buffalo_l).** Likely the most accurate on darker skin, but its weights are licensed for non-commercial research only. Changing this repo's licence doesn't help, because the restriction is on how the model is used. NKFI has asked InsightFace for a licence. If YuNet + SFace fails the pilot gate and a licence is granted, we switch, and the stored model version drives a planned re-enrollment.
- **DeepFace, as the original intent named.** Rejected: it's a Python wrapper over many backends, and its vectors can't be reproduced on a phone.
- **face-api.js (128D), as the phone prototype used.** Rejected: it's weaker on darker skin and in low light, and it's unmaintained.
- **Blink-based Liveness Check.** Rejected for v1: it needs a second landmark model (e.g. MediaPipe Face Mesh). A head turn works with YuNet's landmarks alone.
- **Averaging 3 snapshots into 1 vector.** Rejected: each snapshot's vector is kept and matching uses the nearest, which is more robust across lighting and angle.

## Consequences

SFace's accuracy on darker complexions in dim halls is less documented than ArcFace's. The pilot gate (zero wrong-person matches, at least 95% automatic recognition) is what decides whether it's good enough.
