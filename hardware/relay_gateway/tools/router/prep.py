import pcbnew, numpy as np, pickle, sys
from matplotlib.path import Path

G = 0.05; X0 = 50.0; Y0 = 50.0
W = int(round(120 / G)) + 1; H = int(round(90 / G)) + 1; N = W * H
CLR = 0.15; MARG = 0.05; QH = 0.10
INFL = CLR + MARG + QH
M = 1e6

WIDTH = {}
for n in ['VIN_RAW', 'VIN_F', 'VIN', '+5V', 'SW_3V3', 'SW_3V8', 'SW_5V', 'VBUS']: WIDTH[n] = 0.6
for n in ['+3V3A', 'VDD_EXT', 'CHASSIS', 'VCC_3V3', 'VCC_3V8', 'USIM_VDD']: WIDTH[n] = 0.4
for n in ['ANT_MAIN', 'ANT_MAIN_MOD']: WIDTH[n] = 0.35

b = pcbnew.LoadBoard(sys.argv[1])
own1 = np.full(2 * N, -1, np.int32); own2 = np.full(2 * N, -1, np.int32)
padc = np.full(2 * N, -1, np.int32)
gx = X0 + np.arange(W) * G; gy = Y0 + np.arange(H) * G

netnames = sorted({p.GetNetname() for fp in b.GetFootprints() for p in fp.Pads()} |
                  {t.GetNetname() for t in b.GetTracks()})
netnames = [n for n in netnames if n]
nid = {n: i for i, n in enumerate(netnames)}

def outlines(ps):
    res = []
    for i in range(ps.OutlineCount()):
        ch = ps.Outline(i)
        pts = np.array([(ch.CPoint(j).x / M, ch.CPoint(j).y / M) for j in range(ch.PointCount())])
        if len(pts) >= 3: res.append(pts)
    return res

def cells_in(pts):
    x0, y0 = pts.min(0); x1, y1 = pts.max(0)
    i0 = max(0, int(np.floor((x0 - X0) / G))); i1 = min(W - 1, int(np.ceil((x1 - X0) / G)))
    j0 = max(0, int(np.floor((y0 - Y0) / G))); j1 = min(H - 1, int(np.ceil((y1 - Y0) / G)))
    if i1 < i0 or j1 < j0: return np.zeros(0, np.int64)
    XX, YY = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
    P = np.c_[X0 + XX.ravel() * G, Y0 + YY.ravel() * G]
    m = Path(pts).contains_points(P)
    return (YY.ravel()[m] * W + XX.ravel()[m]).astype(np.int64)

def own(idx, k):
    if len(idx) == 0: return
    if k == -3: own1[idx] = -3; return
    a = own1[idx]; bb = own2[idx]
    s1 = a == -1
    own1[idx[s1]] = k
    rest = ~s1 & (a != k) & (bb != k) & (a != -3)
    s2 = rest & (bb == -1)
    own2[idx[s2]] = k
    s3 = rest & (bb != -1)
    own1[idx[s3]] = -3

def poly_of(item, layer, infl):
    ps = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(ps, layer, int(infl * M), int(0.005 * M))
    return outlines(ps)

def circle(cx, cy, r):
    t = np.linspace(0, 2 * np.pi, 33)
    return np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]

LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
pads = []; padnet = []; pcl = []; pcs = [0]; pcx = []; pcy = []; padinfo = []
for fp in b.GetFootprints():
    for p in fp.Pads():
        net = p.GetNetname(); k = nid[net] if net else -3
        pid = len(pads); pads.append(p); padnet.append(k if k >= 0 else -9)
        cl = []
        for li, L in enumerate(LAY):
            if not p.IsOnLayer(L): continue
            for pts in poly_of(p, L, INFL):
                own(cells_in(pts) + li * N, k)
            # interior (shrunk) for targets
            ps = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(ps, L, 0, int(0.005 * M))
            ps.Inflate(int(-0.03 * M), 16)
            inside = np.concatenate([cells_in(pts) for pts in outlines(ps)] or [np.zeros(0, np.int64)])
            if len(inside) == 0:
                c = p.GetPosition(); inside = np.array([int(round((c.y / M - Y0) / G)) * W + int(round((c.x / M - X0) / G))])
            padc[inside + li * N] = pid
            cl.extend((inside + li * N).tolist())
        if p.GetDrillSizeX() > 0:
            c = p.GetPosition(); r = max(p.GetDrillSizeX(), p.GetDrillSizeY()) / 2 / M
            for li in range(2): own(cells_in(circle(c.x / M, c.y / M, r + INFL + 0.1)) + li * N, k)
        c = p.GetPosition()
        pcx.append(int(round((c.x / M - X0) / G))); pcy.append(int(round((c.y / M - Y0) / G)))
        pcl.extend(cl); pcs.append(len(pcl))
        padinfo.append((fp.GetReference(), p.GetNumber(), net))

def capsule(ax, ay, bx, by, r):
    d = np.hypot(bx - ax, by - ay); ang = np.arctan2(by - ay, bx - ax)
    t1 = np.linspace(ang + np.pi / 2, ang + 3 * np.pi / 2, 17); t2 = t1 + np.pi
    return np.r_[np.c_[ax + r * np.cos(t1), ay + r * np.sin(t1)], np.c_[bx + r * np.cos(t2), by + r * np.sin(t2)]]

