# Microsoft Visual C++ runtime DLLs in URV (F-05)

Status: inventory, Microsoft terms review, official 14.44.35211.0 payload comparison, and build-machine runtime confirmation are complete for the current inputs and the unsigned Beta 0.4.2 candidate-001 artifact (2026-12-29). Finding F-05 remains PARTIALLY RESOLVED only for owner entitlement confirmation and legal review (D-5). This is technical evidence, not legal advice.

## Summary

- The installed runtime inputs contain **22 expected Microsoft VC++ runtime DLL files** across three locations: 2 in the CPython 3.15.2 runtime (root of the one-file bundle) and 10 each in the `PySide6` and `shiboken6` 6.12.0 packages.
- An unsigned Beta 0.4.2 candidate `URV.exe` was built on 2026-12-29 (`C:\URV-builds\candidate-001\dist\URV.exe`, SHA-256 `2a41efda...`, `NotSigned`) and statically inspected. It bundles 10 of the 22 inventoried inputs; see Candidate-001 inspected DLLs below. It was not signed. Its headless `--release-smoke` run passed 15/15 checks on 2026-12-29.
- The official Microsoft 14.44.35211.0 x64 redistributable was downloaded and extracted. All 8 bundled wheel DLLs (including the 2 Qt-signed bundled files) have PE payloads byte-identical to the official files; only the signature block differs. The 2 root `VCRUNTIME140` files are 14.51.36247.0 from official PythonCore 3.15.2 with Valid Microsoft signatures.
- A scan of all 76 bundled PE entries in candidate-001 found no import (normal or delay-load) of the 12 omitted DLL names. The omitted files are not direct dependencies of bundled binaries.
- No debug (`debug_nonredist`) runtime files are in the inputs.
- No Microsoft license text or notice file is included in the PySide6/shiboken6 wheels for these DLLs. The Microsoft redistribution pages reviewed do not state a copyright-attribution notice requirement for the runtime files; Microsoft Software License Terms govern redistribution.
- Redistribution is **limited to licensed Visual Studio users**. Technical payload and runtime checks are complete. Owner confirmation of entitlement and legal review of whether the two bundled Qt-signed copies (same PE payload, different signature block) qualify as permitted unmodified redistributables remain open under D-5.

## Inventory: MSVC runtime DLLs installed in PySide6 and shiboken6 6.12.0

Inspected on 2026-12-28 from the locked development environment (`PySide6`, `shiboken6` package folders). Authenticode status and signer are from `Get-AuthenticodeSignature`; SHA-256 hashes are of the installed files.

| Location in package | File | File version | Authenticode | Signer | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| `PySide6` | `concrt140.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `2e401d56f18221e2374aef2ffc31c2afc3f9a2b6ff0c5f48f361a567ffb88cca` |
| `PySide6` | `msvcp140.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `f6f1d55bfd64027820ddce48f9cd8cf46d53bfa34047e6acf4ef348d492a05cb` |
| `PySide6` | `msvcp140_1.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `2be87527c41e1ba8aff48e326e0adcd4743516e0bbcc9304986c726e27de6aca` |
| `PySide6` | `msvcp140_2.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `6a72ed8a87eae1671640bd1ca98eccb989f1772ae46ab84594e385bf6d4ac4fb` |
| `PySide6` | `msvcp140_codecvt_ids.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `5bf7277ca4f6da70667c8d922aeba632e64be2551dadb87fd798a0a47ca08718` |
| `PySide6` | `vcamp140.dll` | 14.24.28127.4 built by: vcwrkspc | Valid | The Qt Company Oy | `96fe9a0cdec0e8a598824dd0906a963df208d8bb9da8c70d1d42ccd93f3d0407` |
| `PySide6` | `vccorlib140.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `fc26d511ead8dc3a370ead6b0de08f1fd8081a56a1aa50d33742e8bed7f4908d` |
| `PySide6` | `vcomp140.dll` | 14.24.28127.4 built by: vcwrkspc | Valid | The Qt Company Oy | `2fdb11b0c9524cdb1ac107d3c5d4f052ec1dce16a736ea423cfe28c1f07ea904` |
| `PySide6` | `vcruntime140.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `a36e0cb185eb89533ed96d4568138f86a1315756a8b2644c5963a8ce23e32101` |
| `PySide6` | `vcruntime140_1.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `302b1e160e858602490a55e32ae2e29ddfc0bec2a188e19550cb655cdaa58f9c` |
| `shiboken6` | `concrt140.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `90316f96d0699e8a3ef4ec0f022e3934e5df3636dc87f12bd88faf369cc34cee` |
| `shiboken6` | `msvcp140.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `1ba4d7c0a95d375da138a057a57593b33510ad5bda6c5e2686afd68faa5b4231` |
| `shiboken6` | `msvcp140_1.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `eea79bc8561325f10ebf50564091ea48a893f9733aaa91962825d1e250992cc3` |
| `shiboken6` | `msvcp140_2.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `aa3623b4bd2f038aab2e876d3721abca5eeb6425cee05cd6a7468ee315fae442` |
| `shiboken6` | `msvcp140_codecvt_ids.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `c4dfcf831c626a4dd96a8eb96f8007228b7027e3dfb053a663e81bc595f1964b` |
| `shiboken6` | `vcamp140.dll` | 14.24.28127.4 built by: vcwrkspc | Valid | The Qt Company Oy | `598d6eb2f0546bcb26f4a4f350156c8d030d5c466cfc0bc0e38eb9c7d1a73460` |
| `shiboken6` | `vccorlib140.dll` | 14.44.35211.0 | Valid | The Qt Company Oy | `a44a01e8046f3b05617d390156be661eff599038e2490ffd5f7e732720768d2a` |
| `shiboken6` | `vcomp140.dll` | 14.24.28127.4 built by: vcwrkspc | Valid | The Qt Company Oy | `784e6051f4d4346c5b49aa88aede50b5e4fedda91885e9f0c18ca14f5260a94a` |
| `shiboken6` | `vcruntime140.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `e7be9112ee9a5b9f44b44bff24cb761cca9b1ed7550b612f77b70edfcf5fdabf` |
| `shiboken6` | `vcruntime140_1.dll` | 14.44.35211.0 | Valid | Microsoft Windows (Microsoft Corporation) | `f02cd4a862b85a9a3153d27e15e5a213f5df8e3d77004ed2e87b8a7e8873d97c` |

