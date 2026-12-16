# Device Keys and encrypted Capture Packs

A Capture Pack holds Students' faces and leaves the Central PC on a USB stick, onto a laptop that can be lost or stolen. Each Capture Device therefore gets its own random 32-byte **Device Key** at registration. Two subkeys are derived from it with HKDF: one encrypts that device's Capture Packs with AES-GCM, and the other (#12) signs its Session Files with HMAC-SHA256. A pack's plain header (device, version, build time) is bound into the encryption, so neither the header nor the body can be altered undetected. Only the Capture Device the pack was built for can open it.

The key reaches the laptop as a **Device Key File**, itself sealed with AES-GCM under a key derived by scrypt from a one-time 8-character **Key Code**. The Central PC shows the code once and never stores it. A copied USB stick alone leaks nothing. On the laptop, the key is kept sealed with Windows DPAPI, tied to the Lecturer's Windows account, so a thief who copies the disk also needs that Windows password. The pack itself stays encrypted at rest; only a summary without faces or names (Courses and counts) is stored in the clear.

The Central PC keeps each Device Key unencrypted in its database, like the rest of the master record, so a backup restores on a replacement PC. Protecting the Central PC's own disk is a matter for its Windows account and the backup's handling (#17).

## Considered Options

- **A plain key file.** Simplest, but anyone who copies the USB stick could read that laptop's packs and forge its Session Files.
- **Lecturer PIN to open the pack each time.** A 4-digit PIN can be guessed offline in hours by someone holding the pack, so it adds little over DPAPI and costs a step in every lecture.
- **One shared key for all devices.** A single lost laptop would expose every Department's packs, and revoking one device would mean re-keying all of them.
- **Public-key signatures (Ed25519) for Session Files.** Not needed: only the Central PC verifies, and it already holds each device's key, so an HMAC from the shared Device Key is enough.

## Consequences

Losing the Key Code before installation means revoking the laptop and registering it again. A laptop whose Windows account is reset loses access to its Device Key and must be registered again. Packs are built per device, not per Lecturer, so a Lecturer with two laptops gets two packs.

The Capture Pack also carries the Lecturer PIN's salted scrypt hash (#9), inside the encryption, so the laptop can check the Lecturer PIN offline when a Class Session opens. The laptop counts wrong PINs itself and locks out as the Central PC does. A Lecturer PIN changed on the Central PC reaches the laptop with its next Capture Pack. While the laptop runs, the opened pack is kept in memory only, never written to disk unencrypted. Class Sessions store Students by id alone, so no names sit in the clear.
