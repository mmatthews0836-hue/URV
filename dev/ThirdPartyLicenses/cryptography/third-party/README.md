# cryptography 51.0.1 third-party notices

This folder contains third-party notices for the native dependencies of `cryptography` 51.0.1 (`cryptography/hazmat/bindings/_rust.pyd`). The package's own license files are in `../LICENSE`, `../LICENSE.APACHE`, and `../LICENSE.BSD`.

## Provenance

- Package: cryptography 51.0.1 (Apache-2.0 OR BSD-3-Clause).
- SBOM copies: `../sboms/sbom.json` (CycloneDX 1.5, OpenSSL component) and `../sboms/cryptography-rust.cyclonedx.json` (CycloneDX 1.5, Rust components; SHA-256 `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079`).
- OpenSSL version from the wheel SBOM: **4.1.1** (statically linked; `no-shared`, win64; source SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`; build flags recorded in `components.json`). This is separate from the OpenSSL 3.5.9 copy in CPython; do not merge the two records.
- OpenSSL NOTICE check: no `NOTICE` file exists in the `openssl-4.1.1` tag (HTTP 404), so there is no upstream NOTICE text to propagate under Apache-2.0 section 4(d). OpenSSL's `LICENSE.txt` is included at `openssl/LICENSE.txt` (SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`).
- Rust component count verified from the SBOM: **40** components.
- License selection rule: For OR expressions, select one option in this preference order: MIT, Apache-2.0, BSD-3-Clause, BSD-2-Clause, ISC, Zlib, Unlicense, 0BSD, BSL-1.0, Unicode-3.0, then other. For AND expressions, include every required part (each OR part reduced by the same rule). A WITH exception is kept with its base license (Apache-2.0 WITH LLVM-exception).
- `self_cell` 1.3.0 is declared `Apache-2.0 OR GPL-2.0-only`. Apache-2.0 is selected; the GPL-2.0-only option is not relied on and its text is not included.
- License texts were extracted from the published crate archives for the exact SBOM versions via the docs.rs source viewer. The seven `cryptography-*` workspace crates (`cryptography-cffi`, `cryptography-crypto`, `cryptography-keepalive`, `cryptography-key-parsing`, `cryptography-openssl`, `cryptography-x509`, `cryptography-x509-verification`, all 0.51.1) are not published separately on docs.rs; their notice uses the cryptography project's `LICENSE.APACHE` from the wheel, with the SBOM author field as the copyright notice.

## OpenSSL 4.1.1

| Component | Version | License | License file | Evidence |
| --- | --- | --- | --- | --- |
| OpenSSL | 4.1.1 | Apache-2.0 | `openssl/LICENSE.txt` | cryptography SBOM `sboms/sbom.json`; source URL and build flags in `components.json` |

## Rust components

