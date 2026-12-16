# Backups are encrypted with a Recovery Key and made whenever one is due

The Central PC is the only master record (ADR-0001), so it backs itself up to a USB drive (#17). The intent asked for a daily backup, but the Central PC may be off at the close of the day, in a power cut or at a weekend, and some Departments want fewer backups on the drive.

**A backup falls due a Backup Interval after the last.** The HOD picks every day, week, two weeks or 30 days. Due-ness is counted in whole days on the Central PC's local clock, and nothing waits for a set hour: a Backup Timer thread checks when the app starts and every 5 minutes while it runs (`create_app(backup_check_seconds=...)`), and saving the settings checks at once. A backup missed while the PC was off is made once, as soon as it is back on. If the clock is set back, as after a flat CMOS battery, so that the last backup seems to lie in the future, a backup is due at once, and pruning never deletes the file just written. Every HOD is warned on their home screen when backups aren't set up, the Backup Drive's folder is missing, no backup has been made yet, or the last one is a day past due.

**A backup is the whole database, encrypted with the Recovery Key.** SQLite's online backup copies the database while the app runs, and AES-256-GCM encrypts it with a key derived from the Recovery Key: 120 random bits shown as 24 Base32 characters in groups of four, made once and kept in the `machine` table. The file is `NKFI-BACKUP-1` + nonce + ciphertext, written to `<folder>.part`, synced and renamed, so an unplugged drive never holds half a backup. The newest five are kept and older ones deleted. Restoring needs a machine not yet set up, the file and the key; the database it holds is brought up to this version's migrations, and a backup from a newer version is refused.

**The Off-site Copy is the same encrypted file.** When an HOD sets up a Supabase Storage bucket, each backup's bytes are also uploaded there under one name, replacing the last. Face data therefore never leaves the PC unencrypted. The USB backup is recorded before the upload starts, and any upload error (no internet, a mistyped address) is noted and warned about but never fails it. When an HOD backs up by hand, the request returns once the USB file is written and the upload runs on its own thread. This is the app's only network call, made only once an HOD has set it up; the Supabase key is stored on the Central PC and never sent back to the screens.

## Consequences

- Losing the Recovery Key while the Central PC still works costs nothing: any HOD can show it again under Backups. Losing it along with the Central PC makes every backup unreadable, so the screen says to write it down and keep it apart from the drive.
- Anyone with the Recovery Key and a backup can read the whole record. It is as sensitive as the Central PC's own disk.
- Backups taken before a Departure keep that Student's face data, encrypted, until they are among the oldest five deleted (ADR-0007). The Off-site Copy holds only the newest.
- A backup is only as fresh as its interval: with Every 30 days, a dead PC can lose up to a month of imported Session Files. The Session Files themselves stay on the Lecturers' laptops and can be imported again.

## Considered Options

- **A fixed backup time, such as 17:00 each day.** Rejected: a power cut or an early close skips the day, and nothing makes it up.
- **Windows Task Scheduler.** Needs setting up outside the app on each Central PC, and runs when the app's own database may be mid-write.
- **A plain copy of the database on the USB drive.** Simplest to restore, but a lost USB stick would hand out every Student's face data, PIN hashes and Device Keys, against the Data Protection Act constraint in the intent.
- **A key that stays on the Central PC.** Encrypts without anyone writing a key down, but the backup is useless exactly when it's needed: once that PC has died.
- **An HOD-chosen passphrase.** Easier to remember, but likely short and guessable offline, and forgotten as often as written down.