Count: 10 DLLs in PySide6 6.12.0 and 10 DLLs in shiboken6 6.12.0. The same file name in the two packages has a different SHA-256 hash.

## Inventory: MSVC runtime DLLs from the CPython 3.15.2 runtime

Recorded in `Code clean up files/URV-runtime-provenance.md` for the matching PythonCore Windows x64 installation (`https://www.python.org/ftp/python/3.15.2/python-3.15.2-amd64.zip`, recorded ZIP SHA-256 `d6da9c33a32cf111e1d52b91392c83ea6a808545b646e0557f66cb6d9ee76785`). These files were not re-inspected in this pass.

| Location in bundle | File | File version | Source |
| --- | --- | --- | --- |
| Bundle root | `VCRUNTIME140.dll` | 14.51.36247.0 | PythonCore 3.15.2 x64 installation |
| Bundle root | `VCRUNTIME140_1.dll` | 14.51.36247.0 | PythonCore 3.15.2 x64 installation |

## Candidate-001 inspected DLLs (2026-12-29, F-08)

Static inspection of `C:\URV-builds\candidate-001\dist\URV.exe` found **10 of the 22** inventoried runtime DLLs. All 10 match the recorded version and SHA-256 and have a `Valid` Authenticode signature: 8 Microsoft-signed and 2 Qt-signed. Paths are archive paths inside the one-file executable.

| Archive path | File version | SHA-256 | Signer | Signature |
| --- | --- | --- | --- | --- |
| `PySide6/MSVCP140.dll` | 14.44.35211.0 | `f6f1d55bfd64027820ddce48f9cd8cf46d53bfa34047e6acf4ef348d492a05cb` | Microsoft | Valid |
| `PySide6/MSVCP140_1.dll` | 14.44.35211.0 | `2be87527c41e1ba8aff48e326e0adcd4743516e0bbcc9304986c726e27de6aca` | Qt Company Oy | Valid |
| `PySide6/MSVCP140_2.dll` | 14.44.35211.0 | `6a72ed8a87eae1671640bd1ca98eccb989f1772ae46ab84594e385bf6d4ac4fb` | Qt Company Oy | Valid |
| `PySide6/VCRUNTIME140.dll` | 14.44.35211.0 | `a36e0cb185eb89533ed96d4568138f86a1315756a8b2644c5963a8ce23e32101` | Microsoft | Valid |
| `PySide6/VCRUNTIME140_1.dll` | 14.44.35211.0 | `302b1e160e858602490a55e32ae2e29ddfc0bec2a188e19550cb655cdaa58f9c` | Microsoft | Valid |
| `shiboken6/MSVCP140.dll` | 14.44.35211.0 | `1ba4d7c0a95d375da138a057a57593b33510ad5bda6c5e2686afd68faa5b4231` | Microsoft | Valid |
| `shiboken6/VCRUNTIME140.dll` | 14.44.35211.0 | `e7be9112ee9a5b9f44b44bff24cb761cca9b1ed7550b612f77b70edfcf5fdabf` | Microsoft | Valid |
| `shiboken6/VCRUNTIME140_1.dll` | 14.44.35211.0 | `f02cd4a862b85a9a3153d27e15e5a213f5df8e3d77004ed2e87b8a7e8873d97c` | Microsoft | Valid |
| `VCRUNTIME140.dll` | 14.51.36247.0 | `d1f4225df2cd877dbf130d5668a021dce3f94118455ff5ec952061c30afc9ce7` | Microsoft | Valid |
| `VCRUNTIME140_1.dll` | 14.51.36247.0 | `a7146c08f89fe5b04541ab507cdb59ff7b44534d4ba3c668a426c6450a03434e` | Microsoft | Valid |

