#!/usr/bin/env python3
"""Arbres de la ville de départ qui flottent (le créateur les a posés au-dessus du sol) : le tronc descend jusqu'au sol, les morceaux d'arbres coupés que rien ne tient sont enlevés.
  python3 -I arbres_ville.py <monde> [sortie]     sans sortie : contrôle seulement. Ne touche que les morceaux du biome de la ville. Relançable."""
import sys, os, zlib, collections
import numpy as np
from scipy import ndimage as N
from multiprocessing import Pool
from multiprocessing.shared_memory import SharedMemory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import coller_build as C, corriger_flore as F
R = [(a, b) for a in range(-3, 1) for b in range(-2, 2)]; X0, Z0, Y0 = -1536, -1024, 16; DIM = (240, 2048, 2048)
MOU = ('torch', 'lantern', 'carpet', 'vine', 'cocoa', 'flower', 'roots', 'chain', 'lichen', 'button')
# constructions du créateur que rien ne tient (Schibi 26/12 : « Enlève aussi les 4 constructions en pierre qui flottent ») : coin x, y, z et nombre de blocs mesurés
RETIRER = [(-686, 153, 247, 868), (-553, 154, 348, 868), (-165, 126, 372, 1803), (-794, 157, 413, 2468)]
DETAIL = ('lantern', 'button', 'torch', 'chain', 'carpet', 'vine')
def classe(n):
    """0 vide, 2 feuilles, 3 bois des arbres, 4 plein, 1 détails de bois (marches, trappes, barrières : ni sol ni tronc)"""
    if n.endswith('_leaves'): return 2
    if n.endswith('_wood') or n == 'mangrove_roots': return 3
    if n.endswith('_log'): return 4
    if F.genre(n) or n == 'lava' or any(m in n for m in MOU): return 0
    return 1 if n.startswith(('spruce_', 'dark_oak_', 'oak_')) and n.endswith(('stairs', 'slab', 'trapdoor', 'fence')) else 4
def charge(a):
    monde, r, nom = a; m = SharedMemory(nom); g = np.ndarray(DIM, np.uint8, buffer=m.buf); K = []
    for i, (b, t) in C.lire('%s/region/r.%d.%d.mca' % (monde, *r)).items():
        c = C.nbt_lit(zlib.decompress(b[5:])); cx = r[0] * 32 + i % 32; cz = r[1] * 32 + i // 32; x = cx * 16 - X0; z = cz * 16 - Z0
        for q in c['sections'][1][1]:
            Y = (q['Y'][1] + 128) % 256 - 128; y = Y * 16 - Y0
            if Y == 4 and any(p == b'godtower:ville_de_depart' for p in q['biomes'][1]['palette'][1][1]): K.append((cx, cz))
            if 'block_states' not in q or not 0 <= y < DIM[0]: continue
            pal, v = C.cases(q['block_states'][1]); g[y:y + 16, z:z + 16, x:x + 16] = np.array([classe(e['Name'][1].decode()[10:]) for e in pal], np.uint8)[v].reshape(16, 16, 16)
    del g; m.close(); return K
