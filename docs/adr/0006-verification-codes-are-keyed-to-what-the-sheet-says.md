# Verification Codes are keyed to what the sheet says, and recorded when issued

Attendance Sheets leave the Central PC as Excel and PDF files and travel on WhatsApp, where anyone can edit a spreadsheet (#15). Each carries a Verification Code the HOD can check on the Central PC.

**The code is an HMAC of the sheet's text.** `reports/sheets.py` builds an `AttendanceSheet`: every line it shows, as text, in a fixed order. The Excel and PDF writers lay out that same `AttendanceSheet`, and the code is HMAC-SHA256 of it under a random secret the Central PC makes on first use and keeps in its `machine` table, cut to 50 bits and written in Crockford's Base32 as `XXXXX-XXXXX` (no I, L, O or U to misread; checking accepts either case, O for 0 and I or L for 1). The export time is printed but left out of the code, so exporting an unchanged sheet again gives the same code.

**Each code issued is recorded.** `attendance_sheets` keeps the code, the Department, which sheet it is (a Held Class Session or a Semester summary, and its id) and when it was first exported. Checking a code looks it up, builds that sheet from the record again and compares codes: equal means the record still says what the sheet said; different means the record has changed since. Either way the HOD sees the sheet as the record has it now, to compare line by line with the copy in hand, because a code alone can't show that someone edited a cell and kept the code. A code another Department issued answers as unknown.

## Consequences

- A matching code proves the record is unchanged, not that the copy in hand is: the HOD compares the lines. The screen says so.
- Anything that changes what a sheet shows changes its code: a Correction, a void, a paper sheet typed in, and also renaming a Lecturer, Course or Student. Old codes then report a mismatch, which is what the HOD should see.
- Times print on the Central PC's local clock, so moving that PC to another time zone would change every code. NKFI's Central PC stays in Lagos time.
- Losing the database loses the secret and the record of codes; a restored backup (#17) brings both back.
- 50 bits makes guessing a valid code for a forged sheet hopeless offline, and short enough to read out over the phone.

## Considered Options

- **A random code per export, with a copy of the sheet stored.** Works, but stores every sheet ever exported, and two exports of the same sheet get different codes.
- **Encode the sheet's id in the code and check only the HMAC.** No table needed, but an unknown code and a changed record look the same, and the code is longer.
- **Sign the file itself.** Excel and WhatsApp re-save files freely, and an HOD can't check a signature by eye.
