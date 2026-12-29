# MPL-2.0 source statement (Qt Network: Public Suffix List / libpsl)

This file records the MPL-2.0 information for the third-party code used by Qt Network in Qt 6.12.0.

## Covered components

- **The Public Suffix List** (data version `2026-05-14_08-35-31_UTC` per Qt 6.12.0 attribution metadata) - Mozilla Public License 2.0 (`MPL-2.0`). Qt embeds the generated data in `qtbase/src/3rdparty/libpsl/psl_data.cpp` and related files. The full MPL-2.0 license text and the list copyright notice are in `attribution/qtnetwork-psl-data.txt`. The official `qtbase-6.12.0.cdx.json` SBOM lists `Network_Attribution_psl-data` (MPL-2.0) and `Network_Attribution_libpsl` (BSD-3-Clause). The official `qtbase-6.12.0.cdx.json` SBOM lists `Network_Attribution_psl-data` (MPL-2.0) and `Network_Attribution_libpsl` (BSD-3-Clause). The official `qtbase-6.12.0.cdx.json` SBOM lists `Network_Attribution_psl-data` (MPL-2.0) and `Network_Attribution_libpsl` (BSD-3-Clause).
- **libpsl** (commit `664f3dc85259ec65e30248a61fa1c45b7b0e4c3f`) - BSD-3-Clause. Notice and license text are in `attribution/qtnetwork-libpsl.txt`.

## Source availability

MPL-2.0 section 3.2 requires that the source code form of MPL-covered files be made available by reasonable means in a timely manner. The covered files are part of Qt 6.12.0 `qtbase`:

- Source tree (tag v6.12.0): https://code.qt.io/cgit/qt/qtbase.git/tree/src/3rdparty/libpsl?h=v6.12.0
- GitHub mirror: https://github.com/qt/qtbase/tree/v6.12.0/src/3rdparty/libpsl
- Public Suffix List upstream data: https://github.com/publicsuffix/list (data version stated in the Qt attribution metadata is `2026-05-14_08-35-31_UTC`; the exact list snapshot can be obtained from the Qt 6.12.0 source tree)

## Status

The MPL-2.0 license text and copyright notice are included, and the Qt 6.12.0 SBOM confirms the component. F-02's technical notice content is complete. Whether pointing recipients to the Qt 6.12.0 upstream source tree is a sufficient source-availability method for URV's distribution method (including a one-file executable and the planned release package) requires counsel review (remediation item D-4, F-01/F-02). This statement is not a legal conclusion.
