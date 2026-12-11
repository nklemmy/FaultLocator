// Grid maze router core: A* with negotiated congestion, 2 routing layers.
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>

static int W, H, N;
static int *own1, *own2, *padc, *padnet, *mark, *par, *vst, *tree, *tgt, *tgtpad;
static uint16_t *dy;
static float *hist, *gc;
static int VS = 0, TS = 0, GS = 0, MK = 0;
static int *pcs, *pcl; // pad cells CSR
static int *pcx, *pcy;  // pad centers

// disk offsets
#define MAXR 24
static int *dox[MAXR + 1], *doy[MAXR + 1], dn[MAXR + 1];
static void mkdisk(void) {
    for (int r = 0; r <= MAXR; r++) {
        int c = 0;
        dox[r] = malloc(sizeof(int) * (2 * r + 1) * (2 * r + 1));
        doy[r] = malloc(sizeof(int) * (2 * r + 1) * (2 * r + 1));
        for (int y = -r; y <= r; y++)
            for (int x = -r; x <= r; x++)
                if (x * x + y * y <= r * r + r / 2) { dox[r][c] = x; doy[r][c] = y; c++; }
        dn[r] = c;
    }
}

void init(int w, int h, int *o1, int *o2, int *pc, int *pn, uint16_t *d, float *hi,
          int *cs, int *cl, int *cx, int *cy) {
    W = w; H = h; N = w * h;
    own1 = o1; own2 = o2; padc = pc; padnet = pn; dy = d; hist = hi;
    pcs = cs; pcl = cl; pcx = cx; pcy = cy;
    int L = 2 * N;
    mark = calloc(L, sizeof(int)); par = malloc(L * sizeof(int)); vst = calloc(L, sizeof(int));
    tree = calloc(L, sizeof(int)); tgt = calloc(L, sizeof(int)); tgtpad = malloc(L * sizeof(int));
    gc = malloc(L * sizeof(float));
    mkdisk();
}

// heap
typedef struct { float f; float g; int i; } HN;
static HN *hp; static int hn, hcap;
static void hpush(float f, float g, int i) {
    if (hn == hcap) { hcap = hcap ? hcap * 2 : 1 << 16; hp = realloc(hp, hcap * sizeof(HN)); }
    int k = hn++;
    while (k) { int p = (k - 1) / 2;
        if (hp[p].f < f || (hp[p].f == f && hp[p].g >= g)) break;
        hp[k] = hp[p]; k = p; }
    hp[k].f = f; hp[k].g = g; hp[k].i = i;
}
static HN hpop(void) {
    HN top = hp[0]; HN last = hp[--hn]; int k = 0;
    for (;;) { int c = 2 * k + 1; if (c >= hn) break;
        if (c + 1 < hn && (hp[c + 1].f < hp[c].f || (hp[c + 1].f == hp[c].f && hp[c + 1].g > hp[c].g))) c++;
        if (last.f < hp[c].f || (last.f == hp[c].f && last.g >= hp[c].g)) break;
        hp[k] = hp[c]; k = c; }
    hp[k] = last; return top;
}

static inline int allowed(int idx, int net) {
    int a = own1[idx], b = own2[idx];
    return (a == -1 || a == net) && (b == -1 || b == net);
}
// returns -1 if blocked, else max congestion over query disk
static int qcell(int l, int x, int y, int r, int net) {
    int m = 0;
    if (r == 0) {
        int idx = l * N + y * W + x;
        if (!allowed(idx, net)) return -1;
        return dy[idx];
    }
    for (int k = 0; k < dn[r]; k++) {
        int xx = x + dox[r][k], yy = y + doy[r][k];
        if (xx < 0 || yy < 0 || xx >= W || yy >= H) return -1;
        int idx = l * N + yy * W + xx;
        if (!allowed(idx, net)) return -1;
        if (dy[idx] > m) m = dy[idx];
    }
    return m;
}

static const int DX[8] = {1, -1, 0, 0, 1, 1, -1, -1};
static const int DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};

static inline float heur(int x, int y, int nt, int *tx, int *ty) {
    float best = 1e30f;
    for (int k = 0; k < nt; k++) {
        int ax = abs(x - tx[k]), ay = abs(y - ty[k]);
        int mn = ax < ay ? ax : ay, mx = ax < ay ? ay : ax;
        float h = mx - mn + 1.41421f * mn;
        if (h < best) best = h;
    }
    return best;
}

