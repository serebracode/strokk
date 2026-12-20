"""Read-only stroke sampling and master calibration, independent of Glyphs."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from math import atan2, ceil, cos, degrees, floor, hypot, isfinite, radians, sin, tan
from statistics import median


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]


def sub(a, b):
    return (a[0]-b[0], a[1]-b[1])


def unit(v):
    size = hypot(*v)
    return (v[0]/size, v[1]/size) if size else (0., 0.)


def bucket(angle):
    if angle < 15 or angle >= 165:
        return 'H'
    if 75 <= angle <= 105:
        return 'V'
    return 'D+' if angle < 90 else 'D-'


def valid_italic_angle(value):
    """Positive means a right-leaning master (Glyphs convention)."""
    try:
        value = float(value)
    except (ValueError, TypeError):
        return 0.
    return value if isfinite(value) and abs(value) <= 45 else 0.


def axis_angle(angle, italic_angle=0.):
    """Classify in the master frame; never transform the measured ink."""
    if not italic_angle:
        return angle % 180
    theta = radians(angle)
    y = sin(theta)
    x = cos(theta) - tan(radians(italic_angle))*y
    return degrees(atan2(y, x)) % 180


class _Ring:
    def __init__(self, points):
        self.points = []
        for point in points:
            p = tuple(map(float, point))
            if not self.points or hypot(*sub(p, self.points[-1])) > 1e-6:
                self.points.append(p)
        if len(self.points) > 1 and hypot(*sub(self.points[0], self.points[-1])) < 1e-6:
            self.points.pop()
        self.segments = []
        self.lengths = [0.]
        if len(self.points) >= 3:
            for a, b in zip(self.points, self.points[1:] + self.points[:1]):
                v = sub(b, a)
                length = hypot(*v)
                self.segments.append((a, b, v, length))
                self.lengths.append(self.lengths[-1]+length)
        self.total = self.lengths[-1]

    def at(self, s):
        s %= self.total
        # A tiny negative input can round its floating-point remainder up to
        # total, which is the duplicate endpoint beyond the segment array.
        if s >= self.total:
            s = 0.
        i = bisect_right(self.lengths, s)-1
        a, _, v, length = self.segments[i]
        u = (s-self.lengths[i])/length
        return (a[0]+v[0]*u, a[1]+v[1]*u)

    def tangents(self, s, probe):
        p = self.at(s)
        a = unit(sub(p, self.at(s-probe)))
        b = unit(sub(self.at(s+probe), p))
        return unit((a[0]+b[0], a[1]+b[1])), dot(a, b)


def _ray(p, tangent, segments):
    """First ink-to-background transition from a true nonzero-fill boundary.

    Complete paths may contain overlapping contours and transformed components.
    Individual contour edges are not necessarily edges of the filled glyph.
    Group coincident intersections before evaluating the winding on either side.
    """
    nx, ny = -tangent[1], tangent[0]
    tx, ty = tangent
    px, py = p
    if not (nx or ny):
        return None
    eps = 1e-5
    positive, negative = [], []
    at_origin = winding = 0
    for ring, i, segment in segments:
        a, b, v, length = segment
        ax, ay = a[0]-px, a[1]-py
        da = ax*tx+ay*ty
        db = da+v[0]*tx+v[1]*ty
        if not (da <= 0 < db or db <= 0 < da):
            continue
        u = -da/(db-da)
        h = (ax+u*v[0])*nx+(ay+u*v[1])*ny
        sign = 1 if db > da else -1
        if h > eps:
            winding += sign
            positive.append((h, sign, ring, ring.lengths[i]+u*length))
        elif h < -eps:
            negative.append((h, sign, ring, ring.lengths[i]+u*length))
        else:
            at_origin += sign
    left, right = winding + at_origin, winding
    # Internal overlap edges, cancelled opposite-winding paths and tangent
    # contacts do not separate ink from background, so they cannot vote.
    if bool(left) == bool(right):
        return None
    forward = bool(right)
    events = positive if forward else negative
    events.sort(key=lambda hit: abs(hit[0]))
    current = right if forward else left
    i = 0
    while i < len(events):
        h, sign, ring, distance = events[i]
        j, crossing = i+1, sign
        while j < len(events) and abs(events[j][0]-h) <= eps:
            crossing += events[j][1]
            j += 1
        current += -crossing if forward else crossing
        if not current:
            return (h, ring, distance), (nx, ny)
        i = j
    return None


def analyze_glyph(contours, step=12., *, units_per_em=1000, cancelled=None, italic_angle=0.):
    """Sample tangent-aligned opposed edges in closed polylines (nonzero fill)."""
    if not isfinite(step) or step <= 0:
        raise ValueError('step must be positive')
    if not isfinite(units_per_em) or units_per_em <= 0:
        raise ValueError('units_per_em must be positive')
    italic_angle = valid_italic_angle(italic_angle)
    em_scale = units_per_em / 1000.
    step *= em_scale
    rings = [_Ring(points) for points in contours]
    segments = [(ring, i, s) for ring in rings for i, s in enumerate(ring.segments)]
    result, parents = [], []
    grid = defaultdict(list)

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for ring in rings:
        if ring.total < 24 * em_scale:
            continue
        count = max(4, int(ring.total/step))
        spacing = ring.total/count
        probe = min(9. * em_scale, spacing)
        for k in range(count):
            if cancelled is not None and cancelled.is_set():
                return []
            s = (k+.5)*spacing
            p = ring.at(s)
            tangent, bend = ring.tangents(s, probe)
            if bend < cos(radians(28)):
                continue
            ray = _ray(p, tangent, segments)
            if ray is None:
                continue
            match, normal = ray
            if match is None:
                continue
            h, other, t = match
            width = abs(h)
            if width < 3 * em_scale or other.total < 24 * em_scale:
                continue
            opposite, obend = other.tangents(t, min(probe, other.total/8))
            if obend < cos(radians(28)) or abs(dot(tangent, opposite)) < cos(radians(20)):
                continue
            # At junctions a ray often hits a far edge as one short side ends.
            # Test a second slice on both sides to reject unstable pairings.
            safe = True
            for delta in (-probe, probe):
                q = ring.at(s+delta)
                tt, b = ring.tangents(s+delta, probe*.65)
                other_ray = _ray(q, tt, segments) if b >= cos(radians(35)) else None
                if (not other_ray or not other_ray[0] or other_ray[0][1] is not other
                        or abs(abs(other_ray[0][0])-width) > max(3 * em_scale, width*.14)):
                    safe = False
                    break
            if not safe:
                continue
            edge = (p[0]+normal[0]*h, p[1]+normal[1]*h)
            center = ((p[0]+edge[0])*.5, (p[1]+edge[1])*.5)
            angle = degrees(atan2(tangent[1], tangent[0])) % 180
            # A large-radius curve can look straight in short slices. Use
            # a longer tangent baseline for the straight/curve distinction.
            long_probe = step*2.5
            _, long_bend = ring.tangents(s, min(long_probe, ring.total/8))
            _, long_obend = other.tangents(t, min(long_probe, other.total/8))
            if (min(long_bend, long_obend) < cos(radians(30.))
                    or (min(bend, obend) >= cos(radians(1.))
                        and min(long_bend, long_obend) < cos(radians(8.)))):
                continue
            kind = ('straight' if min(long_bend, long_obend) >= cos(radians(3.))
                    else 'curve')
            axes = axis_angle(angle, italic_angle)
            group = bucket(axes)
            i = len(result)
            parents.append(i)
            entry = dict(width=width, angle=angle, axis_angle=axes, italic_angle=italic_angle,
                         kind=kind, bucket=group,
                         center=center, edges=(p, edge), stroke=i,
                         edge_ref=(ring, s, spacing))
            x, y = floor(center[0]/step), floor(center[1]/step)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    for j in grid.get((x+dx,y+dy), ()):
                        known = result[j]
                        if (known['kind'] == kind and known['bucket'] == group
                              and abs(known['width']-width) <= max(4 * em_scale, .18*width)
                              and hypot(*sub(known['center'], center)) <= step*1.65):
                            # Do not join nearby stems which happen to run in parallel.
                            gap = sub(known['center'], center)
                            if abs(dot(gap, normal)) <= max(2.5 * em_scale, width*.14):
                                parents[root(i)] = root(j)
            grid[(x,y)].append(i)
            result.append(entry)
    runs = defaultdict(list)
    for i, sample in enumerate(result):
        sample['stroke'] = root(i)
        runs[sample['stroke']].append(sample)
    reliable = set()
    for i, run in runs.items():
        if len(run) < 2:
            continue
        xs, ys = zip(*(s['center'] for s in run))
        span = hypot(max(xs)-min(xs), max(ys)-min(ys))+step
        # The two ends of a bar can be parallel too. Across those
        # caps the ray measures its length rather than its thickness.
        if median(s['width'] for s in run) <= span*2.5:
            reliable.add(i)
    return [s for s in result if s['stroke'] in reliable]


def _tol(value, minimum=3.):
    return max(minimum, value*.05)


def calibrate(glyph_samples, dimensions=None, *, units_per_em=1000):
    """Learn recurring widths using distinct glyphs, not raw stroke count.

    A second peak must be comparable in support to the primary peak,
    or corroborated by a distinct Dimensions entry. This avoids turning
    a small batch of systematic errors into a second standard.
    """
    if not isfinite(units_per_em) or units_per_em <= 0:
        raise ValueError('units_per_em must be positive')
    em_scale = units_per_em / 1000.
    minimum = 3. * em_scale
    values = defaultdict(list)
    for glyph_index, glyph in enumerate(glyph_samples):
        strokes = defaultdict(list)
        for s in glyph:
            strokes[(s['bucket'], s['kind'], s['stroke'])].append(s['width'])
        for (direction, kind, _), widths in strokes.items():
            values[direction, kind].append((median(widths), glyph_index))
    result = {}
    dimensions = dimensions or {}
    for key in values.keys() | dimensions.keys():
        entries = sorted(values[key])
        options = dimensions.get(key, ())
        if isinstance(options, (int, float)):
            options = (options,)
        options = tuple(d for d in options if isinstance(d, (int,float)) and 0 < d < float('inf'))
        modes = []
        supports = []
        min_support = max(3, ceil(len({g for _, g in entries}) / 5))
        while entries and len(modes) < 2:
            widths = [v for v, _ in entries]
            best = None
            for v in set(widths):
                tolerance = max(2. * em_scale, v*.034)
                lo = bisect_left(widths, v-tolerance)
                hi = bisect_right(widths, v+tolerance)
                cluster = entries[lo:hi]
                # One glyph with several similar stems gets just one vote.
                by_glyph = defaultdict(list)
                for w, g in cluster:
                    by_glyph[g].append(w)
                support = len(by_glyph)
                center = median(median(ws) for ws in by_glyph.values())
                hint_gap = min((abs(center-d) for d in options), default=0.)
                dimension = min(options, key=lambda d: abs(d-center), default=None)
                close_hint = dimension is not None and abs(dimension-center) <= _tol(center, minimum)*.6
                distinct_hint = close_hint and all(abs(dimension-m) > _tol(m, minimum) for m in modes)
                required = min_support if not modes or distinct_hint else max(min_support, ceil(supports[0]*.6))
                if support < required:
                    continue
                rank = (support, -hint_gap, -center)
                if best is None or rank > best[0]:
                    best = (rank, center, dimension if close_hint else center, support)
            if best is None:
                break
            _, center, target, support = best
            modes.append(target)
            supports.append(support)
            entries = [(w, g) for w, g in entries if abs(w-center) > _tol(center, minimum)*1.5]
        result[key] = dict(modes=tuple(modes), support=tuple(supports),
                           min_tolerance=minimum, dimension=options[0] if options else None,
                           dimensions=options,
                           disagreement=bool(modes and options and
                                             all(abs(d-m) > _tol(m, minimum) for d in options for m in modes)))
    return result


# Straight diagonals with different slopes can have intentional differences.
# Use overlapping 10-degree neighborhoods on a 5-degree grid. No broad
# diagonal fallback: an unsupported neighborhood is unknown, not an error.
ANGLE_GRID = {"D+": range(15, 86, 5), "D-": range(95, 166, 5)}
ANGLE_RADIUS = 10.


def diagonal_bin(sample):
    if sample.get("kind") != "straight" or sample.get("bucket") not in ANGLE_GRID:
        return None
    angle = sample.get("reference_angle", sample.get("axis_angle", sample.get("angle")))
    if angle is None:
        return None
    return (sample["bucket"], "straight", min(ANGLE_GRID[sample["bucket"]], key=lambda c: abs(c-angle)))


def diagonal_profiles(glyph_samples, units_per_em):
    # Collapse each straight stroke before selecting neighboring slopes, so
    # a long contour cannot dominate the angle or the width distribution.
    medians = []
    for glyph in glyph_samples:
        runs = defaultdict(list)
        for sample in glyph:
            if diagonal_bin(sample) is not None:
                runs[sample["bucket"], sample["stroke"]].append(sample)
        medians.append([
            dict(bucket=direction, kind="straight", stroke=stroke,
                 width=median(s["width"] for s in group),
                 axis_angle=median(s.get("reference_angle",s.get("axis_angle",s.get("angle"))) for s in group))
            for (direction, stroke), group in runs.items()
        ])
    rows = {}
    for direction, centers in ANGLE_GRID.items():
        key = (direction, "straight")
        for center in centers:
            neighbors = [[s for s in glyph if s["bucket"] == direction and
                          abs(s["axis_angle"]-center) <= ANGLE_RADIUS] for glyph in medians]
            row = calibrate(neighbors, units_per_em=units_per_em).get(key)
            if row and row["modes"]:
                rows[direction, "straight", center] = dict(row, angle_center=center,
                                                         angle_radius=ANGLE_RADIUS)
    return rows


def role_bin(sample):
    """Angle-aware structural reference; fold the two sides for branch arms."""
    role=sample.get("role")
    key=diagonal_bin(sample)
    if not role or key is None:
        return None
    d, kind, center=key
    if role in ("ARM UP","ARM DOWN"):
        # In a branched letter, the upper/lower function can determine
        # contrast more strongly than the sign of a tangent's slope.
        return (role,"ARM",min(center,180-center))
    return (role,d,center)


def structural_profiles(glyph_samples, units_per_em):
    """Experimental role estimator, deliberately inactive in the Reporter."""
    # Deduplicate accent forms and known lookalikes. Each base design votes
    # once even when several encoded variants contain the same construction.
    keys=set()
    by_id=defaultdict(list)
    for glyph in glyph_samples:
        runs=defaultdict(list)
        for s in glyph:
            if s.get("design_identity") and role_bin(s) is not None:
                runs[s["design_identity"], s["role"], s["stroke"]].append(s)
        for (identity,role,stroke), group in runs.items():
            first=group[0]
            key=role_bin(first)
            angle=median(s.get("reference_angle",s["axis_angle"]) for s in group)
            if key[1]=="ARM":
                angle=min(angle,180-angle)
            entry=dict(bucket=first["bucket"],kind="straight",stroke=len(by_id[identity]),
                       width=median(s["width"] for s in group),axis_angle=angle,
                       role=role,role_direction=key[1])
            by_id[identity].append(entry)
            centers=range(15,86,5) if key[1] in ("ARM","D+") else range(95,166,5)
            keys.update((role,key[1],c) for c in centers if abs(angle-c)<=ANGLE_RADIUS)
    result={}
    for role, direction, center in sorted(keys):
        # The synthetic bucket groups comparable arms irrespective of slope.
        selected=[[dict(s,bucket="R") for s in runs
                   if s["role"]==role and s["role_direction"]==direction
                   and abs(s["axis_angle"]-center)<=ANGLE_RADIUS]
                  for runs in by_id.values()]
        row=calibrate(selected,units_per_em=units_per_em).get(("R","straight"))
        if row and row["modes"]:
            result[role,direction,center]=dict(row, angle_center=center,
                angle_radius=ANGLE_RADIUS,role=role,role_direction=direction)
    return result


class ReferenceProfile(dict):
    def __init__(self, base, angular=None, structural=None):
        super().__init__(base)
        self.angular = angular
        self.structural = structural


class MasterProfile(ReferenceProfile):
    """Master-wide defaults with immutable-by-convention case-specific views."""
    def __init__(self, base, by_case, angular=None, structural=None):
        super().__init__(base, angular, structural)
        self.by_case = by_case


def _calibrate_frame(glyph_samples, dimensions, units_per_em, italic_angle):
    # Dimensions can encode a horizontal width for a slanted stem. Without
    # a metric declaration that is not interchangeable with perpendicular
    # ink thickness. Preserve the numbers as informational, not targets.
    raw = dimensions or {}
    deferred = {key: values for key, values in raw.items()
                if italic_angle and key[0] == "V"}
    comparable = {key: values for key, values in raw.items() if key not in deferred}
    profile = calibrate(glyph_samples, comparable, units_per_em=units_per_em)
    for key, values in deferred.items():
        row = profile.setdefault(key, dict(modes=(), support=()))
        row["dimensions"] = (values,) if isinstance(values,(int,float)) else tuple(values)
        row["dimension_unverified"] = True
    return profile


def calibrate_master(glyph_samples, dimensions=None, *, cases=None,
                     case_dimensions=None, units_per_em=1000, angular=True, italic_angle=0., structural=False):
    """Prefer a supported case or angle neighborhood; fall back by category."""
    base = _calibrate_frame(glyph_samples, dimensions, units_per_em, italic_angle)
    angles = diagonal_profiles(glyph_samples, units_per_em) if angular else None
    roles = structural_profiles(glyph_samples, units_per_em) if structural else None
    for row in list(base.values()) + list((angles or {}).values()) + list((roles or {}).values()):
        row['scope'] = 'MASTER'
    by_case = {}
    if cases is not None:
        for case in ('upper', 'lower'):
            group = [samples for samples, label in zip(glyph_samples, cases) if label == case]
            if not group:
                continue
            specific = _calibrate_frame(group, (case_dimensions or {}).get(case),
                                        units_per_em, italic_angle)
            combined = dict(base)
            scope = 'UPPERCASE' if case == 'upper' else 'LOWERCASE'
            for key, row in specific.items():
                if row['modes']:
                    row['scope'] = scope
                    combined[key] = row
            local = None
            if angular:
                local = dict(angles)
                for key, row in diagonal_profiles(group, units_per_em).items():
                    row['scope'] = scope
                    local[key] = row
            local_roles = None
            if structural:
                local_roles = dict(roles)
                for key, row in structural_profiles(group, units_per_em).items():
                    row["scope"] = scope
                    local_roles[key] = row
            by_case[case] = ReferenceProfile(combined, local, local_roles)
    return MasterProfile(base, by_case, angles, roles)


def reference_row(sample, profile):
    roles = getattr(profile, "structural", None)
    if roles is not None:
        key = role_bin(sample)
        if key in roles:
            return roles[key]
    angular = getattr(profile, "angular", None)
    if angular is not None:
        key = diagonal_bin(sample)
        if key is not None:
            return angular.get(key, {})
    return profile.get((sample['bucket'], sample['kind']), {})


DEFAULT_TOLERANCE = 3.0


def valid_tolerance(value):
    """Absolute font-unit threshold; zero is valid, never a fallback."""
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Tolerance must be a finite nonnegative number") from None
    if not isfinite(value) or value < 0:
        raise ValueError("Tolerance must be a finite nonnegative number")
    return value


def classify(sample, profile, tolerance=DEFAULT_TOLERANCE):
    row = reference_row(sample, profile)
    modes = row.get('modes', ())
    if not modes:
        return ('unknown', None, None)
    width = sample['width']
    target = min(modes, key=lambda m: abs(width-m))
    tolerance = valid_tolerance(tolerance)
    status = ('ok' if abs(width-target) <= tolerance
              else 'thin' if width < target else 'thick')
    return status, target, tolerance
