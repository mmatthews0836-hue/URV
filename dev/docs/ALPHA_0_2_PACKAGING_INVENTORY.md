# URV Alpha 0.2 Packaging Inventory

Assessment date: 2026-12-06

## Result and scope

**Configuration assessment: the eight omissions found in the older Alpha
executable do not require a change to the current PyInstaller specification.**
The current spec selects all six required license files, and both report modules
exist in the source and are statically imported by the application.

**Final executable inventory: not verified.** No executable was built or run
for this assessment. The checks below establish input availability and
configuration, not the contents of a future Alpha 0.2 executable. The locked
release build must generate its own `build\release\bundled-resources.json` and
pass the existing executable verifier before distribution.

## What was missing

The earlier assessment inspected `URV builds\URV-Alpha-0.1.0-2026Nov28.exe`,
SHA-256 `56b2c3ccafddeb70aa878b9c96ad8716170c3504bd38841c6e10fe76f66ad849`.
The following six paths were absent from that
executable's archive:

1. `licenses/openpyxl/openpyxl-3.1.5.dist-info/licence.rst`
2. `licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/licence.rst`
3. `licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/licence.python`
4. `licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/authors.txt`
5. `licenses/olefile/olefile-0.47.dist-info/license.txt`
6. `licenses/olefile/olefile/license.txt`

Archive paths are shown case-normalized to match the verifier. Their installed
and planned destination names preserve the original capitalization. These
omissions were **old-artifact packaging differences**, not missing application
source files. The current spec collects declared and recognized license files
from installed distribution metadata.

Two Python modules were also absent from that old executable's Python archive:

1. `user_data_report`
2. `user_data_report_ui`

Both source files exist and are imported inside
`EctdWindow._show_user_data_report` in `desktop_app.py`. An in-memory
PyInstaller module graph located both. Their absence from the old artifact is
an **artifact/source-version difference**, not evidence that the present
source files are missing. Static import discovery is not proof of inclusion in
a future executable.

A separate, pre-existing November 28 license-collection evaluation executable
contains **25/25** current required resources, including the six licenses, and
**38/40** current required modules; it lacks the same two report modules. It is
not an Alpha 0.2 release and was not built or run during this assessment.

## Current required-resource inventory

The verifier requires the following 25 case-normalized archive paths. A
no-build spec-selection check with locally installed distributions selected
all six license destinations; the other 19 source files were found locally.
Native libraries and plugins are collected by PyInstaller analysis and hooks,
so their presence in a future executable remains unverified.

### Application resources

- `assets/urv.ico`
- `config/ectd_v4_contexts.json`

### Qt bindings, libraries and plugins

- `pyside6/qtcore.pyd`
- `pyside6/qtgui.pyd`
- `pyside6/qtwidgets.pyd`
- `pyside6/qtpdf.pyd`
- `pyside6/qtpdfwidgets.pyd`
- `pyside6/qt6core.dll`
- `pyside6/qt6gui.dll`
- `pyside6/qt6widgets.dll`
- `pyside6/qt6pdf.dll`
- `pyside6/qt6pdfwidgets.dll`
- `pyside6/qt6network.dll`
- `pyside6/plugins/platforms/qwindows.dll`
- `pyside6/plugins/imageformats/qico.dll`

### Native document libraries

- `pymupdf/_mupdf.pyd`
- `pymupdf/_extra.pyd`
- `pymupdf/mupdfcpp64.dll`
- `dxpdf/_native.pyd`

### License resources

The six license paths are listed individually in **What was missing** above.

## Current required-module inventory

All 40 verifier-required module names were found in an in-memory PyInstaller
module graph of `desktop_app.py`, with the spec's five hidden imports added.
This is not the final PyInstaller analysis, does not execute build hooks, and
does not prove inclusion or runtime loadability.

```text
worker_stdio
ectd_v4
spl_reader
spl_viewer
xport_reader
dataset_summary
dataset_ui
excel_viewer
record_links
record_link_ui
product_relevance
product_relevance_ui
application_summary
submission_model
reports
report_export
user_data_report
user_data_report_ui
combined_pdf
combined_pdf_ui
pdf_comparison
pdf_comparison_ui
estar
leafy_assistant
form_extractors
form_extractors.base_extractor
form_extractors.xfa_extractor
form_extractors.xfa_template
extracted_form_viewer
openpyxl
pymupdf
defusedxml
olefile
email_records
container_records
docx_renderer
dxpdf
dxpdf._paths
sqlite3
release_smoke
```

## Checks and limitations

- The no-build spec check substituted a stub `Analysis`, `PYZ` and `EXE`,
  used actual local distribution metadata, and selected 19 data inputs,
  including 15 license inputs. It did not perform PyInstaller binary analysis.
- Local Python was 3.15.2; the nine installed runtime distribution versions
  matched `requirements-win.lock`. Installed files were not revalidated
  against the lock's wheel hashes.
- `test_release_build` passed all 19 tests, including a new focused check
  connecting the verifier's required license paths to spec selection.
- No installer or package was generated, no application was launched, and no
  signed or clean-machine test was performed.
- Embedded license files do not by themselves establish redistribution
  compliance or replace recipient-facing notices and license review.

## Next release gate

When a build is authorized, use the locked release pipeline, inspect its
generated inventory, require the executable verifier to pass all 25 resource
and 40 module checks, and perform packaged runtime and policy acceptance
testing. Do not treat either historical executable as the Alpha 0.2 artifact.
