# Measurement model

[Русская версия](MODEL.ru.md)

## What Strokk measures

Strokk flattens a copy of the active outline and samples its contour. At each accepted point, a ray leaves the contour perpendicular to the local tangent and crosses the filled nonzero-winding area until it reaches the opposing boundary. The ray length is the physical stroke width.

The original outline is never transformed or edited. Overlapping contours are treated as one filled shape, so internal overlap edges do not become false stroke boundaries.

## Accepted evidence

A sample is accepted only when:

- the starting edge is a true boundary of the filled shape;
- the ray reaches a stable opposing boundary;
- the two local edges are sufficiently parallel;
- neighbouring cross-sections reach the same opposing contour with similar widths;
- the point is not an ambiguous corner, cap, join, or contour transition.

Rejecting uncertain evidence is intentional. Strokk favours missing data over a confident but unstable number.

## Direction

Direction is based on the local contour tangent, modulo 180°. A vertical stem therefore uses a near-horizontal measuring ray.

| Normalized tangent angle | Category |
|---|---|
| 0–<15° or 165–<180° | Horizontal |
| 15–<75° | Diagonal + |
| 75–105° | Vertical |
| >105–<165° | Diagonal − |

For italic masters, Strokk applies the inverse master shear to the tangent used for classification. The physical outline and measuring ray remain unchanged. The gauge shows the physical angle and, for italic masters, the normalized upright-frame angle in parentheses.

## Straight and curved strokes

Strokk compares tangents along a longer arc on both sides of the measured section. Stable local turning separates curved from straight evidence. This distinction remains part of reference fitting even though it is omitted from the compact gauge.

## Reference

Strokk learns recurring widths from up to 160 exported base glyphs in the current master. It prefers Latin, Cyrillic, and Greek letters when the font contains a sufficient set, and uses a broader fallback for small or non-letter fonts.

- Uppercase and lowercase references are learned separately when supported.
- Multiple samples from one glyph do not become multiple independent votes.
- A reference requires evidence from at least three distinct glyphs and at least 20% of contributing glyphs in that category.
- Straight diagonals use angle-local references rather than one broad diagonal average.
- Existing Dimensions values can corroborate a nearby mode but do not replace outline measurements.

## Construction evidence

For A/V/W/X, N/И, K/Ж and related lowercase constructions, Strokk can use sustained centreline runs and independent scanline trajectories to corroborate diagonal roles. This helps with steep or extremely contrasted forms where one leg is too thin to provide a stable physical width sample.

Scanline trajectories are structural evidence only. They never become a substitute width and do not alter the physical measuring ray.

## Tolerance

Tolerance is a user-defined absolute value in font units. It decides only whether a measured width is reported as `OK`, `THINNER`, or `THICKER` relative to the selected reference.

Tolerance does not affect:

- outline sampling;
- measured width;
- learned reference;
- direction or construction classification.

The default is `3`; zero reports every non-zero deviation.

## Known limits

- Optical compensation can be intentional and cannot be inferred from geometry alone.
- A missing accepted sample is not a certificate of correctness.
- Very thin hairlines can support a structural role while remaining below the reliable width floor.
- Unusual alternates, decorative constructions, or directions near category boundaries may need manual judgement.
- The model evaluates a master independently; it does not enforce interpolation consistency across masters.
