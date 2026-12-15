# One ONNX face-recognition model on every device

Face vectors from different models can't be compared. If the PC and a later phone Capture Device used different models, every Student would have to redo Face Enrollment when phones arrive. We use a single ArcFace-family recognition model in ONNX format, with RetinaFace/SCRFD-style detection chosen for accuracy on darker complexions in low light. It runs with onnxruntime on the PC and can run with onnxruntime-web or mobile on phones. Every stored face vector records the model version that produced it, so a future model change can be detected and Students re-enrolled deliberately.

## Considered Options

- **DeepFace, as the intent named.** Rejected: it's a Python wrapper over many backends, and its vectors can't be reproduced on a phone.
- **face-api.js (128D), as the phone prototype used.** Rejected: it's weaker on darker skin and in low light, and it's unmaintained.
- **Averaging 3 snapshots into 1 vector.** Rejected: each snapshot's vector is kept and matching uses the nearest, which is more robust across lighting and angle.
