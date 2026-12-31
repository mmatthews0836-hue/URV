# Final artifact, scan, and archive verification - Beta 0.4.2 candidate-003 (F-08)

Date: 2026-12-30. Scope: the signed candidate-003 executable `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe`, its recipient notice package, final security scans, and the retained signed archive.

Status: technical evidence only. This is not legal advice and not a release approval. F-08 stays PARTIALLY RESOLVED for the UNKNOWN / not-tested manual items. Legal reviews D-3, D-4, D-5 and F-01 to F-05 stay open. Legal sign-off is required before public release.

## 1. Executable identity

- File: `dist\URV.exe`, 75,883,952 bytes, SHA-256 `2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE` (rechecked 2026-12-30).
- `build\release\URV.exe.sha256` holds the signed hash; `URV.exe.pre-signing.sha256` holds the pre-signing hash `7A3C37A4D0DBA6AE1C8DA151C70084EE3B45C7295EB6E9264E417A84AC5A4194`; `signature-status.txt` reads `Signed`.
- PE32+ AMD64, GUI subsystem. Authenticode `Valid` (SSL.com code-signing certificate for `CN=Michael Matthews`; certificate thumbprint `538662B3EC70FF4D8B010C445314339D5C0EDEB2`, valid 2026-12-07 to 2027-12-07; timestamp signer `CN=SSL.com Timestamping Unit 2026 E1, O=SSL Corp`). Full text: `verification/authenticode.txt` in the archive.
- Relation to the unsigned build: the unsigned candidate-003 was 75,872,894 bytes and its PyInstaller cookie starts at offset 75,872,806 (88 bytes long). The certificate table starts at offset 75,872,896 (8-byte aligned, so 2 padding bytes after the unsigned end) and is 11,056 bytes; it ends at the file end 75,883,952. The total increase is 11,058 bytes. Signing also rewrites the PE checksum and security-directory fields in the header. The unsigned executable is not kept on this machine, so a byte-for-byte pre-signing/post-signing comparison was not possible. The archive content was checked against the build manifest and the notice package instead (section 2).

## 2. Final artifact/notice comparison

Method: the signed executable's PyInstaller archive was opened with PyInstaller 6.22.3 `CArchiveReader` and `ZlibArchiveReader` (temporary install in the system temp folder, removed after use), and compared with `build\release\bundled-resources.json` and the recipient `dist\THIRD-PARTY-NOTICES\` folder.

- Archive: 603 entries; `PYZ.pyz` holds 631 modules and `struct` is a root entry, so all 632 inventory modules are present. All 397 resources, 74 binaries, and 516 data entries from `bundled-resources.json` are present.
- No unsafe entry names (no `..`, drive letters, or forward slashes); no development entries (`.git`, `.venv`, `__pycache__`, `.pytest_cache`, `test_release_build`).
- No `libcrypto-3-x64.dll` or `libssl-3-x64.dll`; CPython `libcrypto-3.dll` and `libssl-3.dll` are present.
- Embedded `ThirdPartyLicenses/` files: 332. The recipient `THIRD-PARTY-NOTICES\licenses\` folder has the same 332 files. Every embedded file matches the recipient file and the manifest SHA-256 byte for byte.
- Recipient notice package: manifest lists 335 files; all 335 match size and SHA-256 on disk; 336 files exist on disk (the extra file is `manifest.json`). Root `LICENSE` is 35,147 bytes and matches its manifest entry. The manifest unresolved list is F-01 to F-08.
- Result: 39 checks, 39 passed, 0 failed. Full list: `verification/artifact_check.json` in the archive.

Limits: this is a static comparison. It does not run the executable and does not replace the earlier 20-check inspection of the unsigned build. It does not prove runtime behavior.

## 3. Final security scans

- Windows Defender: `MpCmdRun.exe -Scan -ScanType 3 -File dist\URV.exe -DisableRemediation` on 2026-12-30, signature 1.469.40.0 (2026-12-30 01:54:23). Result: "found no threats", exit code 0. The SHA-256 after the scan was unchanged. Real-time protection was on; `Get-MpThreat` and candidate-003 detections were 0. Record: `verification/defender-scan.txt` in the archive.
- OSV API (`querybatch`, PyPI ecosystem) for the 20 pinned packages in `requirements-win.lock` and `requirements-build-win.lock`: 0 vulnerabilities. Record and package list: `verification/osv_scan.json` in the archive.
- VirusTotal multi-engine scan (owner-approved upload of `dist\URV.exe`, 2026-12-30 18:30 UTC): the SHA-256 was not on VirusTotal before this upload. Result: 74 engines; 0 malicious, 0 suspicious, 67 undetected, 1 confirmed timeout (Tamiza), 6 type unsupported (mobile or non-PE engines), 0 failure. VirusTotal shows the signature as `Signed` (Universal Regulatory Viewer 0.4.2). No vendor reported a detection, so no false-positive report was needed. Raw report: `verification/virustotal-result.json` in the archive. The archive was rebuilt after the scan, so its size and SHA-256 changed (section 4).
- Limits: OSV PyPI data does not cover native libraries bundled inside wheels (for example Qt 6.12.0, PDFium, Skia, the Rust OpenSSL build, and the Microsoft runtime) unless an advisory exists for the package. Scans are not proof of safety and are not legal approval.

## 4. Final signed archive

- Archive: `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\release\URV-Beta-0.4.2-candidate-003-signed-20261230.zip`, 76,113,817 bytes, SHA-256 `3D50AD78208F85F67A29DBED087BF5ED407534144390C7F3BAD0C3F057AB039D`. The checksum file `URV-Beta-0.4.2-candidate-003-signed-20261230.zip.sha256` is beside it.
- Contents (root folder `URV-Beta-0.4.2/`):
  - `URV.exe` (the signed executable; hash `2F4A741D…`).
  - `THIRD-PARTY-NOTICES/` (336 files).
  - `build-manifest/` (`URV.exe.sha256`, `URV.exe.pre-signing.sha256`, `signature-status.txt`, `bundled-resources.json`, `components.json`).
  - `verification/` (`ARCHIVE_RECORD.md`, `SHA256SUMS.txt` with 348 file hashes, `artifact_check.json`, `osv_scan.json`, `virustotal-result.json`, `defender-scan.txt`, `authenticode.txt`).
- Checked: the zip integrity test passed (567 entries); the executable inside the zip has the recorded signed SHA-256; the zip SHA-256 matches its `.sha256` file.
- The staging folder `release\URV-Beta-0.4.2\` is kept next to the zip. `dist\` and `build\` were not changed.

## 5. Still open

- UNKNOWN / not-tested manual items: error paths, worker timeouts, cleanup; eCTD v4 and restart persistence; links and Product Relevance Review/Leafy; the full PDF/XLSX/XML/SPL/XPT viewer set; application-control policy; cancellation; source-file integrity.
- Beta 0.4.2 release notes (still use Beta 0.4 wording), the source archive, the final release package, approval, and publishing.
- Legal reviews D-3, D-4, D-5 and F-01 to F-05.
- Post-verification licence wording (2026-12-31): the owner added a commercial licence option (root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). The public source stays GPL-3.0-or-later. This record covers the signed candidate-003 as built on 2026-12-30; candidate-003, its notice package, and its archive are unchanged. A new build and signature would be needed for an executable that carries the new wording.
