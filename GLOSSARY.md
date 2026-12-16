# NKFI Facial Attendance

Offline-first facial attendance for the National Diploma (ND) programmes at NKFI. Lecturers take attendance at each **Class Session**, and HODs use the records to decide **Exam Eligibility**.

## Language

### Organisation

**Department**:
An academic unit that owns **Courses** and, except for **General Studies**, has its own **Students**. The departments are Computer Science, Electrical/Electronic, Welding/Fabrication, Automobile and General Studies.
_Avoid_: Faculty, programme

**General Studies**:
A service **Department** that has no **Students** of its own: its **Courses** are taught to every Department's Students, and its HOD sees them all. Other Departments can also teach a Course to another Department's Students (see **Course**), but only General Studies has none of its own.
_Avoid_: GNS department (as a student home)

**Level**:
A **Student**'s year of study, either ND I or ND II.
_Avoid_: Class, year, stage

**Semester**:
The academic period that **Course Registrations** and **Exam Eligibility** are counted within. Each **Department** sets up its own, with start and end dates, and chooses which of its **Courses** the Semester runs.
_Avoid_: Term, session (reserved for **Class Session**)

### People

**Student**:
A person enrolled in one **Department** at one **Level**, identified by their **Matric Number**.
_Avoid_: Learner, attendee

**Promotion**:
The **HOD** moving their own **Students** from ND I to ND II at the start of an academic year, all at once: the HOD unticks the exceptions, such as Students repeating ND I, and they stay where they are. Their **Face Enrollment** is kept.
_Avoid_: Level-up, migration

**Departure**:
A **Student** leaving NKFI by graduating, withdrawing or being expelled, recorded by their own Department's **HOD**, who "marks them as left". Their face vectors and **Enrollment Photo** are deleted, and they are left out of later **Capture Packs** and **Course Registrations**. Their record stays under their **Matric Number** with their **Attendance Marks**, and **Class Sessions** held after they left don't count toward their **Attendance Rate**.
_Avoid_: Deletion, archiving, deactivation

**Matric Number**:
The unique identifier the institution gives a **Student**: the institution, programme, year of entry, Department and a serial number, e.g. NKFI/ND/2025/Auto/001.
_Avoid_: Student ID, reg number

**Lecturer**:
A staff member who runs **Class Sessions** for a **Course** and is accountable for the **Attendance Marks** in them. Each **Course** a **Semester** runs has exactly one Lecturer, chosen by the **HOD**.
_Avoid_: Supervisor, recorder, teacher

**HOD**:
The head of a **Department**, who manages that department's **Students**, **Lecturers** and **Course Registrations** and reviews its attendance.
_Avoid_: Admin, departmental admin

**Lecturer PIN**:
A personal secret, created through the **HOD**, that a **Lecturer** must enter to open a **Class Session**.
_Avoid_: Password, passcode

**HOD PIN**:
A secret belonging to one **Department**'s **HOD** that unlocks management of that department only.
_Avoid_: Master PIN, admin PIN

### Attendance

