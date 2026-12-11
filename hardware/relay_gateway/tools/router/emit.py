import pcbnew, pickle, numpy as np, sys
sys.argv += []
R = pickle.load(open('routes.pkl', 'rb')); m = pickle.load(open('meta.pkl', 'rb'))
d = np.load('grid.npz'); padc = d['padc']
W, H, G = m['W'], m['H'], m['G']; N = W * H
WIDTH = m['WIDTH']; NARROW = R.get('narrow', set())
M = 1e6
b = pcbnew.LoadBoard('placed.kicad_pcb')
ds = b.GetDesignSettings()
ds.m_NetSettings.m_DefaultNetClass.SetClearance(int(0.15 * M))
ds.m_MinClearance = int(0.15 * M)
ds.m_MinThroughDrill = int(0.2 * M)
nets = b.GetNetsByName()
def P(c):
    r = c % N
    return pcbnew.VECTOR2I(int(round((50 + (r % W) * G) * M)), int(round((50 + (r // W) * G) * M)))
LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
ntr = nvia = 0
for n, out in R['routes'].items():
    w = 0.2 if n in NARROW else WIDTH.get(n, 0.2)
    ni = nets[n.split('#')[0]]
    segs = []; cur = []
    for v in out:
        if v == -1: segs.append(cur); cur = []
        else: cur.append(int(v))
    vias = set()
    for s in segs:
        # split into same-layer runs
        runs = []; run = [s[0]]
        for a, c in zip(s, s[1:]):
            if a // N != c // N:
                if not (padc[a] >= 0 and padc[a] == padc[c]): vias.add(c % N)
                runs.append(run); run = [c]
            else: run.append(c)
        runs.append(run)
        for run in runs:
            if len(run) < 2: continue
            l = run[0] // N
            # compress collinear
            pts = [run[0]]
            for i in range(1, len(run) - 1):
                a, bq, c = run[i - 1] % N, run[i] % N, run[i + 1] % N
                d1 = (bq % W - a % W, bq // W - a // W); d2 = (c % W - bq % W, c // W - bq // W)
                if d1 != d2: pts.append(run[i])
            pts.append(run[-1])
            for a, c in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(b); t.SetStart(P(a)); t.SetEnd(P(c)); t.SetWidth(int(w * M))
                t.SetLayer(LAY[l]); t.SetNet(ni); b.Add(t); ntr += 1
    for r in vias:
        v = pcbnew.PCB_VIA(b); v.SetPosition(P(r)); v.SetWidth(int(0.6 * M)); v.SetDrill(int(0.3 * M))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(ni); b.Add(v); nvia += 1
print('tracks', ntr, 'vias', nvia)
f = pcbnew.ZONE_FILLER(b); f.Fill(b.Zones())
b.Save('routed.kicad_pcb')