**12 expected files not bundled:** `PySide6/{concrt140,msvcp140_codecvt_ids,vcamp140,vccorlib140,vcomp140}.dll` and `shiboken6/{concrt140,msvcp140_1,msvcp140_2,msvcp140_codecvt_ids,vcamp140,vccorlib140,vcomp140}.dll`. PyInstaller resolved only the DLLs needed by its binary analysis. Import scan and packaged --release-smoke (15/15 on the build machine) confirm that these omitted files are not direct dependencies; clean-machine smoke without a system VC++ runtime remains an F-08 check.

## Expected locations in the Windows release package

In the one-file `URV.exe` (PyInstaller), the archives extract the native files at run time. `urv.spec` and PyInstaller's PySide6 hooks collect the Qt DLLs and the runtime files from the package folders. The expected destinations are:

- `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` at the bundle root (from PythonCore).
- `PySide6\concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.
- `shiboken6\concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.

The candidate-001 artifact contains 10 of these 22 expected files (listed above); the 12 omitted files were not collected by PyInstaller. The 76-entry import scan found no import of the 12 omitted DLLs, and packaged --release-smoke passed 15/15 on the build machine; clean-machine smoke without a system VC++ runtime remains F-08.

## Official Microsoft 14.44.35211.0 comparison (2026-12-29, F-05)

`https://aka.ms/vs/17/release/vc_redist.x64.exe` resolved to the official Visual Studio download for **Microsoft Visual C++ 2015-2022 Redistributable (x64) - 14.44.35211** (25,635,768 bytes; SHA-256 `cc0ff0eb1dc3f5188ae6300faaf32bf5beeba4bdd6e8e445a9184072096b713b`; Authenticode `Valid`, Microsoft Corporation). The signed bundle's x64 minimum runtime payload was extracted into a temporary folder. The MSI (`vc_runtimeMinimum_x64.msi`, 212,992 bytes, SHA-256 `1a02538446a0136b27ebf9965269454e515d7ce9619b7c53521df3d996fe3e4e`) contains the official Microsoft files below.

For each wheel DLL, the comparison removed the Authenticode certificate table and zeroed the optional-header checksum and security-directory entry. A match means the PE payload is byte-identical to the official Microsoft 14.44.35211.0 file; only the signature block differs. Raw SHA-256 values differ because the certificate tables differ (official Microsoft signatures are about 20.6 KB; wheel signatures are about 12.1 KB).

| Wheel DLL name | Official Microsoft 14.44.35211.0 size | Official SHA-256 | Wheel PE payload matches | In candidate-001 |
| --- | --- | --- | --- | --- |
| `concrt140.dll` | 324,208 | `2405355f0a58067b258f8df33c327e3a3d716eaac5a3a5aebb757842d85bd376` | Yes | No |
| `msvcp140.dll` | 557,728 | `0f885b509a685d2bbfa652fed26b5fb31d88fbdab0a978c641d1c7b8aa460aa9` | Yes | Yes (PySide6, shiboken6) |
| `msvcp140_1.dll` | 35,952 | `bfad5aef4c63a669e3c140655cdfdf395b6c979b400a447bd5dcb65ed8826c3d` | Yes | Yes (PySide6; Qt-signed) |
| `msvcp140_2.dll` | 280,200 | `3ea06f0ee098b4823cb79599df3780e7f23cce52c19aac31d2a0d47efe33a5e9` | Yes | Yes (PySide6; Qt-signed) |
| `msvcp140_codecvt_ids.dll` | 31,872 | `f2069a52880ec885ee7f0511186100eb7fada0411a2b4948fafea7735b878a18` | Yes | No |
| `vcamp140.dll` | 418,944 | `52af68f35476bd03d7b97752b01bef358ffdda568d150057d6ce809f77c4f704` | No (wheel is 14.24.28127.4, 449,848 bytes) | No |
| `vccorlib140.dll` | 352,384 | `19839407c3fdbc824e5bce189bf68ddf8097f12ec28b757797ffa0415c144ddd` | Yes | No |
| `vcomp140.dll` | 193,152 | `55aba23cdcd6484fbb06f4155b8ca75adfce7a881f10afd0c49457165e677164` | No (wheel is 14.24.28127.4, 155,448 bytes) | No |
| `vcruntime140.dll` | 124,544 | `d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066` | Yes | Yes (PySide6, shiboken6) |
| `vcruntime140_1.dll` | 49,792 | `1f2d41c4aa5db0bc33ebf7b66d72943a817d7ce6cbe880502a9403823633093f` | Yes | Yes (PySide6, shiboken6) |