// route one net. pads: list of pad ids. out: node list, -1 separated. returns length or -1 on failure.
int route_net(int net, int np, int *pads, int rq, int rv, float viacost, float pres,
              float wrongdir, int x0, int y0, int x1, int y1, int *out, int outcap) {
    int on = 0;
    TS++;
    int *src = malloc(sizeof(int) * 1024); int ns = 0, scap = 1024;
#define ADDSRC(c) do { if (tree[c] != TS) { tree[c] = TS; if (ns == scap) { scap *= 2; src = realloc(src, sizeof(int) * scap); } src[ns++] = (c); } } while (0)
    int p0 = pads[0];
    for (int k = pcs[p0]; k < pcs[p0 + 1]; k++) ADDSRC(pcl[k]);
    int *rem = malloc(sizeof(int) * np); int nr = 0;
    for (int k = 1; k < np; k++) rem[nr++] = pads[k];
    int tx[256], ty[256];
#define PRUNE() do { int jj = 0; for (int a = 0; a < nr; a++) { int q = rem[a], hit = 0; \
        for (int k = pcs[q]; k < pcs[q + 1]; k++) if (tree[pcl[k]] == TS) { hit = 1; break; } \
        if (hit) { for (int k = pcs[q]; k < pcs[q + 1]; k++) ADDSRC(pcl[k]); } else rem[jj++] = q; } nr = jj; } while (0)
    PRUNE(); PRUNE();
    while (nr > 0) {
        GS++;
        for (int j = 0; j < nr; j++) {
            int p = rem[j];
            for (int k = pcs[p]; k < pcs[p + 1]; k++) { tgt[pcl[k]] = GS; tgtpad[pcl[k]] = p; }
            tx[j] = pcx[p]; ty[j] = pcy[p];
        }
        VS++; hn = 0;
        for (int k = 0; k < ns; k++) {
            int c = src[k]; int l = c / N, r = c % N, x = r % W, y = r / W;
            vst[c] = VS; gc[c] = 0; par[c] = -1;
            hpush(heur(x, y, nr, tx, ty), 0, c);
        }
        int found = -1;
        while (hn) {
            HN h = hpop(); int c = h.i;
            if (h.g > gc[c]) continue;
            if (tgt[c] == GS && tree[c] != TS) { found = c; break; }
            int l = c / N, r = c % N, x = r % W, y = r / W;
            float g = gc[c];
            for (int d = 0; d < 8; d++) {
                int nx = x + DX[d], ny = y + DY[d];
                if (nx < x0 || ny < y0 || nx > x1 || ny > y1) continue;
                int nc = l * N + ny * W + nx;
                int q = qcell(l, nx, ny, rq, net);
                if (q < 0) continue;
                float step = (d < 4) ? 1.f : 1.41421f;
                int horiz = (DY[d] == 0), vert = (DX[d] == 0);
                if ((l == 0 && vert) || (l == 1 && horiz)) step *= wrongdir;
                else if (d >= 4) step *= 1.1f;
                float ng = g + step * (1.f + hist[nc]) * (1.f + pres * q);
                if (vst[nc] != VS || ng < gc[nc]) {
                    vst[nc] = VS; gc[nc] = ng; par[nc] = c;
                    hpush(ng + heur(nx, ny, nr, tx, ty), ng, nc);
                }
            }
            // layer change
            int oc = (1 - l) * N + r;
            float cost = -1;
            int pa = padc[c], pb = padc[oc];
            if (pa >= 0 && pa == pb && padnet[pa] == net) cost = 0.f;
            else if (padc[l * N + r] < 0 && padc[(1 - l) * N + r] < 0) {
                int qa = qcell(0, x, y, rv, net), qb = qa < 0 ? -1 : qcell(1, x, y, rv, net);
                if (qa >= 0 && qb >= 0) {
                    int q = qa > qb ? qa : qb;
                    cost = viacost * (1.f + hist[c] + hist[oc]) * (1.f + pres * q);
                }
            }
            if (cost >= 0) {
                float ng = g + cost;
                if (vst[oc] != VS || ng < gc[oc]) {
                    vst[oc] = VS; gc[oc] = ng; par[oc] = c;
                    hpush(ng + heur(x, y, nr, tx, ty), ng, oc);
                }
            }
        }
        if (found < 0) { free(src); free(rem); return -1; }
        int p = tgtpad[found];
        // backtrack
        int start = on;
        for (int c = found; c != -1; c = par[c]) {
            if (on >= outcap - 2) { free(src); free(rem); return -2; }
            out[on++] = c;
            if (tree[c] == TS) break;
        }
        // reverse segment
        for (int a = start, b = on - 1; a < b; a++, b--) { int t = out[a]; out[a] = out[b]; out[b] = t; }
        out[on++] = -1;
        for (int k = start; k < on - 1; k++) ADDSRC(out[k]);
        for (int k = pcs[p]; k < pcs[p + 1]; k++) ADDSRC(pcl[k]);
        int j = 0; for (int k = 0; k < nr; k++) if (rem[k] != p) rem[j++] = rem[k]; nr = j;
        PRUNE(); PRUNE();
    }
    free(src); free(rem);
    return on;
}

// stamp disks: nodes (l*N+cell), radius per node, sign +1/-1. each grid cell counted once per call.
void stamp(int n, int *nodes, int *rad, int sign) {
    MK++;
    for (int k = 0; k < n; k++) {
        int c = nodes[k], l = c / N, r = c % N, x = r % W, y = r / W, R = rad[k];
        for (int j = 0; j < dn[R]; j++) {
            int xx = x + dox[R][j], yy = y + doy[R][j];
            if (xx < 0 || yy < 0 || xx >= W || yy >= H) continue;
            int idx = l * N + yy * W + xx;
            if (mark[idx] != MK) { mark[idx] = MK; dy[idx] = (uint16_t)(dy[idx] + sign); }
        }
    }
}

// count conflicting nodes (query radius per node); add hist
int conflicts(int n, int *nodes, int *rq, int net, float hinc) {
    int cnt = 0;
    for (int k = 0; k < n; k++) {
        int c = nodes[k], l = c / N, r = c % N, x = r % W, y = r / W;
        if (padc[c] >= 0 && padnet[padc[c]] == net) continue;
        int q = qcell(l, x, y, rq[k], net);
        if (q != 0) { cnt++; hist[c] += hinc; }
    }
    return cnt;
}