def ecrit(a):
    """pose[(y, z, x)] : -1 = vide, -2 = vide si c'est un détail accroché (lanterne, bouton…), sinon hauteur du bloc de tronc à recopier"""
    monde, sortie, r, P = a; nom = 'r.%d.%d.mca' % r; reg = C.lire(monde + '/region/' + nom); par = {}; n = 0
    for x, y, z, s in P.tolist(): par.setdefault((z >> 4 & 31) * 32 + (x >> 4 & 31), []).append((x & 15, y, z & 15, s))
    for i, l in par.items():
        c = C.nbt_lit(zlib.decompress(reg[i][0][5:])); S = {(q['Y'][1] + 128) % 256 - 128: q for q in c['sections'][1][1]}; D = {}; vides = set()
        def sec(Y):
            if Y not in D: p, v = C.cases(S[Y]['block_states'][1]); D[Y] = (list(p), v.copy())
            return D[Y]
        for x, y, z, s in l:
            k = z * 16 + x; p, v = sec(y >> 4)
            if s == -2 and not p[v[(y & 15) * 256 + k]]['Name'][1].decode().endswith(DETAIL): continue
            if s < 0: e = C.bloc('air'); vides.add((x, y, z))
            else: q, w = sec(s >> 4); e = q[w[(s & 15) * 256 + k]]; assert e['Name'][1].endswith((b'_wood', b'_roots')), e
            if e not in p: p.append(e)
            v[(y & 15) * 256 + k] = p.index(e); n += 1
        for Y, (p, v) in D.items(): S[Y]['block_states'] = (10, C.section(p, v))
        be = c['block_entities'][1][1]; garde = [q for q in be if (q['x'][1] & 15, q['y'][1], q['z'][1] & 15) not in vides]
        if len(garde) != len(be): c['block_entities'] = (9, (10 if garde else 0, garde))
        for q in S.values(): q.pop('BlockLight', None); q.pop('SkyLight', None)
        c['isLightOn'] = (1, 0); c['Heightmaps'] = (10, {}); reg[i] = (C.morceau(C.nbt_ecrit(c)), reg[i][1])
    f = sortie + '/' + nom; C.ecrire(f + '.neuf', reg); assert C.lire(f + '.neuf') == reg; os.replace(f + '.neuf', f); return n
