import numpy as np, pickle, ctypes as C, math, time, sys, json
d = np.load('grid.npz'); meta = pickle.load(open('meta.pkl', 'rb'))
W, H, G = meta['W'], meta['H'], meta['G']; N = W * H
CLR, MARG, QH = 0.15, 0.05, 0.10
VIA_D = 0.6
lib = C.CDLL('./mr.so')
P = lambda a: a.ctypes.data_as(C.c_void_p)
own1 = d['own1'].copy(); own2 = d['own2'].copy(); padc = d['padc'].copy(); padnet = d['padnet'].copy()
pcs = d['pcs']; pcl = d['pcl']; pcx = d['pcx']; pcy = d['pcy']
dy = np.zeros(2 * N, np.uint16); hist = np.zeros(2 * N, np.float32)
lib.init(C.c_int(W), C.c_int(H), P(own1), P(own2), P(padc), P(padnet), P(dy), P(hist), P(pcs), P(pcl), P(pcx), P(pcy))
lib.route_net.restype = C.c_int
lib.route_net.argtypes = [C.c_int, C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_float, C.c_float, C.c_float,
                          C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_int]
lib.stamp.argtypes = [C.c_int, C.c_void_p, C.c_void_p, C.c_int]
lib.conflicts.argtypes = [C.c_int, C.c_void_p, C.c_void_p, C.c_int, C.c_float]
lib.conflicts.restype = C.c_int

nets = meta['nets']; nid = meta['netid']; WIDTH = meta['WIDTH']
RV_Q = int(math.ceil((VIA_D / 2 - QH) / G - 1e-6))
RV_S = int(math.ceil((VIA_D / 2 + CLR + MARG + QH) / G - 1e-6))
def rq_of(w): return max(0, int(math.ceil((w / 2 - QH) / G - 1e-6)))
def rs_of(w): return int(math.ceil((w / 2 + CLR + MARG + QH) / G - 1e-6))

order = []
for n, pl in nets.items():
    xs = pcx[pl]; ys = pcy[pl]
    order.append(((xs.max() - xs.min()) + (ys.max() - ys.min()), n))
order = [n for _, n in sorted(order)]

routes = {}   # net -> out array
def decode(n, out):
    """return stamp nodes, radii, query radii, plus geometry"""
    w = width(n); rq, rs = rq_of(w), rs_of(w)
    nodes, rad, qr = [], [], []
    segs = []
    cur = []
    for v in out:
        if v == -1:
            segs.append(cur); cur = []
        else: cur.append(int(v))
    for s in segs:
        for i, c in enumerate(s):
            nodes.append(c); rad.append(rs); qr.append(rq)
            if i:
                a = s[i - 1]
                if a // N != c // N and not (padc[a] >= 0 and padc[a] == padc[c]):
                    r = c % N
                    for l in (0, 1):
                        nodes.append(l * N + r); rad.append(RV_S); qr.append(RV_Q)
    return np.array(nodes, np.int32), np.array(rad, np.int32), np.array(qr, np.int32), segs

stamped = {}
def commit(n):
    nd, rd, qr, _ = decode(n, routes[n]); stamped[n] = (nd, rd, qr)
    lib.stamp(len(nd), P(nd), P(rd), 1)
def uncommit(n):
    if n in stamped:
        nd, rd, qr = stamped.pop(n); lib.stamp(len(nd), P(nd), P(rd), -1)

OUTCAP = 2_000_000
outbuf = np.zeros(OUTCAP, np.int32)
NARROW = set()
def width(n): return 0.2 if n in NARROW else WIDTH.get(n, 0.2)
def route(n, pres, margin=8.0):
    pl = np.array(nets[n], np.int32); k = nid[n]; w = width(n)
    m = int(margin / G)
    x0 = max(0, pcx[pl].min() - m); x1 = min(W - 1, pcx[pl].max() + m)
    y0 = max(0, pcy[pl].min() - m); y1 = min(H - 1, pcy[pl].max() + m)
    r = lib.route_net(k, len(pl), P(pl), rq_of(w), RV_Q, 40.0, pres, 1.6, x0, y0, x1, y1, P(outbuf), OUTCAP)
    if r < 0 and margin < 100:
        return route(n, pres, 200.0)
    if r < 0 and w > 0.2:
        NARROW.add(n); print('  narrowed', n, flush=True); return route(n, pres, margin)
    if r < 0: return None
    return outbuf[:r].copy()

def conflict_count(n, hinc=0.0):
    nd, rd, qr = stamped[n]
    uncommit(n)
    c = lib.conflicts(len(nd), P(nd), P(qr), nid[n], hinc)
    commit(n)
    return c

pres = 0.5
failed = set()
t0 = time.time()
todo = list(order)
for it in range(60):
    for n in todo:
        uncommit(n)
        r = route(n, pres)
        if r is None:
            failed.add(n); routes.pop(n, None); continue
        failed.discard(n)
        routes[n] = r; commit(n)
    bad = []
    for n in routes:
        c = conflict_count(n, 0.4)
        if c: bad.append((c, n))
    print(f'it {it} pres {pres:.2f} conflicted {len(bad)} cells {sum(c for c,_ in bad)} failed {len(failed)} t {time.time()-t0:.0f}s', flush=True)
    if not bad and not failed: break
    todo = [n for _, n in sorted(bad, reverse=True)] + sorted(failed)
    pres *= 1.5
    pickle.dump(dict(routes=routes, failed=failed, bad=bad, narrow=NARROW), open('routes.pkl', 'wb'))
pickle.dump(dict(routes=routes, failed=failed, bad=bad, narrow=NARROW), open('routes.pkl', 'wb'))
print('done', len(routes), 'routed; failed', sorted(failed), 'conflicts', bad)