**Course**:
A unit of teaching owned by one **Department**, identified by a course code such as COM 111. It is taught to the **Students** of the Departments it names: its own by default (every Department's, for **General Studies**), or others', as when Computer Science teaches ICT 101 to Welding/Fabrication. The owning Department runs it, chooses its **Lecturer**, registers its Students and timetables it, and can change who it is taught to at any time; the Departments it is taught to see nothing of it.
_Avoid_: Subject, module, class

**Course Registration**:
The record that a given **Student** is expected to attend a given **Course** in a given **Semester**. It is what makes a student count toward that course's **Attendance Rate**, from the date it was made. Usually made for every **Student** at the **Course**'s **Level** in the Departments it is taught to, then adjusted one Student at a time.
_Avoid_: Enrolment (reserved for **Face Enrollment**), roster entry

**Carryover Student**:
A **Student** given a **Course Registration** for a **Course** outside their own **Level**, usually to retake it.
_Avoid_: Repeater, spillover

**Face Enrollment**:
The capture and storage of a **Student**'s face, with their recorded consent, on the **Central PC** so they can be recognised later. The **HOD** first checks the Student's school ID card against their **Matric Number**, then takes at least three **Snapshots**.
_Avoid_: Registration, onboarding

**Snapshot**:
One camera picture of a **Student**'s face taken for **Face Enrollment**. Each must show one usable face; each becomes its own face vector, and the first is kept as the **Enrollment Photo**.
_Avoid_: Scan (a scan is a recognition attempt in a **Class Session**), capture

**Enrollment Photo**:
The picture kept with a **Student**'s **Face Enrollment**, so a person can compare faces: a **Lecturer** confirming an uncertain match, or an **HOD** checking a **Look-alike**.
_Avoid_: Profile picture, avatar

**Look-alike**:
An enrolled **Student**, from any **Department**, whose face matches a new **Face Enrollment** closely enough that they might be the same person. Enrollment stops, showing both faces, until the **HOD** confirms they are different people; that confirmation is recorded.
_Avoid_: Duplicate (a duplicate is the same record twice), match

**Timetable**:
A **Department**'s week of **Lecture Slots** in one **Semester**, entered by the HOD before attendance begins. It guides **Class Sessions** without fencing them in.
_Avoid_: Schedule, calendar

**Lecture Slot**:
One weekly time a **Course** is taught in a **Semester**: a day, Monday to Saturday, and start and end times on the local clock, such as Monday 08:00 to 10:00. A Course can have several. Two of one Course never overlap, and a **Lecturer** is never timetabled in two places at once.
_Avoid_: Period, class time

**Outside the Timetable**:
Said of a **Class Session** opened at no **Lecture Slot** of its **Course** (or more than 15 minutes before one starts): a make-up or extra Class Session. It is allowed, and marked so. A Course with no Lecture Slots is never outside the Timetable. The **HOD** sees the mark once its **Session File** is imported.
_Avoid_: Unscheduled, illegal

**Missed lecture**:
One week's **Lecture Slot** that has ended with no **Class Session** of its **Course** in the **Central PC**'s master record: none opened during it or up to 15 minutes before it, or only a **Void Class Session**. One Class Session holds one week's slot, the one under way when it opened. Missed lectures count from when the slot took its day and times (entered, or moved to another time), so a **Timetable** entered mid-**Semester** misses nothing earlier, and a removed slot misses nothing. The **HOD** sees the list under each Course's current **Lecturer**; a lecture leaves it once its **Session File** is imported or a **Paper Class Session** typed in, and counts toward no **Student**'s **Attendance Rate**.
_Avoid_: Absence (a **Student** is Absent), cancelled lecture

**Class Session**:
One sitting of one **Course**, run by one **Lecturer**, with a date and start time, which the **Lecturer** opens and closes. It expects the **Students** registered on the Course when it opens; closing marks every one not marked Present Absent, and a closed Class Session can't be reopened on the **Capture Device**.
_Avoid_: Lecture, class, period, session (alone)

**Held Class Session**:
A **Class Session** in the **Central PC**'s master record: imported from a **Session File**, or typed in as a **Paper Class Session**. Only held Class Sessions that aren't void count toward an **Attendance Rate**. The code's and the API's word (`/api/held-class-sessions`); screens say Class Session.
_Avoid_: Imported session (a paper one isn't imported), central session

**Void Class Session**:
A **Class Session** the **HOD** has cancelled, with a reason, because it was opened by mistake. It stays on record but counts toward no one's **Attendance Rate**, and takes no more changes.
_Avoid_: Deleted session, cancelled lecture

**Paper Class Session**:
A **Class Session** taken on a paper sheet because the **Capture Device** failed, which the **HOD** types in on the **Central PC**, with the reason. Every Present mark from the sheet is a **Manual Mark**. If the laptop handed over the part before it failed, the sheet finishes that Class Session and its scanned marks stay; otherwise the sheet is typed in alone, with no Capture Device.
_Avoid_: Offline session, backup sheet

**Paper Duplicate**:
A warning the **Central PC** shows on an imported **Class Session** whose lecture was also typed in alone as a **Paper Class Session**: same **Course** and **Semester**, at overlapping times, neither void. Both count toward the **Attendance Rate** until the **HOD** voids one; to keep the laptop's scans, they void the paper one and finish the imported one on paper. The Session File is still imported, and the warning goes once either is void.
_Avoid_: Conflict, clash (a clash is two Lecture Slots at once), double import (the same Session File twice changes nothing)

**Attendance Mark**:
A **Student**'s status, Present or Absent, in one **Class Session**. Each **Student** with a **Course Registration** for the **Course** gets exactly one per session.
_Avoid_: Log, scan, entry

**Uncertain match**:
A face the camera can't be sure of: **borderline**, close to one **Student**'s **Enrollment Photo** but not close enough to mark alone, or **ambiguous**, too close to call between two Students. The **Lecturer** compares the face with the photos and confirms which Student it is, or none; nobody is marked until they do. A face close to nobody expected is **not recognised** for this Course and never marked.
_Avoid_: Low-confidence match, partial match

**Manual Mark**:
A Present **Attendance Mark** that a **Lecturer** sets by hand, with a reason and their **Lecturer PIN**, when recognition fails. It is always shown as manual in reports.
_Avoid_: Override, manual entry

**Correction**:
A change the **HOD** makes, with a reason, to an **Attendance Mark** in a closed **Class Session** on the **Central PC**. The mark takes the new status; every **Correction** is kept, never changed or removed, and shown on reports.
_Avoid_: Edit, amendment, override

**Liveness Check**:
A test during scanning that the face belongs to a live person in front of the camera, not a photo or a screen. The **Student** looks at the camera, turns their head to one side and looks back, within a time limit and with the same face throughout. Only then is the face matched.
_Avoid_: Anti-spoofing (as a user-facing term)

**Attendance Rate**:
A **Student**'s Present **Attendance Marks** in a **Course**, after any **Corrections**, divided by the non-void **Class Sessions** held for that course in the **Semester** on or after the day of their **Course Registration**, by the **Central PC**'s calendar: a Student registered at noon counts that morning's Class Session too.
_Avoid_: Attendance percentage, score

**Exam Eligibility**:
Whether a **Student**'s **Attendance Rate** for a **Course** is at least 75%, the minimum needed to sit that course's exam. It is not decided until a Class Session counts for the Student.
_Avoid_: Qualification, clearance

### Devices

**Central PC**:
The single institution-wide computer that holds the master copy of all attendance data for every **Department**.
_Avoid_: Server, master PC, office PC

**Capture Device**:
A laptop (and later a phone), registered by the **HOD** with the **Central PC**, that a **Lecturer** uses to run **Class Sessions** offline and then hand them back.
_Avoid_: Client, scanner, terminal

**Device Registry**:
The **Central PC**'s list of each **Department**'s **Capture Devices**: who each belongs to, its **Device Key**, and whether it is revoked.
_Avoid_: Device list, whitelist

**Capture Pack**:
The encrypted bundle a **Central PC** prepares for one **Lecturer**'s **Capture Device**, holding the **Course Registrations** and face data for that Lecturer's **Courses** in **Semesters** not yet ended, and the hash of the Lecturer's **Lecturer PIN**, and those Courses' **Lecture Slots**. Only that Capture Device can open it, and a newer one replaces the one loaded.
_Avoid_: Roster file, sync pack, face pack

**Device Key**:
The secret a **Capture Device** receives when the **HOD** registers it. It opens that device's **Capture Packs** and signs its **Session Files**. Revoking the Capture Device makes the **Central PC** refuse its key from then on.
_Avoid_: Password, token, licence

**Device Key File**:
The file the **Central PC** saves when the **HOD** registers a **Capture Device**, carrying its **Device Key** to the laptop by USB. Only its **Key Code** opens it.
_Avoid_: Licence file, certificate

**Key Code**:
The 8-character code the **Central PC** shows once at registration, which the **Lecturer** types on the **Capture Device** to open its **Device Key File**.
_Avoid_: PIN, password, activation code

**Session File**:
The file a **Capture Device** produces for one closed **Class Session**, which the **Central PC** imports: its **Attendance Marks** with their scan times and **Manual Mark** reasons, and the laptop's clock readings, signed with the **Device Key**. It also lists every Class Session closed on that laptop so far, so the Central PC knows which are not handed over yet. Importing it twice has no further effect.
_Avoid_: Sync file, upload, export

**Timing Flag**:
A warning the **Central PC** records on an imported **Class Session** whose times look wrong: the **Capture Device**'s clock went back (a reading earlier than the one before it, or opening before the laptop's previous Class Session closed), or the Class Session is dated after its import, beyond a few minutes' clock drift. The Class Session is still imported; the **HOD** judges a clock reset after a power cut apart from back-dating.
_Avoid_: Error, rejection, timing violation

**Attendance Sheet**:
An Excel or PDF copy of part of the master record that the **HOD** exports from the **Central PC** to print or share: one **Held Class Session** (its **Course**, date, time, **Lecturer** and marks), or a **Semester**'s summary of **Attendance Rates** and **Exam Eligibility**. It shows **Manual Marks**, **Corrections**, **Void** and **Paper Class Sessions** and **Timing Flags**, and carries a **Verification Code**. It is a copy, never the record.
_Avoid_: Report file, printout, export (alone)

**Verification Code**:
A short code on every **Attendance Sheet**, ten letters and digits shown as `XXXXX-XXXXX`, computed from everything the sheet says with a secret only the **Central PC** holds. The **HOD** types it on the Central PC to see the sheet as the record has it now: the code matches while the record still says what the sheet said, and stops matching once the record changes, by a **Correction**, say. Exporting the same sheet again gives the same code.
_Avoid_: Hash, signature, checksum (as user-facing terms)

**Backup**:
An encrypted copy of the whole **Central PC** record, written as a `.nkfibackup` file to the **Backup Drive** once each **Backup Interval**, or when the **HOD** chooses Back up now. Only the **Recovery Key** opens it. Restoring one sets up a fresh Central PC with every record, **HOD PINs** and **Device Keys** included. The newest five are kept on the drive.
_Avoid_: Export, snapshot, sync, copy (alone)

**Backup Drive**:
The USB drive, and the folder on it, that **Backups** are written to. Any **HOD** chooses it for the whole **Central PC**, which warns every HOD when it isn't plugged in.
_Avoid_: Flash, external disk, backup location

**Backup Interval**:
How often a **Backup** falls due: every day, week, two weeks or 30 days, counted in days on the **Central PC**'s clock from the last one. It has no set hour: the Central PC backs up when the app starts and every few minutes while it runs, so a backup missed while the power was off is made as soon as the PC is back on. Each HOD is warned once a backup is a day past due.
_Avoid_: Schedule, frequency, backup time

**Backup Timer**:
What makes **Backups** without anyone asking: it checks when the app starts on the **Central PC** and every few minutes while it runs, and makes a Backup whenever one is due by the **Backup Interval**.
_Avoid_: Scheduler, cron, job

**Recovery Key**:
Twenty-four letters and digits in groups of four, made once on the **Central PC**, that encrypt and open every **Backup** it makes. The **HOD** writes it on paper and keeps it apart from the **Backup Drive**. It is restored along with the record, so later Backups open with the same key.
_Avoid_: Password, passphrase, Key Code, Device Key

**Off-site Copy**:
The optional copy of the newest **Backup**, already encrypted, uploaded to a Supabase Storage bucket whenever a Backup is made and the **Central PC** has internet. It never holds anything the Backup didn't encrypt, and the app works fully without it.
_Avoid_: Cloud backup, sync, upload (alone)
