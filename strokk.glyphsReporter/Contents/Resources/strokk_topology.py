"""Independent nonzero-fill scanline lane evidence in the upright frame.

This module only corroborates diagnostic roles on existing measurements.
It never creates a width reading or changes physical or reference geometry.
"""
from math import atan2, degrees, log, tan, radians
from statistics import median


def intervals(contours, y):
    """Horizontal nonzero-fill cross-section, half-open crossing convention."""
    events = []
    for ring in contours:
        for (x1,y1),(x2,y2) in zip(ring, ring[1:]+ring[:1]):
            if y1 <= y < y2 or y2 <= y < y1:
                x = x1 + (x2-x1)*(y-y1)/(y2-y1)
                events.append((x, 1 if y2>y1 else -1))
    events.sort()
    fill=0; start=None; result=[]; i=0
    while i<len(events):
        x,d=events[i];i+=1
        while i<len(events) and abs(events[i][0]-x)<1e-6:
            d+=events[i][1];i+=1
        old=fill;fill+=d
        if not old and fill:start=x
        elif old and not fill and start is not None and x-start>1e-6:
            result.append((start,x));start=None
    return result


def trace(contours, upm=1000, slant=0):
    """Stable lanes from mutually unambiguous consecutive ink sections."""
    if not contours or not any(contours): return [],0,0
    scale=upm/1000; shear=tan(radians(slant))
    rings=[tuple((x-shear*y,y) for x,y in c) for c in contours if len(c)>=3]
    if not rings:return [],0,0
    lo=min(y for c in rings for _,y in c); hi=max(y for c in rings for _,y in c)
    h=hi-lo
    if h<100*scale:return [],lo,hi
    dy=max(9*scale,h/48)
    count=int(.78*h/dy)+1
    tracks=[]; active=[]
    for n in range(count):
        y=lo+.11*h+n*dy
        current=[(y,(a+b)*.5,b-a) for a,b in intervals(rings,y)]
        # Matching is one-to-one; ambiguity at joins starts new fragments.
        candidates=[]
        for i,t in enumerate(active):
            y0,x0,w0=t[-1]
            slope=(x0-t[-2][1])/(y0-t[-2][0]) if len(t)>1 else 0
            pred=x0+max(-3,min(3,slope))*dy
            for j,(_,x,w) in enumerate(current):
                ratio=max(w/w0,w0/w)
                if ratio>2.2 or abs(x-x0)>max(3.2*dy,.45*(w+w0)+dy):continue
                dist=abs(x-pred)/max(dy,.25*(w+w0))
                cost=dist+.45*abs(log(w/w0))
                if cost<2.8:candidates.append((cost,i,j))
        by_i={};by_j={}
        for cost,i,j in sorted(candidates):
            by_i.setdefault(i,[]).append((cost,j));by_j.setdefault(j,[]).append((cost,i))
        matched={};used=set()
        for i,opts in by_i.items():
            cost,j=opts[0]; back=by_j[j]
            if back[0][1]!=i:continue
            if len(opts)>1 and opts[1][0]-cost<.28:continue
            if len(back)>1 and back[1][0]-cost<.28:continue
            matched[i]=j;used.add(j)
        nxt=[]
        for i,t in enumerate(active):
            if i in matched:t.append(current[matched[i]]);nxt.append(t)
        for j,p in enumerate(current):
            if j not in used:t=[p];tracks.append(t);nxt.append(t)
        active=nxt
    lanes=[]
    for t in tracks:
        if len(t)<4:continue
        y0,x0,_=t[0];y1,x1,_=t[-1]
        span=y1-y0
        if span<max(35*scale,.12*h):continue
        # Central secants rather than noisy individual contour derivatives.
        slopes=[(b[1]-a[1])/(b[0]-a[0]) for a,b in zip(t,t[2:])]
        slope=median(slopes)
        angle=degrees(atan2(1,slope))
        # A long trajectory with a reversal is not a single diagonal stem.
        directional=sum(slope*s>0 for s in slopes)/len(slopes) if abs(slope)>.07 else 0
        lanes.append(dict(points=t,ymin=y0,ymax=y1,angle=angle,slope=slope,
                          span=span,coherence=directional,width=median(p[2] for p in t),
                          intercept=median(p[1]-slope*p[0] for p in t),
                          x=median(p[1] for p in t)))
    return lanes,lo,hi


def _x(lane,y):
    # Robust line of the whole lane, used only to corroborate construction.
    return lane["intercept"]+lane["slope"]*y


def _cross(a,b):
    if abs(a["slope"]-b["slope"])<.05:return None
    y=(_x(b,0)-_x(a,0))/(a["slope"]-b["slope"])
    return y


def _diagonal(lane,h):
    return (lane["span"]>=.18*h and lane["coherence"]>=.80
            and (15<=lane["angle"]<=85 or 95<=lane["angle"]<=165)
            and median(abs(p[1]-_x(lane,p[0])) for p in lane["points"])<=.035*h)


def _vertical(lane,h):
    return lane["span"]>=.23*h and abs(lane["angle"]-90)<=5


