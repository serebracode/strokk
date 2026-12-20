# Strokk

[Русская версия](README.ru.md)

Strokk is a free, open-source stroke-thickness reporter for Glyphs. It measures the physical width of filled outlines, learns recurring widths from the current master, and marks sections that differ from the inferred reference.

Strokk is read-only: it does not edit outlines, metrics, kerning, or Dimensions data.

## Status

- Version: **0.3.7 beta**
- Host: **Glyphs 3.5**
- Glyphs 4: compatibility target, not live-tested yet
- License: **MIT**; the bundled Glyphs SDK loader remains under Apache 2.0
- Price: **free**

## Installation

1. Download or clone this repository.
2. Double-click `strokk.glyphsReporter` and confirm installation in Glyphs.
3. Make sure Python is enabled in **Glyphs → Settings → Addons**.
4. Restart Glyphs.

## Use

1. Open a master in Edit View.
2. Choose **View → Show Strokk**.
3. Let the initial scan finish.

Blue contour marks indicate sections thinner than the reference; orange marks indicate thicker sections. Hold **Option (⌥)** over a measured stroke to inspect it:

```text
THICKER
W: 120 (100)
Δ: +20
A: 89.2°
```

- `W` — measured width; the inferred reference is in parentheses.
- `Δ` — measured width minus reference, in font units.
- `A` — physical stroke angle. On italic masters, the normalized upright-frame angle also appears in parentheses.

The readout uses the system monospaced font. Stroke type remains part of classification but is intentionally omitted from the compact display.

## Tolerance

Right-click in Edit View and choose **Strokk Tolerance…**. The value is an absolute threshold in font units; the default is `3`. A value of `0` reports every non-zero deviation.

Changing tolerance updates the existing overlay without recalibrating the font. Tolerance affects reporting only; it does not change measured geometry or the learned reference.

## Recalibration

Strokk scans a master when it first sees it and keeps that reference fixed while you edit glyphs. Choose **Recalibrate Strokk** from the Edit View context menu when you deliberately want to rebuild the reference.

## Limits

Strokk is an inspection aid, not an optical-correction engine. It skips ambiguous corners, joins, unstable contour pairs, and layers whose flattened outline exceeds the safety limit. A missing mark is not proof that a glyph is correct. Intentional contrast and optical compensation still require a type designer’s judgement.

## Documentation

- [Measurement model](docs/MODEL.md)
- [External validation](docs/VALIDATION.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

## Development

Run the portable test suite:

```sh
python3 -m unittest discover -s tests -v
```

The AppKit smoke tests require macOS with PyObjC (the Glyphs Python environment works):

```sh
python3 tests/appkit_smoke.py
python3 tests/interaction_smoke.py
python3 tests/progress_smoke.py
python3 tests/analysis_smoke.py
```

## License

Strokk source code and documentation are available under the [MIT License](LICENSE). The unchanged Glyphs SDK loader and its bundled license are listed in [third-party notices](THIRD_PARTY_NOTICES.md).
