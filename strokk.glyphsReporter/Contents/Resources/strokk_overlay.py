"""Build contour marks from flagged stroke samples without changing classification."""
from collections import defaultdict

from strokk_geometry import classify, DEFAULT_TOLERANCE


def _arc(ring, start, end):
    """Follow flattened contour vertices, including across its starting point."""
    start_point = ring.at(start)
    points = [start_point]
    for cycle in range(int(start / ring.total), int(end / ring.total) + 1):
        offset = cycle * ring.total
        for distance, point in zip(ring.lengths, ring.points):
            if start + 1e-8 < distance + offset < end - 1e-8:
                points.append(point)
    points.append(ring.at(end))
    return points


def highlight_paths(samples, profile, tolerance=DEFAULT_TOLERANCE):
    """Return (status, polyline) pairs, ignoring isolated or ambiguous samples."""
    by_ring = defaultdict(list)
    for sample in samples:
        ref = sample.get('edge_ref')
        if ref is None:
            continue
        ring, distance, spacing = ref
        status = classify(sample, profile, tolerance)[0]
        if status in ('thin', 'thick'):
            by_ring[ring].append((distance, spacing, status, sample['stroke']))

    def adjacent(a, b):
        return a[2:] == b[2:] and 0 < b[0] - a[0] <= min(a[1], b[1]) * 1.05

    output = []
    for ring, marks in by_ring.items():
        marks.sort(key=lambda x: x[0])
        runs = []
        for mark in marks:
            if runs and adjacent(runs[-1][-1], mark):
                runs[-1].append(mark)
            else:
                runs.append([mark])

        if len(runs) > 1:
            wrapped = [(m[0] + ring.total, *m[1:]) for m in runs[0]]
            if adjacent(runs[-1][-1], wrapped[0]):
                runs[-1].extend(wrapped)
                runs.pop(0)
        for run in runs:
            if len(run) >= 2:
                output.append((run[0][2], _arc(ring, run[0][0], run[-1][0])))
    return output


def gauge_lines(sample, profile, tolerance=DEFAULT_TOLERANCE):
    """Compact readout; all stroke categories still participate in classification."""
    status, target, _ = classify(sample, profile, tolerance)
    status_text = {'ok': 'OK', 'thin': 'THINNER', 'thick': 'THICKER',
                   'unknown': 'NO REFERENCE'}

    def number(value, sign=False):
        if not value:
            return '0'
        if round(value, 2) == 0:
            return f"{value:{'+' if sign else ''}.2g}"
        return f"{value:{'+' if sign else ''}.2f}".rstrip('0').rstrip('.')

    width = sample['width']
    lines = [status_text[status]]
    if target is None:
        lines.append(f"W: {number(width)}")
    else:
        lines.extend([f"W: {number(width)} ({number(target)})",
                      f"Δ: {number(width-target, sign=True)}"])

    angle = number(sample['angle'])
    if sample.get("italic_angle"):
        lines.append(f"A: {angle}° ({number(sample['axis_angle'])}°)")
    else:
        lines.append(f"A: {angle}°")

    from textwrap import wrap
    return [part for line in lines
            for part in wrap(line, width=30, break_long_words=False,
                             break_on_hyphens=False)]