def roles_for_lanes(lanes,lo,hi,identity):
    """Character prior + witnessed lane crossings; never a width estimator."""
    h=hi-lo
    if not h or not identity:return []
    diagonals=[l for l in lanes if _diagonal(l,h)]
    verticals=[l for l in lanes if _vertical(l,h)]
    labels={}
    # Lowercase a is not a miniature A. Leave it unclassified.
    if identity in "AVWXvwx":
        for i,a in enumerate(diagonals):
            for b in diagonals[i+1:]:
                if a["slope"]*b["slope"]>=0:continue
                y=_cross(a,b)
                if y is None:continue
                # A/V have a distinct apex; W has joins on both boundaries,
                # X intersects in the body. Permit limited extrapolation.
                if identity=="A": valid=lo+.65*h<=y<=hi+.35*h
                elif identity in "Vv": valid=lo-.35*h<=y<=lo+.35*h
                elif identity in "Ww":valid=lo-.35*h<=y<=lo+.35*h or lo+.65*h<=y<=hi+.35*h
                else:valid=lo+.22*h<=y<=lo+.78*h
                if not valid:continue
                if any(max(l["ymin"]-y,y-l["ymax"],0)>.48*h for l in (a,b)):continue
                role="CROSS" if identity in "Xx" else "PAIR"
                labels[id(a)]=(a,role);labels[id(b)]=(b,role)
    elif identity in "KЖkж":
        # Broken upright fragments can collectively witness one upright lane.
        for anchor in verticals:
            peers=[l for l in verticals if abs(_x(l,(lo+hi)/2)-_x(anchor,(lo+hi)/2))<.055*h]
            if max(l["ymax"] for l in peers)-min(l["ymin"] for l in peers)<.40*h:continue
            for i,a in enumerate(diagonals):
                for b in diagonals[i+1:]:
                    if a["slope"]*b["slope"]>=0:continue
                    y=_cross(a,b)
                    if y is None or not lo+.22*h<=y<=lo+.78*h:continue
                    if any(max(l["ymin"]-y,y-l["ymax"],0)>.23*h for l in (a,b)):continue
                    upper,lower=sorted((a,b),key=lambda l:(l["ymin"]+l["ymax"])/2,reverse=True)
                    uy=(upper["ymin"]+upper["ymax"])/2
                    ly=(lower["ymin"]+lower["ymax"])/2
                    if uy<y+.06*h or ly>y-.06*h:continue
                    if upper["ymin"]<y-.12*h or lower["ymax"]>y+.12*h:continue
                    ux=_x(upper,uy)-_x(anchor,uy)
                    lx=_x(lower,ly)-_x(anchor,ly)
                    if ux*lx<=0 or min(abs(ux),abs(lx))<.045*h:continue
                    if abs(_x(a,y)-_x(anchor,y))>.36*h:continue
                    labels[id(upper)]=(upper,"ARM UP")
                    labels[id(lower)]=(lower,"ARM DOWN")
    elif identity in "NИи":
        for i,a in enumerate(verticals):
            for b in verticals[i+1:]:
                if min(a["ymax"],b["ymax"])-max(a["ymin"],b["ymin"])<.20*h:continue
                if abs(_x(a,(lo+hi)/2)-_x(b,(lo+hi)/2))<.13*h:continue
                for l in diagonals:
                    if l["span"]<.28*h:continue
                    y1,y2=_cross(l,a),_cross(l,b)
                    if y1 is None or y2 is None:continue
                    if min(y1,y2)<lo-.25*h or max(y1,y2)>hi+.25*h:continue
                    ym=(l["ymin"]+l["ymax"])/2
                    if min(_x(a,ym),_x(b,ym))<_x(l,ym)<max(_x(a,ym),_x(b,ym)):
                        labels[id(l)]=(l,"BRIDGE")
    return list(labels.values())


def match(sample, labelled, upm=1000):
    """Corroborate a genuinely sampled center with a traced lane.
    
    Never synthesize a measurement from a horizontal interval.
    """
    from bisect import bisect_right
    x,y=sample["center"]
    scale=upm/1000; x-=tan(radians(sample.get("italic_angle",0)))*y
    hits=[]
    if not sample["bucket"].startswith("D"):return None
    for lane,role in labelled:
        points=lane["points"]
        if not points[0][0]<=y<=points[-1][0]:continue
        i=min(len(points)-2,max(0,bisect_right([p[0] for p in points],y)-1))
        a,b=points[i],points[i+1]
        f=(y-a[0])/(b[0]-a[0])
        center=a[1]+f*(b[1]-a[1]); w=a[2]+f*(b[2]-a[2])
        local=degrees(atan2(b[0]-a[0],b[1]-a[1]))
        diff=abs((sample["axis_angle"]-local+90)%180-90)
        if diff>16 or abs(x-center)>max(4*scale,.24*w):continue
        # The local slope must corroborate its lane's sign.
        if (sample["axis_angle"]<90)!=(lane["angle"]<90):continue
        score=abs(x-center)/max(4*scale,.24*w)+diff/16
        hits.append((score,role,lane))
    hits.sort(key=lambda hit:hit[0])
    if not hits:return None
    if len(hits)>1 and hits[1][0]-hits[0][0]<.35:return None
    return hits[0][1],hits[0][2]


def augment(samples,contours,identity,upm=1000):
    if not samples or not contours or not identity or identity not in "AVWXvwxKЖkжNИи":return samples
    lanes,lo,hi=trace(contours,upm,samples[0].get("italic_angle",0))
    labelled=roles_for_lanes(lanes,lo,hi,identity)
    if not labelled:return samples
    # Match each sample, then require sustained support from the *same*
    # measured run and same lane. Isolated hits are not a structural role.
    groups={}
    for i,s in enumerate(samples):
        if s.get("role"):continue
        found=match(s,labelled,upm)
        if found:
            role,lane=found
            groups.setdefault((s["stroke"],role,id(lane)),[]).append(i)
    for (_,role,_),indices in groups.items():
        ys=[samples[i]["center"][1] for i in indices]
        if len(indices)<3 or max(ys)-min(ys)<max(18*upm/1000,.035*(hi-lo)):continue
        for i in indices:
            samples[i]["role"]=role
            samples[i]["role_evidence"]="LANE"
    return samples
