# A departed Student's face data is deleted, and their record kept

When a Student graduates, withdraws or is expelled, NKFI has no further use for their biometrics, but their attendance still backs past Exam Eligibility decisions and signed Attendance Sheets (#16).

**The HOD records a Departure; the face data goes at once.** Marking a Student as left (`PUT /api/students/{id}/departure`, with the reason) sets `students.left_at` and `left_reason` and, in the same transaction, deletes their face vectors, Enrollment Photo and the Look-alike confirmations that name them. The connection runs with `PRAGMA secure_delete`, so the freed pages in the database file are overwritten rather than left readable.

**The Student row stays.** Their Matric Number, name, Course Registrations and Attendance Marks are untouched, so reports, Corrections and Verification Codes keep working. From the Departure on they are left out of Capture Packs, prefills and new Course Registrations, can't be enrolled or promoted, and Class Sessions opened after `left_at` don't count toward their Attendance Rate.

## Consequences

- A Departure can't be undone: the face data is gone. A Student marked as left by mistake would need a new Student record and a new Face Enrollment, so the screen asks for the reason and says the deletion is permanent.
- `secure_delete` covers the database file only. The rollback journal of that one transaction holds the old pages until SQLite deletes it, and backups taken before the Departure (#17) still hold the face data until they are replaced.
- A laptop still carrying a Capture Pack built before the Departure can mark the Student Absent in a later Class Session. Those marks are imported as they are; the Attendance Rate ignores them.

## Considered Options

- **Delete the Student row.** Loses the Matric Number behind past Attendance Marks and breaks every report and sheet that names them.
- **Keep the face data, just hide the Student.** Simpler, and reversible, but keeps biometrics NKFI no longer needs, against user story 32.
- **Delete face data in a nightly sweep.** Leaves it on disk for a day and adds a moving part, for no gain.