| Component | Version | Declared license | Selected license | Authors / copyright notice | License files |
| --- | --- | --- | --- | --- | --- |
| asn1 | 0.25.1 | BSD-3-Clause | BSD-3-Clause | Alex Gaynor <alex.gaynor@gmail.com>; Copyright (c) Alex Gaynor and individual contributors.; 1. Redistributions of source code must retain the above copyright notice, | `licenses/asn1-0.25.1/LICENSE` |
| asn1_derive | 0.25.1 | BSD-3-Clause | BSD-3-Clause | Alex Gaynor <alex.gaynor@gmail.com>; Copyright (c) Alex Gaynor and individual contributors.; 1. Redistributions of source code must retain the above copyright notice, | `licenses/asn1_derive-0.25.1/LICENSE` |
| base64 | 0.23.1 | MIT OR Apache-2.0 | MIT | Marshall Pierce <marshall@mpierce.org>; Copyright (c) 2025 Alice Maz, Marshall Pierce; The above copyright notice and this permission notice shall be included in | `licenses/base64-0.23.1/LICENSE-MIT` |
| bitflags | 2.13.2 | MIT OR Apache-2.0 | MIT | The Rust Project Developers; Copyright (c) 2014 The Rust Project Developers; The above copyright notice and this permission notice | `licenses/bitflags-2.13.2/LICENSE-MIT` |
| cc | 1.12.0 | MIT OR Apache-2.0 | MIT | Copyright (c) 2014 Alex Crichton; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/cc-1.12.0/LICENSE-MIT` |
| cfg-if | 1.0.5 | MIT OR Apache-2.0 | MIT | Alex Crichton <alex@alexcrichton.com>; Copyright (c) 2014 Alex Crichton; The above copyright notice and this permission notice | `licenses/cfg-if-1.0.5/LICENSE-MIT` |
| cryptography-cffi | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-cffi-0.51.1/LICENSE-APACHE` |
| cryptography-crypto | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-crypto-0.51.1/LICENSE-APACHE` |
| cryptography-keepalive | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-keepalive-0.51.1/LICENSE-APACHE` |
| cryptography-key-parsing | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-key-parsing-0.51.1/LICENSE-APACHE` |
| cryptography-openssl | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-openssl-0.51.1/LICENSE-APACHE` |
| cryptography-x509 | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-x509-0.51.1/LICENSE-APACHE` |
| cryptography-x509-verification | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | The cryptography developers <cryptography-dev@python.org>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/cryptography-x509-verification-0.51.1/LICENSE-APACHE` |
| find-msvc-tools | 0.1.16 | MIT OR Apache-2.0 | MIT | Copyright (c) 2014 Alex Crichton; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/find-msvc-tools-0.1.16/LICENSE-MIT` |
| foreign-types | 0.3.2 | MIT OR Apache-2.0 | MIT | Steven Fackler <sfackler@gmail.com>; Copyright (c) 2017 The foreign-types Developers; The above copyright notice and this permission notice shall be included in all | `licenses/foreign-types-0.3.2/LICENSE-MIT` |
| foreign-types-shared | 0.1.1 | MIT OR Apache-2.0 | MIT | Steven Fackler <sfackler@gmail.com>; Copyright (c) 2017 The foreign-types Developers; The above copyright notice and this permission notice shall be included in all | `licenses/foreign-types-shared-0.1.1/LICENSE-MIT` |
| heck | 0.5.0 | MIT OR Apache-2.0 | MIT | Copyright (c) 2015 The Rust Project Developers; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/heck-0.5.0/LICENSE-MIT` |
| itoa | 1.0.19 | MIT OR Apache-2.0 | MIT | David Tolnay <dtolnay@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/itoa-1.0.19/LICENSE-MIT` |
| libc | 0.2.191 | MIT OR Apache-2.0 | MIT | Copyright (c) The Rust Project Developers; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/libc-0.2.191/LICENSE-MIT` |
| once_cell | 1.21.4 | MIT OR Apache-2.0 | MIT | Aleksey Kladov <aleksey.kladov@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/once_cell-1.21.4/LICENSE-MIT` |
| openssl | 0.10.82 | Apache-2.0 | Apache-2.0 | Steven Fackler <sfackler@gmail.com>; Copyright 2011-2017 Google Inc. | `licenses/openssl-0.10.82/LICENSE` |
| openssl-macros | 0.1.1 | MIT OR Apache-2.0 | MIT | Copyright (c) 2022 Steven Fackler; The above copyright notice and this permission notice shall be included in all; AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER | `licenses/openssl-macros-0.1.1/LICENSE-MIT` |
| openssl-sys | 0.9.118 | MIT | MIT | Alex Crichton <alex@alexcrichton.com>, Steven Fackler <sfackler@gmail.com>; Copyright (c) 2014 Alex Crichton; The above copyright notice and this permission notice | `licenses/openssl-sys-0.9.118/LICENSE-MIT` |
| pem | 4.0.0 | MIT | MIT | Jonathan Creekmore <jonathan@thecreekmores.org>; Copyright (c) 2016 Jonathan Creekmore; The above copyright notice and this permission notice shall be included in all | `licenses/pem-4.0.0/LICENSE.md` |
| pkg-config | 0.3.34 | MIT OR Apache-2.0 | MIT | Alex Crichton <alex@alexcrichton.com>; Copyright (c) 2014 Alex Crichton; The above copyright notice and this permission notice | `licenses/pkg-config-0.3.34/LICENSE-MIT` |
| portable-atomic | 1.15.0 | Apache-2.0 OR MIT | MIT | The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/portable-atomic-1.15.0/LICENSE-MIT` |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 | MIT | David Tolnay <dtolnay@gmail.com>, Alex Crichton <alex@alexcrichton.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/proc-macro2-1.0.107/LICENSE-MIT` |
| pyo3 | 0.30.1 | MIT OR Apache-2.0 | MIT | PyO3 Project and Contributors <https://github.com/PyO3>; Copyright (c) 2023-present PyO3 Project and Contributors. https://github.com/PyO3; The above copyright notice and this permission notice | `licenses/pyo3-0.30.1/LICENSE-MIT` |
| pyo3-build-config | 0.30.1 | MIT OR Apache-2.0 | MIT | PyO3 Project and Contributors <https://github.com/PyO3>; Copyright (c) 2023-present PyO3 Project and Contributors. https://github.com/PyO3; The above copyright notice and this permission notice | `licenses/pyo3-build-config-0.30.1/LICENSE-MIT` |
| pyo3-ffi | 0.30.1 | MIT OR Apache-2.0 | MIT | PyO3 Project and Contributors <https://github.com/PyO3>; Copyright (c) 2023-present PyO3 Project and Contributors. https://github.com/PyO3; The above copyright notice and this permission notice | `licenses/pyo3-ffi-0.30.1/LICENSE-MIT` |
| pyo3-macros | 0.30.1 | MIT OR Apache-2.0 | MIT | PyO3 Project and Contributors <https://github.com/PyO3>; Copyright (c) 2023-present PyO3 Project and Contributors. https://github.com/PyO3; The above copyright notice and this permission notice | `licenses/pyo3-macros-0.30.1/LICENSE-MIT` |
| pyo3-macros-backend | 0.30.1 | MIT OR Apache-2.0 | MIT | PyO3 Project and Contributors <https://github.com/PyO3>; Copyright (c) 2023-present PyO3 Project and Contributors. https://github.com/PyO3; The above copyright notice and this permission notice | `licenses/pyo3-macros-backend-0.30.1/LICENSE-MIT` |
| quote | 1.0.47 | MIT OR Apache-2.0 | MIT | David Tolnay <dtolnay@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/quote-1.0.47/LICENSE-MIT` |
| self_cell | 1.3.0 | Apache-2.0 OR GPL-2.0-only | Apache-2.0 | Lukas Bergdoll <lukas.bergdoll@gmail.com>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/self_cell-1.3.0/LICENSE-APACHE` |

Note for `self_cell` 1.3.0: Selected Apache-2.0 from Apache-2.0 OR GPL-2.0-only; the GPL-2.0-only option is not relied on.

| shlex | 2.0.1 | MIT OR Apache-2.0 | MIT | comex <comexk@gmail.com>, Fenhl <fenhl@fenhl.net>, Adrian Taylor <adetaylor@chromium.org>, Alex Touchet <alextouchet@outlook.com>, Daniel Parks <dp+git@oxidized.org>, Garrett Berg <googberg@gmail.com>; Copyright (c) 2015 Nicholas Allegra (comex).; The above co | `licenses/shlex-2.0.1/LICENSE-MIT` |
| syn | 2.0.119 | MIT OR Apache-2.0 | MIT | David Tolnay <dtolnay@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/syn-2.0.119/LICENSE-MIT` |
| syn | 3.0.10 | MIT OR Apache-2.0 | MIT | David Tolnay <dtolnay@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/syn-3.0.10/LICENSE-MIT` |
| target-lexicon | 0.13.6 | Apache-2.0 WITH LLVM-exception | Apache-2.0 WITH LLVM-exception | Dan Gohman <sunfish@mozilla.com>; "Licensor" shall mean the copyright owner or entity authorized by; the copyright owner that is granting the License. | `licenses/target-lexicon-0.13.6/LICENSE` |
| unicode-ident | 1.0.27 | (MIT OR Apache-2.0) AND Unicode-3.0 | MIT AND Unicode-3.0 | David Tolnay <dtolnay@gmail.com>; The above copyright notice and this permission notice; SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY | `licenses/unicode-ident-1.0.27/LICENSE-MIT`, `licenses/unicode-ident-1.0.27/LICENSE-UNICODE` |
| vcpkg | 0.2.15 | MIT OR Apache-2.0 | MIT | Jim McGrath <jimmc2@gmail.com>; Copyright (c) 2017 Jim McGrath; The above copyright notice and this permission notice | `licenses/vcpkg-0.2.15/LICENSE-MIT` |

## Status and remaining items

- Corrective work completed: both wheel SBOMs preserved; OpenSSL 4.1.1 provenance and license included; NOTICE check recorded; all 40 Rust components mapped to a selected license with author/copyright and license text; `self_cell` license choice documented.
- Remaining: built-artifact verification of the native extension contents and version (no executable exists in the workspace; F-08); legal review of notices remains part of the release gate. Cryptography functionality and dependencies were not changed.
