# Microsoft Visual C++ runtime DLLs in URV (F-05)

Status: inventory and documentation complete for the installed inputs; built-artifact verification and entitlement/legal confirmation remain open. This is technical evidence, not legal advice.

## Summary

- The installed runtime inputs contain **22 expected Microsoft VC++ runtime DLL files** across three locations: 2 in the CPython 3.15.2 runtime (root of the one-file bundle) and 10 each in the `PySide6` and `shiboken6` 6.12.0 packages.
- No `URV.exe` exists in the workspace. The inventory below is from the installed locked packages and the prior runtime provenance review, not from a built executable. Confirm the actual bundled DLL set after the isolated build (F-08).
- No debug (`debug_nonredist`) runtime files are in the inputs.
- No Microsoft license text or notice file is included in the PySide6/shiboken6 wheels for these DLLs. The Microsoft redistribution pages reviewed do not state a copyright-attribution notice requirement for the runtime files; Microsoft Software License Terms govern redistribution.
- Redistribution is **limited to licensed Visual Studio users**. Confirm license entitlement and whether the Qt-signed copies qualify as unmodified redistributables before distribution.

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

## Expected locations in the Windows release package

In the one-file `URV.exe` (PyInstaller), the archives extract the native files at run time. `urv.spec` and PyInstaller's PySide6 hooks collect the Qt DLLs and the runtime files from the package folders. The expected destinations are:

- `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` at the bundle root (from PythonCore).
- `PySide6\concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.
- `shiboken6\concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.

The built artifact may contain fewer copies if PyInstaller de-duplicates or resolves dependencies differently. Verify the actual list with `bundled-resources.json` and the executable inspection after the first isolated build.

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
| Files must be from the permitted `VC\redist` redistributable set (no `debug_nonredist`) | **Partly verified.** All 22 file names are standard Microsoft VC++ 2015-2022 (VC143) runtime DLL names. No debug runtime files are present. The build environment has no Visual Studio installation, so the files could not be compared byte-for-byte with a local `VC\redist\MSVC\<version>\x64` folder or a `redist.txt` list. |
| Files must not be modified | **Open question.** All 20 wheel copies have a valid Authenticode signature. For each package, 3 DLLs (`msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`) are signed by Microsoft Windows; the other 7 are signed by The Qt Company Oy. The Qt-signed copies must be checked against Microsoft's terms (and, if needed, compared with the official `vc_redist.x64.exe` payload or an installed Visual Studio `VC\redist` folder) to confirm that they are permitted unmodified redistributable files. |
| Distribution limited to licensed Visual Studio users | **Not established in this repository.** URV's owner must confirm that the person or organization distributing URV holds a valid Visual Studio license with redistribution rights for these files, or switch to a deployment method that relies on the user's own Microsoft redistributable installation. |
| App-local deployment and servicing | The one-file executable carries app-local copies. Microsoft recommends the central redistributable package for servicing. Confirm that shipping app-local copies (including 14.44.35211.0 in the wheels and 14.51.36247.0 from PythonCore) is acceptable for the intended distribution. |
| No `debug_nonredist` files | **Satisfied for the inputs.** No file from a `debug_nonredist` folder is present in the installed packages. |
| Copyright-attribution notice | The reviewed Microsoft redistribution pages do not state a copyright-attribution notice requirement for these runtime DLLs, and the wheels contain no Microsoft notice file. No Microsoft license text was authored or copied into this folder. This record is not a legal conclusion. |

## Open items

1. **Entitlement (owner decision, D-5):** confirm that the build/distribution is covered by a licensed Visual Studio user with redistribution rights, and identify that license record.
2. **Copy provenance and modification status (legal review item):** confirm whether the Qt-signed runtime DLL copies are permitted unmodified redistributables, or replace the app-local copies with files from official Microsoft `vc_redist.x64.exe` / licensed Visual Studio `VC\redist` when the isolated build environment is prepared.
3. **Built-artifact check (F-08):** after the isolated build, verify the actual bundled MSVC DLL names, versions, hashes, and signatures in `URV.exe`. Add any root/wheel copies that differ from this inventory.
4. **Version consistency:** wheels carry 14.44.35211.0 and PythonCore carries 14.51.36247.0 (runtime 14.44 also includes `vcamp140`, `vccorlib140`, `vcomp140`, `concrt140`, `msvcp140_2`, `msvcp140_codecvt_ids`, `msvcp140_1`). Decide whether to keep these copies or rely on a single Microsoft redistributable version.
5. **Tracker correction:** the compliance tracker row previously said "No unresolved blocker identified" for this runtime. It now records the open items above.

## Status

- Corrective work completed: list of expected runtime DLLs with locations, versions, signers, and hashes; authoritative Microsoft redistribution pages cited; comparison table; unresolved items and required decisions recorded.
- Remaining: entitlement confirmation, Qt-signed-copy review, and built-artifact verification. Finding F-05 is **PARTIALLY RESOLVED**.