if __name__ == '__main__':
    monde = sys.argv[1]; sortie = sys.argv[2] if len(sys.argv) > 2 else None; m = SharedMemory(create=True, size=int(np.prod(DIM))); G = np.ndarray(DIM, np.uint8, buffer=m.buf)
    try:
        with Pool(4) as p: V = [c for l in p.map(charge, [(monde, r, m.name) for r in R], 1) for c in l]
        K = np.zeros(DIM[1:], bool)
        for cx, cz in V: K[cz * 16 - Z0:cz * 16 - Z0 + 16, cx * 16 - X0:cx * 16 - X0 + 16] = True
        zz, xx = np.nonzero(K); z0, z1, x0, x1 = max(zz.min() - 24, 0), zz.max() + 25, max(xx.min() - 24, 0), xx.max() + 25; g = G[:, z0:z1, x0:x1].copy(); K = K[z0:z1, x0:x1]
    finally: del G; m.close(); m.unlink()
    print('morceaux de la ville', len(V)); H = g.shape[0]; pose = {}; pieds = []; E = np.ones((3, 3), int)
    def descend(y, zs, xs):
        for z, x in zip(zs, xs):
            for k in range(y - 1, -1, -1):
                if g[k, z, x] >= 3: break
                pose[k, int(z), int(x)] = y; g[k, z, x] = 3
    # 1) troncs entiers au-dessus du sol
    sol = np.full(K.shape, -1, 'i2')
    for y in range(1, H - 6):
        sol = np.where(g[y - 1] == 4, y - 1, sol); c = (g[y] == 3) & (g[y - 1] < 3) & K
        if not c.any(): continue
        gap = y - 1 - sol; run = (g[y + 1] == 3) & (g[y + 2] == 3) & (g[y + 3] == 3); c &= (sol >= 0) & (gap <= 18); l, n = N.label(c, E)
        if not n: continue
        t = np.bincount(l.ravel(), minlength=n + 1); rr = np.bincount(l[run], minlength=n + 1); mi = N.minimum(gap, l, range(n + 1)); ok = ((t >= 17) & (rr >= t * .5)) | ((mi <= 3) & (t >= 4) & (rr >= t * .6)); ok[0] = False
        s = N.find_objects(l)
        for q in np.nonzero(ok)[0]:
            a, b = np.nonzero(l[s[q - 1]] == q); a += s[q - 1][0].start; b += s[q - 1][1].start; pieds.append(int(gap[a, b].min())); descend(y, a, b)
    # 2) grands arbres au pied étroit encore en l'air
    for tour in range(3):
        L, n = N.label(g >= 3, np.ones((3, 3, 3))); nb = np.bincount(L.ravel(), minlength=n + 1); s = N.find_objects(L); fait = 0
        for q in np.nonzero((nb >= 200) & (nb < 20000))[0]:
            if q == 0: continue
            e = s[q - 1]; y = e[0].start; u = L[e] == q
            if e[0].stop - y < 25 or (g[e][u] == 3).mean() < .5: continue
            a, b = np.nonzero(u[0]); a += e[1].start; b += e[2].start; a, b = zip(*[(i, j) for i, j in zip(a, b) if g[y, i, j] == 3 and K[i, j]] or [((), ())]) if len(a) else ((), ())
            d = []
            for i, j in zip(np.atleast_1d(a), np.atleast_1d(b)): k = np.nonzero(g[:y, i, j] == 4)[0]; d.append(y - 1 - int(k.max()) if len(k) else 99)
            if d and min(d) <= 18: descend(y, a, b); pieds.append(min(d)); fait += 1
        del L
        if not fait: break
    print('troncs descendus', len(pieds), 'écart avec le sol', sorted(collections.Counter(pieds).items())); print('blocs de tronc ajoutés', len(pose))
    # 3) morceaux que rien ne tient
    L, n = N.label(g >= 1, np.ones((3, 3, 3))); nb = np.bincount(L.ravel(), minlength=n + 1); arb = np.bincount(L[(g == 2) | (g == 3)], minlength=n + 1); tenu = nb >= 20000; s = N.find_objects(L); ote = np.zeros(n + 1, bool); gros = petits = 0; aut = []
    ab = ((g == 2) | (g == 3)) & (tenu[L] | (nb >= 8)[L])
    for q in range(1, n + 1):
        if tenu[q] or not arb[q] or s[q - 1][0].start == 0: continue
        e = s[q - 1]
        c0 = (e[2].start + int(x0) + X0, e[0].start + Y0, e[1].start + int(z0) + Z0)
        if any(abs(c0[0] - t[0]) <= 1 and abs(c0[1] - t[1]) <= 1 and abs(c0[2] - t[2]) <= 1 and abs(int(nb[q]) - t[3]) <= 40 for t in RETIRER):
            b = tuple(slice(max(t.start - 1, 0), t.stop + 1) for t in e); u = L[b] == q; v = N.binary_dilation(u, np.ones((3, 3, 3))) & (g[b] == 0); print('construction enlevée', c0, int(nb[q]), 'blocs')
            for m, val in ((u, None), (v, -2)):
                for i, j, k in np.argwhere(m).tolist(): pose[i + b[0].start, j + b[1].start, k + b[2].start] = val
            continue
        if arb[q] < nb[q] * .5: aut.append((int(nb[q]), e[2].start + int(x0) + X0, e[0].start + Y0, e[1].start + int(z0) + Z0)); continue
        if nb[q] < 8 and ab[tuple(slice(max(t.start - 4, 0), t.stop + 4) for t in e)].any(): continue
        ote[q] = True; gros += nb[q] >= 8; petits += nb[q] < 8
    y, z, x = np.nonzero(ote[L]); k = K[z, x]; print('morceaux enlevés : %d grands, %d petits, %d blocs (hors ville, laissés : %d) ; autres choses en l\'air laissées %s' % (gros, petits, k.sum(), (~k).sum(), sorted(aut)[-6:]))
    for a, b, c in zip(y[k].tolist(), z[k].tolist(), x[k].tolist()): pose[a, b, c] = None
    if sortie:
        P = np.array([(c + int(x0) + X0, a + Y0, b + int(z0) + Z0, -1 if h is None else -2 if h == -2 else h + Y0) for (a, b, c), h in pose.items()]).reshape(-1, 4); os.makedirs(sortie, exist_ok=True); J = []
        for r in R:
            u = P[(P[:, 0] >> 9 == r[0]) & (P[:, 2] >> 9 == r[1])]
            if len(u): J.append((monde, sortie, r, u))
        with Pool(4) as p: print('écrit : %d fichiers, %d blocs' % (len(J), sum(p.map(ecrit, J, 1))))