for t in b.GetTracks():
    k = nid[t.GetNetname()]
    if t.GetClass() == 'PCB_VIA':
        c = t.GetPosition(); pts = circle(c.x / M, c.y / M, t.GetWidth() / 2 / M + INFL)
        for li in range(2): own(cells_in(pts) + li * N, k)
        continue
    a = t.GetStart(); e2 = t.GetEnd()
    pts = capsule(a.x / M, a.y / M, e2.x / M, e2.y / M, t.GetWidth() / 2 / M + INFL)
    for li, L in enumerate(LAY):
        if t.IsOnLayer(L): own(cells_in(pts) + li * N, k)

zl = [b.GetArea(i) for i in range(b.GetAreaCount())]
for fp in b.GetFootprints(): zl += [z for z in fp.Zones()]
for z in zl:
    if not z.GetIsRuleArea() or not z.GetDoNotAllowTracks(): continue
    ps = pcbnew.SHAPE_POLY_SET(z.Outline())
    ps.Inflate(int((QH + MARG) * M), 16)
    for pts in outlines(ps):
        idx = cells_in(pts)
        for li, L in enumerate(LAY):
            if z.IsOnLayer(L): own(idx + li * N, -3)

# board edge (0.3 copper to edge)
e = int(np.ceil((b.GetDesignSettings().m_CopperEdgeClearance / M + QH + MARG) / G))
for li in range(2):
    a = own1[li * N:(li + 1) * N].reshape(H, W)
    a[:e, :] = -3; a[-e:, :] = -3; a[:, :e] = -3; a[:, -e:] = -3

zn = {b.GetArea(i).GetNetname() for i in range(b.GetAreaCount())}
nets = {}
for pid, (ref, num, net) in enumerate(padinfo):
    if net and net not in zn: nets.setdefault(net, []).append(pid)
nets = {n: v for n, v in nets.items() if len(v) >= 2}
netid = {n: nid[n] for n in nets}
# pseudo nets joining plane islands (from DRC unconnected pairs)
import json, os
extra = json.load(open('extra.json')) if os.path.exists('extra.json') else []
padbyref = {(r, n): i for i, (r, n, _) in enumerate(padinfo)}
def seg_cells(ax, ay, bx, by, li):
    L = max(1, int(np.hypot(bx - ax, by - ay) / G))
    xs = np.round((np.linspace(ax, bx, L + 1) - X0) / G).astype(int); ys = np.round((np.linspace(ay, by, L + 1) - Y0) / G).astype(int)
    return list(np.unique(ys * W + xs + li * N))
def item_pad(it, net):
    if it['type'] == 'pad': return padbyref[(it['ref'], it['num'])]
    cl = []
    if it['r'] > 0.1:
        for li in range(2): cl += list(cells_in(circle(it['x'], it['y'], it['r'])) + li * N)
    else:
        li = 0 if it['layer'] == 'F' else 1
        best = None
        for t in b.GetTracks():
            if t.GetClass() != 'PCB_TRACK' or t.GetNetname() != net or not t.IsOnLayer(LAY[li]): continue
            a, c = t.GetStart(), t.GetEnd(); ax, ay, cx, cy = a.x / M, a.y / M, c.x / M, c.y / M
            dx, dy = cx - ax, cy - ay; L2 = dx * dx + dy * dy or 1e-9
            u = max(0, min(1, ((it['x'] - ax) * dx + (it['y'] - ay) * dy) / L2))
            dd = np.hypot(ax + u * dx - it['x'], ay + u * dy - it['y'])
            if best is None or dd < best[0]: best = (dd, ax, ay, cx, cy)
        cl = seg_cells(*best[1:], li)
    pid = len(padinfo); padinfo.append(('PSEUDO', str(pid), net)); padnet.append(nid[net])
    cl = [int(c) for c in cl]
    pcl.extend(cl); pcs.append(len(pcl))
    r0 = cl[len(cl) // 2] % N; pcx.append(r0 % W); pcy.append(r0 // W)
    return pid
# union-find groups of the same net
groups = []
for e2 in extra:
    keys = [json.dumps(i, sort_keys=True) for i in e2['items']]
    g = next((g for g in groups if g['net'] == e2['net'] and set(g['keys']) & set(keys)), None)
    if g: g['keys'] += [k for k in keys if k not in g['keys']]; g['items'] += [i for i, k in zip(e2['items'], keys) if k not in g['seen']]; g['seen'] |= set(keys)
    else: groups.append(dict(net=e2['net'], keys=keys, items=list(e2['items']), seen=set(keys)))
for gi, g in enumerate(groups):
    name = f"{g['net']}#{gi}"
    nets[name] = [item_pad(i, g['net']) for i in g['items']]; netid[name] = nid[g['net']]
    print('pseudo', name, len(nets[name]), 'terminals')
# merge pads that overlap (same net, same position) is harmless
np.savez('grid.npz', own1=own1, own2=own2, padc=padc, padnet=np.array(padnet, np.int32),
         pcs=np.array(pcs, np.int32), pcl=np.array(pcl, np.int32), pcx=np.array(pcx, np.int32), pcy=np.array(pcy, np.int32))
pickle.dump(dict(nets=nets, nid=nid, netid=netid, padinfo=padinfo, WIDTH=WIDTH, W=W, H=H, G=G), open('meta.pkl', 'wb'))
print('W,H', W, H, 'pads', len(pads), 'nets', len(nets), 'hard cells', (own1 == -3).sum())
