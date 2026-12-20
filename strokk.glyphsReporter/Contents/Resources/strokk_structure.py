"""Conservative structural labels on measured, straight centerline runs.

Not a medial-axis solver: uses existing opposed-edge samples, character
construction as a prior, and actual sustained strokes as evidence.
"""
from collections import defaultdict
from math import tan, radians, hypot
from statistics import median
import unicodedata

# Only unequivocal lookalike assignments; preserve case. A design variant
# may be genuinely different, but conservatively still gets just one vote.
# Map the actual letters relevant to this study explicitly rather than
# identifying arbitrary script shapes from their names.
LOOKALIKE = {ord(a):b for a,b in zip("АКМХУакмхуΑΚΜΝΧΥκχ","AKMXYakmxyAKMNXYkx")}
PAIRS = set("AVWXavwx")
BRANCHES = set("KЖkж")
BRIDGES = set("NИи")
CORE = PAIRS | BRANCHES | BRIDGES


def design_identity(ch):
    """Accent families share one vote; Latin/Cyrillic/Greek lookalikes too."""
    if not ch or len(ch)!=1 or not ch.isalpha():
        return None
    root = unicodedata.normalize("NFD", ch)
    base = "".join(c for c in root if not unicodedata.category(c).startswith("M"))
    if len(base)!=1:
        return None
    return base.translate(LOOKALIKE)


def choose_identity(chars):
    ids = {design_identity(c) for c in chars}
    ids.discard(None)
    return next(iter(ids)) if len(ids)==1 else None


def _runs(samples):
    groups=defaultdict(list)
    for s in samples:
        if s["kind"]=="straight":
            groups[s["stroke"]].append(s)
    out=[]
    for group in groups.values():
        if len(group)<4:
            continue
        angle=median(s["axis_angle"] for s in group)
        # Horizontal angles straddle 0/180; they are not candidate stems.
        if group[0]["bucket"]=="H":
            continue
        xs=[s["center"][0] for s in group]
        ys=[s["center"][1] for s in group]
        out.append(dict(samples=group,angle=angle,width=median(s["width"] for s in group),
                        ymin=min(ys),ymax=max(ys),y=median(ys),
                        x=median(xs),span=hypot(max(xs)-min(xs),max(ys)-min(ys))))
    return out


def _annotate_runs(samples, chars, units_per_em=1000):
    """Return enriched samples, preserving original geometry/measurements.

    Only designated cased letter constructions are considered. If sustained
    geometry does not corroborate the prior, nothing is relabeled.
    """
    identity=choose_identity(chars)
    if not identity or not samples:
        return samples
    result=[dict(s,design_identity=identity) for s in samples]
    if identity not in CORE:
        return result
    runs=_runs(result)
    if not runs:
        return result
    scale=units_per_em/1000
    ymin=min(s["center"][1] for s in result)
    ymax=max(s["center"][1] for s in result)
    h=ymax-ymin
    if h < 100*scale:
        return result
    # Short transitions or serif tips can be valid local width samples,
    # but must not supply evidence for a principal diagonal role.
    principal=[r for r in runs if r["ymax"]-r["ymin"]>=max(35*scale,.18*h)
               and r["span"]>=.8*r["width"]]
    diag=[r for r in principal if 15<=r["angle"]<=85 or 95<=r["angle"]<=165]
    vertical=[r for r in principal if abs(r["angle"]-90)<5]
    signs={r["angle"]<90 for r in diag}
    def label(run,role,change_axis=False):
        for s in run["samples"]:
            s["role"]=role
            if change_axis:
                s["structural_direction"]=True
                s["original_bucket"]=s["bucket"]
                s["bucket"]="D+" if run["angle"]<90 else "D-"
                # The reference direction is stable along this straight run.
                s["reference_angle"]=run["angle"]
    if identity in PAIRS and len(signs)==2:
        role="CROSS" if identity in "Xx" else "PAIR"
        for r in diag:
            label(r,role,r["samples"][0]["bucket"]=="V")
    elif identity in BRANCHES and vertical:
        # Contrast-heavy and curved arms (e.g. Literata) may contain only
        # short straight portions. The paired upper/lower structure and
        # upright lane are the corroboration; these diagnostic roles never
        # reclassify their direction or change the numeric reference.
        diag=[r for r in runs
              if (15<=r["angle"]<=85 or 95<=r["angle"]<=165)
              and r["ymax"]-r["ymin"]>=max(35*scale,.075*h)
              and r["span"]>=max(45*scale,.65*r["width"])]
        if len({r["angle"]<90 for r in diag})<2:
            return result
        low=min(r["ymin"] for r in vertical)
        high=max(r["ymax"] for r in vertical)
        middle=(low+high)/2
        upper=[r for r in diag if r["y"]>middle+.07*h and r["ymin"]>=middle-.15*h]
        lower=[r for r in diag if r["y"]<middle-.07*h and r["ymax"]<=middle+.15*h]
        if upper and lower:
            for r in upper:label(r,"ARM UP")
            for r in lower:label(r,"ARM DOWN")
            # Peer readings are diagnostics, never a statistical reference.
            # Only the opposite slope of the same role is comparable here.
            for group in (upper, lower):
                for run in group:
                    peers=[r["width"] for r in group
                           if (r["angle"]<90)!=(run["angle"]<90)]
                    if peers:
                        for sample in run["samples"]:
                            sample["peer_arm_width"]=median(peers)
    elif identity in BRIDGES and vertical and diag:
        # Distinct vertical lanes in the upright frame, not separate fragments
        # of the same slanted stem. Require diagonal centers between them.
        shear=tan(radians(result[0].get("italic_angle",0)))
        lanes=[r["x"]-shear*r["y"] for r in vertical]
        if max(lanes)-min(lanes)>=max(40*scale,.12*h):
            for r in diag:
                x=r["x"]-shear*r["y"]
                if min(lanes)<x<max(lanes):
                    label(r,"BRIDGE")
    return result


def annotate(samples, chars, units_per_em=1000, contours=None):
    """Add contour-lane evidence for the active glyph, if available.

    Master calibration deliberately uses only the existing run model so
    the inferred width references remain unchanged. The additional roles
    are display diagnostics, not new physical measurements.
    """
    result = _annotate_runs(samples, chars, units_per_em)
    if contours and result:
        from strokk_topology import augment
        identity = choose_identity(chars)
        if identity:
            return augment(result, contours, identity, units_per_em)
    return result