The two bundled root files `VCRUNTIME140.dll` and `VCRUNTIME140_1.dll` are version 14.51.36247.0 from the official PythonCore 3.15.2 x64 installation, match the installed PythonCore files used by the build, and have Valid Microsoft signatures. They are not part of the 14.44.35211.0 redistributable above. Only `vcamp140.dll` and `vcomp140.dll` differ from the official 14.44.35211.0 payload, and neither is bundled.

## Candidate import and runtime confirmation (2026-12-29, F-05)

- **Imports:** A scan of all 76 PE binary entries in the candidate PyInstaller archive found only these restricted Microsoft runtime imports: `msvcp140.dll` in 22 files, `msvcp140_1.dll` in 4 files, `msvcp140_2.dll` in 1 file, `vcruntime140.dll` in 65 files, and `vcruntime140_1.dll` in 18 files. No delay-load imports of these names were found. No bundled PE imports `concrt140.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, or `vcomp140.dll`. The 12 omitted inputs are therefore not direct dependencies of bundled PE files.
- **Packaged smoke test:** `URV.exe --release-smoke <new-report.json>` was run from a non-project directory on the build machine on 2026-12-29. Exit code: 0. Result: 15/15 checks passed (`application_launch`, `pdf_viewing`, `docx_viewing`, `excel_viewing`, `xml_viewing`, `spl_viewing`, `xpt_viewing`, `search`, `reports`, `combined_pdf`, `record_links`, `refresh`, `product_relevance`, `leafy`, `ectd_v4`). The report SHA-256 is `8dc6d886c317e2eddf432175f3172ba62c837494262906415a0487599ccf7c1a`. The candidate SHA-256 before and after the run remained `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`. The build machine has a Windows-installed VC++ runtime (14.42.34438.0) in System32, so a clean-machine smoke test without any system VC++ runtime remains an F-08 manual check; the import scan independently confirms that the omitted files are not imported.

## Microsoft redistribution terms reviewed

Sources read on 2026-12-28:

1. **Distributable code files for Microsoft Visual Studio 2022** - https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution
   - "Visual C++ Runtime Files": subject to the License Terms, you may copy and distribute with your program any of the files within `[VisualStudioFolder]\VC\redist` and its subfolders except as noted; you may not modify these files.
   - Merge modules under `[VisualStudioFolder]VC\Redist\MSVC\[version]\MergeModules` may be distributed as part of the installation package of your program.
   - You may not distribute the contents of `[VisualStudioFolder]VC\Redist\MSVC\[version]\debug_nonredist` or `...\onecore\debug_nonredist`.
   - The REDIST list describes folders rather than naming individual DLLs inline. It points to the `VC\redist` tree for the installed Visual Studio version.
2. **Redistributing Visual C++ files** - https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
   - "Distribution of the Visual C++ Runtime Redistributable package, merge modules, and individual binaries is limited to licensed Visual Studio users and is subject to Microsoft Software License Terms."
   - The REDIST list referenced in the Visual Studio 2022 Microsoft Software License Terms is at the Visual Studio 2022 distributable-code page above.
   - Redistributable files for Visual Studio 2022 are in `%VCINSTALLDIR%Redist\MSVC\v143`; the page recommends deployment by the Visual C++ Redistributable package (`vc_redist.x64.exe`) for servicing.
   - Direct installation in the application-local folder is possible, but the page does not recommend it for servicing reasons.

## Comparison of the distributed files with the terms

| Requirement from the reviewed Microsoft documentation | Status for URV |
| --- | --- |
| Files must be from the permitted `VC\redist` redistributable set (no `debug_nonredist`) | **Verified for the 10 bundled files (technical comparison).** All 8 bundled wheel DLLs have standard VC143 runtime names and PE payloads byte-identical to the official Microsoft 14.44.35211.0 x64 redistributable files; the 2 root `VCRUNTIME140` files are 14.51.36247.0 from PythonCore 3.15.2 with Valid Microsoft signatures. The wheel copies of `vcamp140.dll` and `vcomp140.dll` (14.24.28127.4) differ from the 14.44.35211.0 payload and are not bundled. No debug runtime files are present. |
| Files must not be modified | **Legal review open (D-5).** All 10 bundled DLLs have Valid Authenticode signatures (8 Microsoft, 2 Qt). The two bundled Qt-signed DLLs (`PySide6/MSVCP140_1.dll`, `PySide6/MSVCP140_2.dll`) have byte-identical PE payloads to the official Microsoft 14.44.35211.0 files; only the certificate table and checksum differ. Whether replacing the Microsoft signature counts as a modification under the terms is a legal question for D-5. |
| Distribution limited to licensed Visual Studio users | **Not established in this repository.** URV's owner must confirm that the person or organization distributing URV holds a valid Visual Studio license with redistribution rights for these files, or switch to a deployment method that relies on the user's own Microsoft redistributable installation. |
| App-local deployment and servicing | The one-file executable carries app-local copies. Microsoft recommends the central redistributable package for servicing. Version consistency decision (2026-12-29): keep the current 10-file set from the locked inputs (8 wheel DLLs 14.44.35211.0 and 2 root PythonCore DLLs 14.51.36247.0); no DLLs were removed or replaced. Confirm app-local/servicing acceptance in legal review. |
| No `debug_nonredist` files | **Satisfied for the inputs.** No file from a `debug_nonredist` folder is present in the installed packages. |
| Copyright-attribution notice | The reviewed Microsoft redistribution pages do not state a copyright-attribution notice requirement for these runtime DLLs, and the wheels contain no Microsoft notice file. No Microsoft license text was authored or copied into this folder. This record is not a legal conclusion. |

## Open items

1. **Entitlement (owner decision, D-5):** still open. Confirm that the build/distribution is covered by a licensed Visual Studio user with redistribution rights, and identify that license record. This repository has no Visual Studio installation or owner license record.
2. **Copy provenance and legal review (D-5):** technical comparison is complete. The two bundled Qt-signed DLLs (`PySide6/MSVCP140_1.dll`, `PySide6/MSVCP140_2.dll`) have byte-identical PE payloads to the official Microsoft 14.44.35211.0 files; only the signature block differs. Legal review must decide whether these re-signed copies qualify as permitted unmodified redistributables under Microsoft's terms. The wheel copies of `vcamp140.dll` and `vcomp140.dll` are older 14.24.28127.4 Qt-signed files that differ from the 14.44.35211.0 payload; neither is bundled in candidate-001. Re-check if a future build changes the input set.
3. **Built-artifact and runtime confirmation (F-05/F-08):** **completed for candidate-001 (2026-12-29).** The candidate bundles 10 of 22 files: `PySide6/{msvcp140,msvcp140_1,msvcp140_2,vcruntime140,vcruntime140_1}.dll`, `shiboken6/{msvcp140,vcruntime140,vcruntime140_1}.dll`, and root `VCRUNTIME140.dll`/`VCRUNTIME140_1.dll`. All hashes, versions, and signatures match. All 76 bundled PE entries were scanned: none imports the 12 omitted DLL names (normal or delay-load). Packaged `--release-smoke` passed 15/15 on the build machine. A clean-machine smoke run without a system VC++ runtime remains an F-08 check.
4. **Version consistency:** **decided (2026-12-29):** keep the current 10-file set from the locked inputs. The 8 bundled wheel DLLs are 14.44.35211.0 (payloads match the official Microsoft redistributable); the 2 root files are 14.51.36247.0 from official PythonCore 3.15.2 with Valid Microsoft signatures. No DLLs were removed or replaced, and the build configuration was not changed. Revisit if inputs change.
5. **Tracker correction:** **completed.** The compliance tracker now agrees with this record and README item 16.

## Status

- Technical work completed: 22-input inventory with versions/hashes/signers; Microsoft terms review; official Microsoft 14.44.35211.0 payload comparison (all 8 bundled wheel DLLs match; 2 bundled Qt-signed DLLs match payload with a different signature block); import scan (no omitted DLL imported by any of 76 bundled PE entries); packaged `--release-smoke` 15/15; version consistency decision; tracker/README alignment.
- Remaining: owner confirmation of licensed Visual Studio entitlement and legal review of whether the two re-signed copies qualify as permitted unmodified redistributables (D-5). Finding F-05 remains **PARTIALLY RESOLVED only for legal review**. Distribution is still not cleared.
