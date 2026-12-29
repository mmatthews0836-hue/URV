# Skia C++ contents of mtdxpdf 0.4.0 (`dxpdf/_native.pyd`)

## Provenance and source

- Package provenance: `mtdxpdf` 0.4.0 is published on PyPI by user `MtRick` from `github.com/mtt-mtt/dxpdf-mt` at commit `68fef23c0f564418c67805281ede7d3189f39bb4` (sdist SHA-256 `961878866e6c1b905d896903200b77fb1c5fee25e749f925768949ca9f496068`). The fork keeps the upstream MIT `LICENSE` (`Copyright (c) 2026 nerdy.pro`). Upstream owner nerdy.pro replied on 2026-12-29 that mtdxpdf is a fork of dxpdf, not theirs. No request was sent to the fork maintainer; technical verification below uses public source, the published Windows prebuilt archive, and the installed wheel.
- The wheel SBOM (`../sboms/dxpdf.cyclonedx.json`) lists `skia-safe` 0.93.1, `skia-bindings` 0.93.1, and `skia-svg-macros` 0.1.0 as MIT-licensed Rust crates. It does not itemize the Skia C++ library that `skia-bindings` compiles or links.
- `skia-bindings` 0.93.1 metadata names Skia `m145-0.92.0`; rust-skia commit `319323662b1685a112f5459850463271d984b156` identifies its Skia submodule as `chrome/m145`. The local `LICENSE.txt` comes from `rust-skia/skia` branch `m145-0.92.0`.
- mtdxpdf source `Cargo.toml` (commit `68fef23c...`) declares `skia-safe` 0.93 with features `embed-freetype`, `textlayout`, and `svg`; on Windows it adds `gl` (comment: the published 0.93.1 SVG archive for Windows is keyed with GL). Default features are `binary-cache`, `embed-icudtl`, and `pdf`. `Cargo.lock` locks `skia-safe` and `skia-bindings` at 0.93.1.
- The Windows job in `.github/workflows/python.yml` at commit `68fef23c...` runs `maturin --release --out dist --features python` with no `SKIA_*` environment variables.
- **Windows FreeType correction:** rust-skia `skia-bindings/build_support/platform/windows.rs` defines `uses_freetype() -> false` and removes `embed-freetype` before computing the prebuilt archive key. `config.rs` therefore sets `skia_use_freetype=false` on Windows MSVC; Windows text uses system DirectWrite/DirectWrite font APIs (binary paths include `SkFontMgr_win_dw.cpp`). FreeType is not compiled into the Windows Skia archive or wheel.

## Prebuilt Skia archive evidence

- Exact Windows prebuilt key from rust-skia source (commit `319323662b1685a112f5459850463271d984b156`, tag `0.93.1`): `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout`.
- URL: `https://github.com/rust-skia/skia-binaries/releases/download/0.93.1/skia-binaries-319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout.tar.gz` (HTTP 200).
- Archive: 23,635,629 bytes; SHA-256 `a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3`; 14 entries. `key.txt` equals the key above; `tag.txt` is `0.93.1`; `LICENSE_SKIA` has SHA-256 `138ca93b23032de20f9ec3838e3bec7120bbb16a791b2bf02e4ba469e0bab558` and is normalized-equal to local `LICENSE.txt` (raw SHA-256 `5f787c1d...`; CRLF vs LF).
- `icudtl.dat`: 10,468,208 bytes; SHA-256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`. The full file is embedded byte-for-byte in installed `dxpdf/_native.pyd` (SHA-256 `aa66e2dc75d17b2655bbc649c3073fe0c9577323e6901440b71d7ddd20feb6cf`; 42,271,744 bytes) at offset `0x1bee448`.
- Prebuilt static library members include only Skia in-tree modules (`skcms`, `skparagraph`, `skresources`, `skshaper`, `skunicode_core`, `skunicode_icu`, `svg`, PDF, and Ganesh/GL) plus these `third_party/externals` directories: `expat`, `harfbuzz`, `icu`, `libjpeg-turbo`, `libpng`, `wuffs`, and `zlib`. No FreeType, libwebp, Brotli C++, ANGLE, Vulkan, D3D, EGL, X11, fontconfig, WOFF2, DNG SDK, or XPS objects are in the prebuilt archive libs.
- Third-party versions confirmed from pinned source and binary strings: Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2 (`icudt74l`), libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1-motley. Skia is `m145-0.92.0`; rust-skia is 0.93.1.
- Binary corroboration: the PE AMD64 imports only system/runtime DLLs (no Skia or FreeType DLL); Skia is statically linked. 2,812 strings are shared between prebuilt `skia.lib` and `_native.pyd`; RTTI namespaces are `icu`, `std`, and `woff2` (the `woff2` C++ code comes from `woofwoof`/`fontcull`, not Skia); no FreeType strings are present. No full reproducible build was run; the exact embedded ICU data, archive key, feature configuration, and string evidence agree, but this is not a complete byte-for-byte binary proof.
- WOFF2 C++ in the native extension comes from Rust crate `woofwoof` 1.0.2 (pulled by `fontcull`'s default `woff2` feature), not from Skia. Its license is `../licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt`.

## License and notice files included

- `LICENSE.txt` - Skia BSD-3-Clause license (rust-skia/skia branch `m145-0.92.0`; normalized-equal to prebuilt archive `LICENSE_SKIA`).
- `licenses/` - license texts for Skia third-party components: FreeType FTL, HarfBuzz MIT, ICU Unicode License v3, Expat MIT, libjpeg-turbo IJG + BSD-3-Clause (LICENSE.md and README.ijg), libpng, zlib, and Wuffs Apache-2.0. The FreeType FTL notice is retained conservatively even though Windows MSVC strips FreeType and the prebuilt archive and binary contain no FreeType code; the other notices correspond to externals present in the prebuilt archive.
- The included notices cover the Skia components identified from public source, the published Windows prebuilt archive, and the installed binary. No additional Skia-bundled third-party component was identified.

## Status

- F-03 technical notice and composition work is complete for the current source inventory. No fork-maintainer confirmation is pending: the exact prebuilt archive key, source configuration, embedded `icudtl.dat`, and binary strings match public evidence.
- Candidate-001 (2026-12-29): `dxpdf/_native.pyd` SHA-256 `aa66e2dc...` and embedded SBOM hash `8cba4249...` match locked inputs; its frozen notice snapshot predates this update and does not contain the WOFF2 license or the completed F-02 Qt set. The next build must regenerate and embed the current notices (F-08).
- Legal review remains open. This note is technical evidence, not legal advice. F-03 remains PARTIALLY RESOLVED only for legal review.
