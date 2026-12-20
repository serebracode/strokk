# External validation

[Русская версия](VALIDATION.ru.md)

Strokk was developed against external, open font families rather than the author’s own typefaces. The evaluated pool included text and display serifs, sans serifs, monospaced designs, italics, Cyrillic, variable axes, optical-size extremes, and high-contrast constructions.

Representative families included ParaType styles, Literata, Spectral, STIX Two Text, Gentium, Lora, Cormorant, Playfair 2.2, Newsreader, Bodoni Moda, Libre Baskerville, Fraunces, Alegreya, and Source Serif.

No font binaries or user-authored outlines are included in this repository.

## Main validation stages

### Basic calibration

The initial fixed-font study used 57 external styles and 1,502 held-out probes. Case-specific letter calibration produced the strongest aggregate agreement of the tested reference strategies. This established separate uppercase/lowercase references with master fallback.

### Slant and diagonal classification

Italic-frame normalization and angle-local diagonal references were tested on the same external cohort. The study showed that inverse-shear classification materially changes steep italic assignments, but that local-angle references do not improve every family uniformly.

### Construction-aware diagonals

A stricter leave-one-design-out benchmark tested A/V/W/X, N/И, K/Ж and related lowercase constructions. The construction model improved agreement over the fixed-axis model while exposing unrecognized constructions instead of silently counting them as correct. Role-specific numerical standards were rejected because the available independent support was too sparse.

### Serif extension

The pool was expanded to **147 external style/axis instances**, including extreme optical sizes and high-contrast italics.

- 2,033 eligible construction glyph/instance combinations
- 10,253 matched orientation probes
- zero reported geometry exceptions in the complete run
- 1,375/2,033 constructions recognized by the run-based model
- 1,594/2,033 recognized after independent contour-lane evidence was added

The recognition change from **67.6% to 78.4%** is coverage, not expert-labelled optical accuracy.

## What these numbers mean

The benchmarks compare measurements with an inferred geometric reference. They test consistency, held-out agreement, structural coverage, and failure behaviour. They do **not** prove that every warning corresponds to an optical mistake or designer intent.

The following are deliberately reported separately:

- whether a requested geometric feature was measured;
- whether a structural role was recognized;
- whether a reliable reference existed;
- whether the measured width fell inside the reporting tolerance.

## Current regression suite

Version 0.3.7 has 47 automated tests covering geometry, fill unions, UPM scaling, case-specific calibration, italic normalization, angle-local references, structural roles, topology evidence, tolerance boundaries, saved preferences, cache reclassification, Option interaction, and asynchronous stale-result rejection.

AppKit smoke tests additionally cover outline conversion, progress UI, monospaced readout, native modifier handling, Space preview/pan, and active-glyph analysis. A live Glyphs 3 check remains distinct from automated testing; Glyphs 4 live testing is deferred.

## Why the raw research folder was removed

Earlier revisions contained intermediate scripts and CSV exports tied to external font pools that are not redistributed. They were useful during model development but were not self-contained public fixtures. The public repository keeps the model, summarized evidence, test suite, and limitations; the raw artifacts are preserved separately in a private development archive.
