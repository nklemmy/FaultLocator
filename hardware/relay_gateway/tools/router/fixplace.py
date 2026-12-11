import pcbnew, math, sys
M = 1e6
b = pcbnew.LoadBoard('base.kicad_pcb')
FP = lambda r: next(f for f in b.GetFootprints() if f.GetReference() == r)
mm = lambda v: int(round(v * M))

keep = []
for i in range(b.GetAreaCount()):
    z = b.GetArea(i)
    if z.GetIsRuleArea():
        bb = z.GetBoundingBox(); keep.append([bb.GetX() / M, bb.GetY() / M, bb.GetRight() / M, bb.GetBottom() / M])
U3BOX = [100.0, 51.5, 120.0, 78.25]

def crt(fp):
    if fp.GetReference() == 'U3': return list(U3BOX)
    s = fp.GetCourtyard(pcbnew.F_CrtYd)
    if s.OutlineCount() == 0: s = fp.GetCourtyard(pcbnew.B_CrtYd)
    if s.OutlineCount() == 0: bb = fp.GetBoundingBox(False, False)
    else: bb = s.BBox()
    return [bb.GetX() / M, bb.GetY() / M, bb.GetRight() / M, bb.GetBottom() / M]

def fanout(fp):
    items = set(); pads = list(fp.Pads())
    def inpad(pt): return any(p.HitTest(pt) for p in pads)
    trk = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and (inpad(t.GetStart()) or inpad(t.GetEnd()))]
    ends = set()
    for t in trk: items.add(t); ends.add((t.GetStart().x, t.GetStart().y)); ends.add((t.GetEnd().x, t.GetEnd().y))
    for v in b.GetTracks():
        if v.GetClass() == 'PCB_VIA':
            p = v.GetPosition()
            if (p.x, p.y) in ends or inpad(p): items.add(v)
    return list(items)

def ov(a, c, m=0.1):
    return not (a[2] + m <= c[0] or c[2] + m <= a[0] or a[3] + m <= c[1] or c[3] + m <= a[1])


def free(fp, dx, dy, others, fan, fixedvias):
    c = crt(fp); c = [c[0] + dx, c[1] + dy, c[2] + dx, c[3] + dy]
    if c[0] < 50.5 or c[1] < 50.5 or c[2] > 169.5 or c[3] > 139.5: return False
    if any(ov(c, k, 0.0) for k in keep): return False
    if any(ov(c, o) for o in others): return False
    if any(c[0] - 0.45 < vx < c[2] + 0.45 and c[1] - 0.45 < vy < c[3] + 0.45 for vx, vy in fixedvias): return False
    # moved fanout vias must stay clear of other courtyards' pads roughly and other vias
    for it in fan:
        if it.GetClass() == 'PCB_VIA':
            p = it.GetPosition(); x = p.x / M + dx; y = p.y / M + dy
            pt = [x - 0.4, y - 0.4, x + 0.4, y + 0.4]
            if any(ov(pt, o, 0.0) for o in others): return False
            if any(math.hypot(x - vx, y - vy) < 0.9 for vx, vy in fixedvias): return False
    return True

def move(ref, prefer=None, rmax=10.0, target=None, force=None):
    fp = FP(ref)
    if target is not None or force is not None:
        fan0 = fanout(fp)
        if force is not None: d = force
        else: d = (target[0] - fp.GetPosition().x / M, target[1] - fp.GetPosition().y / M)
        v = pcbnew.VECTOR2I(mm(d[0]), mm(d[1])); fp.Move(v)
        for it in fan0: it.Move(v)
        if force is not None: print('forced', ref, d); return
    fan = fanout(fp); fanset = set(id(x) for x in fan)
    others = [crt(o) for o in b.GetFootprints() if o.GetReference() != ref and not o.GetReference().startswith('H') or (o.GetReference().startswith('H') and o.GetReference() != ref)]
    others = [crt(o) for o in b.GetFootprints() if o.GetReference() != ref]
    fixedvias = [(v.GetPosition().x / M, v.GetPosition().y / M) for v in b.GetTracks() if v.GetClass() == 'PCB_VIA' and v not in fan]
    best = None
    step = 0.25
    for rr in range(1, int(rmax / step) + 1):
        cands = []
        for k in range(-rr, rr + 1):
            for dx, dy in ((k, -rr), (k, rr), (-rr, k), (rr, k)):
                cands.append((dx * step, dy * step))
        cands = sorted(set(cands), key=lambda d: (math.hypot(*d) if prefer is None else math.hypot(d[0] - prefer[0], d[1] - prefer[1])))
        for dx, dy in cands:
            if free(fp, dx, dy, others, fan, fixedvias): best = (dx, dy); break
        if best: break
    if not best: print('NO SPOT', ref); return
    v = pcbnew.VECTOR2I(mm(best[0]), mm(best[1]))
    fp.Move(v)
    for it in fan: it.Move(v)
    print('moved', ref, best, 'with', len(fan), 'fanout items')

for a in sys.argv[1:]:
    if '@' in a:
        r, d = a.split('@'); move(r, force=tuple(map(float, d.split(','))))
    elif '=' in a:
        r, d = a.split('='); move(r, target=tuple(map(float, d.split(','))))
    else: move(a)
# MICROSD_VIA: move J5 pad-10 ground via out of the socket keepout
for t in b.GetTracks():
    if t.GetNetname() == 'GND':
        if t.GetClass() == 'PCB_VIA' and abs(t.GetPosition().x - mm(110.125)) < 1000 and abs(t.GetPosition().y - mm(92.775)) < 1000:
            t.SetPosition(pcbnew.VECTOR2I(mm(108.05), mm(92.775)))
        elif t.GetClass() == 'PCB_TRACK' and abs(t.GetEnd().x - mm(110.125)) < 1000 and abs(t.GetEnd().y - mm(92.775)) < 1000:
            t.SetEnd(pcbnew.VECTOR2I(mm(108.05), mm(92.775)))
ds = b.GetDesignSettings(); ds.m_MinThroughDrill = mm(0.2)
b.Save('placed.kicad_pcb')
