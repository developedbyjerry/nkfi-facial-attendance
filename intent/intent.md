# Intent: Offline-First Facial Attendance System for ND Programmes

**Author:** Project Lead (NKFI Computer Science Department ND Initiative)
**Status:** Approved for Design. Grilled and revised 2026-12-15.
**Vocabulary:** Capitalised terms are defined in [`GLOSSARY.md`](../GLOSSARY.md). Architectural decisions are in [`docs/adr/`](../docs/adr/).

## 1. Problem

Attendance is taken by hand across 5 National Diploma (ND) Departments: Computer Science, Electrical/Electronic, Welding/Fabrication, Automobile and General Studies. Classes are about 50 Students across ND I and ND II, roughly 500 Students in total. Paper attendance allows proxy attendance, sheets get lost, and checking the mandatory 75% Exam Eligibility rule at the end of the Semester is slow.

Power outages and unreliable internet (MTN/Airtel drops) are common in lecture halls and departmental offices. The system must therefore run fully offline on a laptop battery, recognise darker complexions accurately in dim halls, and produce attendance records that can be checked for alteration.

## 2. Proposed Outcome

A local-first desktop application with zero recurring software costs, delivered in two parts:

- **The Central PC.** One HP All-in-One 24-df1xxx (4G1L3EA#BH5) for the whole institution. It holds the master record: Students, Face Enrollments, Courses, Course Registrations, Lecturers, registered Capture Devices, Class Sessions and Attendance Marks. Each HOD uses it, behind their own HOD PIN, to manage their Department only.
- **Capture Devices.** Lecturers' laptops, Core i3 or better with 8 GB RAM, a webcam (or a USB-tethered Android camera through DroidCam or Iriun) and a USB ring light. Each is registered by an HOD, holds an encrypted, read-only copy of the faces of Students registered for that Lecturer's Courses, and runs Class Sessions fully offline.

Phones join later as another kind of Capture Device with the same handover. They are not in v1 ([ADR-0001](../docs/adr/0001-central-pc-is-master-capture-devices-hand-back-by-file.md)).

### What it does

1. **Semester setup (HOD, on the Central PC).** Define the Semester's dates and Courses, assign a Lecturer to each Course, and create Course Registrations. Registrations are pre-filled from Department and Level and can be edited, so carryover Students fit. The General Studies HOD registers Students from every Department onto General Studies Courses. HODs also create Lecturer profiles (each with a Lecturer PIN), register Capture Devices, and promote Students from ND I to ND II in bulk with individual exceptions.
2. **Face Enrollment (HOD, on the Central PC only).** Check the Student's school ID card against their Matric Number, record their consent, then capture 3 or more snapshots. Each snapshot's face vector is stored separately, together with the enrollment photo. More snapshots can be added later.
3. **Class Session (Lecturer, on a Capture Device).** The Lecturer opens a Class Session for a Course using their Lecturer PIN. Students come to the laptop one at a time. The browser UI captures the camera and sends frames to the app. Each Student passes a Liveness Check (a head turn) and is recognised continuously, with no button press.
   - A confident match is marked Present automatically.
   - A borderline or ambiguous match shows the enrolled photo for the Lecturer to confirm.
   - A Student already marked in this Class Session is not marked twice.
   - If recognition fails, the Lecturer can set a Manual Mark with a reason. It is always flagged in reports.
   - When the Lecturer closes the Class Session, every registered Student not marked Present is marked Absent. A closed Class Session can't be reopened on the Capture Device.
4. **Handover.** Each closed Class Session becomes a Session File, signed with that Capture Device's key. It reaches the Central PC by USB or WhatsApp Desktop. The Central PC rejects files with an invalid signature, treats a second import of the same file as a no-op, and flags suspicious timing (a clock that went backwards, or a future date) for the HOD instead of rejecting the file.
5. **Corrections and voiding (HOD, on the Central PC).** Every change to a closed Class Session is a Correction with a reason, kept in a history that appears on reports. An HOD can void a Class Session opened by mistake.
6. **Paper fallback.** If a Capture Device dies mid-lecture, the Lecturer finishes on a paper sheet. The HOD enters it as a Paper Class Session, in which every Present mark is a Manual Mark.
7. **Reports and Exam Eligibility.** Export Excel (`.xlsx`) and PDF attendance sheets per Class Session and per Semester. Each sheet is tagged with Course, date and Lecturer, and carries a Verification Code the HOD can check on the Central PC. The Central PC database is the record, and exports are copies of it. The Semester summary flags every Student whose Attendance Rate for a Course is below 75%. An Attendance Rate counts only non-void Class Sessions held after the Student's Course Registration.
8. **Backup.** The Central PC backs up to a USB drive automatically, every day, week, two weeks or 30 days as the HOD chooses, and makes up a backup missed while it was off as soon as it is back on ([ADR-0008](../docs/adr/0008-backups-are-encrypted-with-a-recovery-key-and-made-when-due.md)). An optional copy can go to Supabase (free tier), but face data is encrypted before it leaves the PC or is left out entirely.
9. **When a Student leaves.** When a Student graduates, withdraws or is expelled, their face data is deleted. Their attendance history is kept by Matric Number.

## 3. Affected Users and Systems

- **Users:** Lecturers, who run Class Sessions on Capture Devices. HODs, one per Department including General Studies, who manage their Department on the Central PC. About 500 ND I and ND II Students.
- **Hardware:** The Central PC as above. Capture Device laptops (Core i3 or better, 8 GB RAM) with a webcam or a USB-tethered Android camera, plus a USB ring light. A USB drive for backups.
- **Software:** A Python backend (FastAPI, SQLite, OpenCV, onnxruntime, Pandas/OpenPyXL, plus a PDF library) serving a vanilla JS/HTML5 UI on `localhost`. OpenCV Zoo's YuNet detector and SFace recogniser (ONNX, MIT and Apache-2.0 licences), used on every device behind a single Face Engine boundary ([ADR-0002](../docs/adr/0002-yunet-sface-one-face-model-on-every-device.md)). InsightFace ArcFace is the upgrade path if a licence is granted and the pilot needs it. Supabase is optional and for backup only.

## 4. Constraints

- **Offline-first.** Face Enrollment, recognition, the Liveness Check, duplicate prevention, Session File handover, Excel/PDF export and backup all work with Wi-Fi turned off. The app never downloads anything at runtime.
- **Accuracy and fairness.** Detection and recognition must be robust on darker skin tones in low-light classrooms. The match threshold is tuned on real enrollment data, not hard-coded.
- **Data protection (Nigeria Data Protection Act 2023).** Face data is sensitive personal data. Students consent at Face Enrollment. Face data on Capture Devices is encrypted and limited to the Students that Lecturer needs. It is never sent off the Central PC unencrypted, and it is deleted when a Student leaves.
- **No secrets in source code.** HOD PINs, Lecturer PINs and device keys are stored hashed or encrypted in the database, and HOD and Lecturer PINs can be changed.
- **Zero technical friction.** Each GitHub release is a self-contained zip with embedded Python, dependencies and ONNX models. Unzipping it and double-clicking `start_app.bat` is the whole install.

## 5. Success Criteria

- [ ] Double-clicking `start_app.bat` from an unzipped release opens the app on a Windows machine that has no Python installed and no internet.
- [ ] Face Enrollment of a Student (ID check aside, 3 snapshots) behind an HOD PIN takes under 10 seconds.
- [ ] On a Core i3 Capture Device, a Student is checked for liveness and recognised against a pool of 50 in about 2 seconds, so a class of 50 takes under 2 minutes.
- [ ] A Student can't be marked twice in one Class Session, and two Class Sessions of the same Course on one day are counted separately.
- [ ] A tampered Session File is rejected at import, and a re-imported one changes nothing.
- [ ] The Semester summary (Excel and PDF) flags every Student below 75% Attendance Rate per Course, and shows Manual Marks, Corrections, Paper Class Sessions and timing flags.
- [ ] Every exported sheet's Verification Code can be checked on the Central PC.
- [ ] An automated `pytest` suite, driving the app's API with a fake Face Engine and no live webcam, covers Face Enrollment, matching, duplicate prevention, Session File signing and import, the Attendance Rate rules and Excel/PDF generation.
- [ ] Tests against the real model read face photos from a local folder that is never committed (the repo is public), and skip when it's absent.
- [ ] **Pilot gate before rollout.** One consenting class in its real hall for about 2 weeks, with zero wrong-person matches and at least 95% of Students recognised without a Manual Mark.

## 6. Out of Scope for v1 (Known Limits)

- **Phone Capture Devices (the Android PWA).** Planned next, using the same ONNX model and Session File handover.
- **Automatic LAN sync between Capture Devices and the Central PC.** v1 uses file handover.
- **Exit scans.** A Student who scans in and then leaves is not caught automatically. Lecturers report it through an HOD Correction. To be revisited after the pilot.
- **Scanning a whole classroom at once.** v1 scans one Student at a time.
- **Late status.** Only the scan time is recorded.
- **Multiple institutions and HND programmes.**
