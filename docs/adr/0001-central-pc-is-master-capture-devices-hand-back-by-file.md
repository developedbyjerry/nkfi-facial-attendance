# The Central PC is the master record; Capture Devices hand back by file

Power and internet at NKFI are unreliable, so attendance can't depend on any network. A single institution-wide Central PC holds the only official copy of Students, Face Enrollments, Course Registrations, Class Sessions and Attendance Marks. Each HOD PIN limits an HOD to their own Department's data. Lecturers' laptops are Capture Devices: they get a read-only copy of the faces they need, run Class Sessions fully offline, and return each closed Class Session as a file that the Central PC imports. Importing the same file twice changes nothing. Excel and PDF exports are copies of that record, each with a code the HOD can check on the Central PC. They are never the record itself.

## Considered Options

- **Supabase (cloud) as the master.** Rejected: lectures happen without connectivity, and a cloud master would make the record unavailable exactly when it's needed. Supabase can still be an optional off-site backup of the Central PC.
- **One Central PC per Department.** Rejected: General Studies Courses register Students from every Department, which would mean exchanging Face Enrollments between PCs, and the semester report would be spread across five machines.
- **Each laptop as its own independent record.** Rejected: the 75% Exam Eligibility rule needs every Class Session for a Course in one place, and each HOD needs one view of their Department.
- **Automatic LAN sync from day one.** Deferred: file handover works by USB or WhatsApp Desktop with no network setup. LAN sync can be added later on top of the same Class Session files.
- **Phone PWA first.** Deferred: v1 is the PC app. Phones join later as another kind of Capture Device with the same handover.

## Consequences

The Central PC is a single point of failure, so it backs up automatically to a USB drive at the Backup Interval the HOD chooses (ADR-0008). Any Supabase copy is optional, and face data is encrypted before it leaves the PC, or left out entirely. Session File timing is checked at import, and suspicious times are flagged for the HOD rather than rejected.

The Central PC hears from a laptop only through the Session Files it hands over (#12). So each Session File carries a random identity for its Class Session, which makes a second import a no-op even if the laptop is registered again, and lists every Class Session closed on that laptop so far. A Class Session that never reaches the Central PC shows as not handed over once a later Session File from the same laptop is imported; the last one closed is unknown until it arrives. So the HOD also sees when each laptop last handed a Session File over, and which have never done so.
