# Corrections change the mark and keep a history; paper sheets finish imported Class Sessions

An HOD fixes the master record on the Central PC (#14). Three things change a Class Session after it closes: a **Correction** of one Attendance Mark, voiding a Class Session opened by mistake, and typing in the paper sheet of a lecture whose Capture Device failed.

**A Correction changes the mark itself and adds a row to the `corrections` history.** The mark holds the status that counts now; each history row records the status before and after, the reason and when. The history is append-only: triggers in the database refuse to update or delete a row, so no route or later code can rewrite it. A Correction changes only the status: how the mark was first made (scanned, confirmed, manual) stays, so a scanned Present corrected to Absent and back is still a scan.

**Void Class Sessions stay in the record.** A reason and a time are set on the Class Session; attendance skips it, the summary lists it apart, and it takes no Corrections or paper sheet afterwards. Voiding can't be undone.

**A paper sheet either finishes an imported Class Session or stands alone.** When the laptop failed mid-lecture but was revived, it closes the Class Session and hands it over as usual; the HOD then types the sheet in on top of it. Marks already scanned stay as they are, and each Absent Student the sheet shows Present becomes a Manual Mark with the HOD's reason, flagged `on_paper`. When none of the laptop's marks survive, the HOD types the sheet in alone: a Paper Class Session with no Capture Device, every Student registered on the Course marked, Present (Manual Marks) or Absent. Migration 0009 rebuilds the Class Sessions table so `capture_device_id` can be empty for these.

## Consequences

- A Session File imported **after** the same lecture was typed in alone still becomes a second Class Session of that lecture (ADR-0001: an import is never refused), but it is a **Paper Duplicate**: same Course and Semester, times overlapping a Paper Class Session typed in alone, neither void. The import message, the Class Sessions list, the Class Session itself and the summary all name the paper one, until the HOD voids one of the two and, if the imported one should keep its scans, finishes it on paper. The warning is worked out from the record each time rather than stored, so it goes as soon as either is void and needs no migration. A paper sheet typed in alone after its Session File was imported shows the same warning.
- A paper sheet is typed in once per Class Session; later fixes to it are Corrections.
- Typing in a paper sheet is not a Correction: it is the sheet entering the record, kept as `on_paper` marks with the sheet's reason and the time it was typed in. Voiding is kept on the Class Session itself. Later changes to either are Corrections.
- Intent item 6 says every Present mark of a Paper Class Session is a Manual Mark. That holds for one typed in alone, including a mark later corrected to Present, which becomes a Manual Mark with the Correction's reason. A sheet that finishes an imported Class Session keeps the scans made before the laptop failed, as #14 asks, so there only the sheet's marks are Manual Marks.
- Corrections stay on reports even when their Class Session is voided afterwards, marked as such.

## Considered Options

- **Keep marks exactly as the laptop wrote them and compute each status from the Corrections.** Every reader of marks would have to replay the history, and paper sheets would need a third layer on top.
- **A Paper Class Session always separate from the imported one.** The lecture would count twice, or its scans would be lost when the HOD voided one of them.
- **Delete a void Class Session.** Loses the record that it happened, and lets a mistake hide a real lecture.
