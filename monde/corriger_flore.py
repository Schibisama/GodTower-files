#!/usr/bin/env python3
"""25/12 : la flore avait été posée avec une liste d'espèces périmée (champignons à la place des arbres calcinés, stèles à la place des rochers…) et un chêne avait la cime détachée.
  python3 -I corriger_flore.py calculer <monde> <relief> <dossier de poser.py> <ancien especes.bin> <nouveau especes.bin> <sortie>   (un fichier de changements par région, ville jamais lue)
  python3 -I corriger_flore.py appliquer <monde> <changements> <sortie>        (n'écrit que les cases encore comme avant ; <sortie> peut être <monde>/region)"""
import sys, os, struct, zlib, glob, collections
import numpy as np
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import coller_build as C
T, DX, DZ = 10000, 448, 32
N = {1: 'oak_log', 2: 'spruce_log', 3: 'birch_log', 4: 'jungle_log', 5: 'acacia_log', 6: 'dark_oak_log', 7: 'mangrove_log', 8: 'cherry_log', 9: 'mushroom_stem', 10: 'red_mushroom_block', 11: 'brown_mushroom_block', 13: 'basalt', 14: 'mangrove_roots',
     20: 'oak_leaves', 21: 'spruce_leaves', 22: 'birch_leaves', 23: 'jungle_leaves', 24: 'acacia_leaves', 25: 'dark_oak_leaves', 26: 'mangrove_leaves', 27: 'cherry_leaves', 28: 'azalea_leaves', 29: 'flowering_azalea_leaves', 31: 'snow', 33: 'stone', 34: 'mossy_cobblestone', 35: 'cobblestone'}
PL = set('water dead_bush poppy dandelion azure_bluet allium cornflower oxeye_daisy blue_orchid lily_of_the_valley sunflower lilac rose_bush peony red_mushroom brown_mushroom pink_petals sweet_berry_bush seagrass tall_seagrass lily_pad sugar_cane'.split())
def genre(n):
    if n.endswith('air'): return 1
    if n.endswith(('_log', '_leaves', '_wood', 'mushroom_block')) or n in ('vine', 'cocoa', 'mushroom_stem', 'mangrove_roots', 'mangrove_propagule', 'bee_nest'): return 3
    if n == 'snow': return 4
    return 2 if n in PL or (n.endswith('grass') and n != 'grass_block') or 'fern' in n else 0
def etat(code):          # code = id * 3 + axe ; 0 = air
    i, a = divmod(code, 3)
    if not code: return C.bloc('air')
    if 20 <= i < 30: return C.bloc(N[i], persistent='true', distance='7', waterlogged='false')
    if i == 31: return C.bloc('snow', layers='1')
    if i <= 8 or i == 13: return C.bloc(N[i], axis='yxz'[a])
    return C.bloc(N[i])
def especes(f):
    b = open(f, 'rb').read(); o = 4; r = []
    for _ in range(struct.unpack_from('<i', b, 0)[0]):
        n = struct.unpack_from('<i', b, o)[0]; nom = b[o + 4:o + 4 + n].decode(); o += 4 + n; nv = struct.unpack_from('<i', b, o)[0]; o += 4; v = []
        for _ in range(nv):
            k = struct.unpack_from('<i', b, o)[0]; v.append(np.frombuffer(b, dtype=[('x', 'i1'), ('z', 'i1'), ('y', '<i2'), ('b', 'u1'), ('a', 'u1')], count=k, offset=o + 4)); o += 4 + 6 * k
        r.append((nom, v))
    return r
def lit(b, noms):
    d = C.nbt_lit(zlib.decompress(b[5:])); a = np.zeros((576, 256), 'u2')
    for q in d['sections'][1][1]:
        Y = (q['Y'][1] + 128) % 256 - 128
        if 'block_states' not in q or not -4 <= Y < 32: continue
        pal, v = C.cases(q['block_states'][1]); a[Y * 16 + 64:Y * 16 + 80] = np.array([noms.setdefault(e['Name'][1].decode()[10:], len(noms)) for e in pal], 'u2')[v].reshape(16, 256)
    return d, a
def calcul(a):
    monde, sortie, rx, rz, arbres = a; reg = C.lire('%s/region/r.%d.%d.mca' % (monde, rx, rz)); H = np.memmap(G['relief'] + '/haut.i16', '<i2', 'r', shape=(T, T)); par = {}
    for ordre, (x, z, e, v, y0a, y0n) in enumerate(arbres):
        for vieux, (esp, y0) in enumerate(((G['neuf'], y0n), (G['anc'], y0a))):
            if y0 is None: continue
            t = esp[e][1][v % len(esp[e][1])]; X = x + t['x'].astype(int); Z = z + t['z'].astype(int)
            m = (X >> 9 == rx) & (Z >> 9 == rz); t = t[m]; X = X[m]; Z = Z[m]
            for cc in set(zip((X >> 4).tolist(), (Z >> 4).tolist())):
                m = (X >> 4 == cc[0]) & (Z >> 4 == cc[1]); par.setdefault(cc, ([], []))[vieux].append(np.stack([y0 + t['y'][m].astype(int) + 64, (Z[m] & 15) * 16 + (X[m] & 15), t['b'][m], t['a'][m], t['y'][m]], 1))
    K = []; A = []; V = []; ln = []; n = collections.Counter()
    for (cx, cz), (neuf, anc) in sorted(par.items()):
        i = (cz & 31) * 32 + (cx & 31)
        if (cx, cz) in G['ville'] or i not in reg: continue
        noms = {'air': 0}; _, a = lit(reg[i][0], noms); av = a.copy(); iz = cz * 16 + T // 2 + DZ; ix = cx * 16 + T // 2 + DX
        if ix < 0 or iz < 0 or ix + 16 > T or iz + 16 > T: continue
        h = np.asarray(H[iz:iz + 16, ix:ix + 16]).astype(int).reshape(256) + 64; new = np.full(a.shape, -1, 'i2')
        if anc:
            t = np.concatenate(anc); bas = t[(t[:, 4] == 0) & (t[:, 2] < 40)]; ext = [np.stack([bas[:, 0] - k, bas[:, 1], bas[:, 2]], 1) for k in range(1, 11)]; t = np.concatenate([t[:, :3]] + ext)
            t = t[(t[:, 0] > h[t[:, 1]]) & (t[:, 0] < 576)]; nid = np.array([noms.get(N.get(k), 65535) for k in range(100)]); m = a[t[:, 0], t[:, 1]] == nid[t[:, 2]]; a[t[m, 0], t[m, 1]] = 0; new[t[m, 0], t[m, 1]] = 0; n['retirés'] += len(np.unique(t[m, 0] * 256 + t[m, 1]))
        g = [genre(k) for k in noms]; va = [noms.setdefault(N[k], len(noms)) if k in N else 0 for k in range(40)]; g = [genre(k) for k in noms]
        for t in neuf:
            for y, c, b, ax, dy in t.tolist():
                if y >= 576: continue
                assert b < 40, b; ge = g[a[y, c]]
                if b < 20 or 33 <= b <= 35:
                    if ge == 0: continue
                    a[y, c] = va[b]; new[y, c] = b * 3 + ax
                    if dy == 0:
                        for k in range(1, 11):
                            if g[a[y - k, c]] == 0: break
                            a[y - k, c] = va[b]; new[y - k, c] = b * 3
                elif ge == 1 and not (b == 31 and g[a[y - 1, c]] == 1): a[y, c] = va[b]; new[y, c] = b * 3
        k = np.nonzero((new >= 0).reshape(-1) & (a != av).reshape(-1))[0]
        if not len(k): continue
        loc = {j: s for s, j in noms.items()}; o = av.reshape(-1)[k]
        A.append(np.array([G['ln'].setdefault(loc[j], len(G['ln'])) for j in range(len(loc))], 'u1')[o]); K.append(k + (i << 18)); V.append(new.reshape(-1)[k].astype('u1')); n['cases'] += len(k); n['morceaux'] += 1
    if K: np.savez_compressed('%s/r.%d.%d.npz' % (sortie, rx, rz), k=np.diff(np.concatenate(K), prepend=0).astype('<u4'), avant=np.concatenate(A), neuf=np.concatenate(V), noms=np.array(list(G['ln'])))
    return n
def applique(a):
    monde, f, sortie = a; nom = os.path.basename(f)[:-4] + '.mca'; reg = C.lire(monde + '/region/' + nom); d = np.load(f, allow_pickle=False); K = np.cumsum(d['k'], dtype='u4').astype('i8'); AV = d['avant']; NE = d['neuf']; ln = [str(x) for x in d['noms']]; n = collections.Counter()
    for i in np.unique(K >> 18).tolist():
        m = (K >> 18) == i
        if i not in reg: n['morceaux absents'] += 1; continue
        k = K[m] & 262143; av = AV[m]; ne = NE[m]; c = C.nbt_lit(zlib.decompress(reg[i][0][5:])); fait = 0; S = {(q['Y'][1] + 128) % 256 - 128: q for q in c['sections'][1][1]}
        for Y in np.unique(k >> 12).tolist():
            q = S.get(Y - 4); u = (k >> 12) == Y; p = k[u] & 4095
            if q is None or 'block_states' not in q: n['sections absentes'] += 1; continue
            pal, v = C.cases(q['block_states'][1]); pal = list(pal); v = v.copy(); noms = np.array([e['Name'][1].decode()[10:] for e in pal]); ok = noms[v[p]] == np.array(ln)[av[u]]; n['cases changées depuis (laissées)'] += int((~ok).sum())
            codes = np.unique(ne[u]); base = len(pal); pal += [etat(int(z)) for z in codes]; v[p[ok]] = base + np.searchsorted(codes, ne[u][ok]); q['block_states'] = (10, C.section(pal, v)); fait += int(ok.sum())
        if fait:
            for q in c['sections'][1][1]: q.pop('BlockLight', None); q.pop('SkyLight', None)
            c['isLightOn'] = (1, 0); c['Heightmaps'] = (10, {}); reg[i] = (C.morceau(C.nbt_ecrit(c)), reg[i][1]); n['cases'] += fait; n['morceaux'] += 1
    f2 = sortie + '/' + nom; C.ecrire(f2 + '.neuf', reg); assert C.lire(f2 + '.neuf') == reg; os.replace(f2 + '.neuf', f2); return n
if __name__ == '__main__':
    t = collections.Counter()
    if sys.argv[1] == 'calculer':
        monde, relief, d, anc, neuf, sortie = sys.argv[2:8]; seul = set(sys.argv[8:]); G = dict(relief=relief, anc=especes(anc), neuf=especes(neuf), ln={'air': 0}); os.makedirs(sortie, exist_ok=True)
        G['ville'] = set(map(tuple, np.fromfile(d + '/ville.bin', '<i4', offset=4).reshape(-1, 2).tolist())); P = np.fromfile(d + '/places.bin', dtype=[('x', '<i4'), ('z', '<i4'), ('e', 'u1'), ('v', 'u1'), ('r', 'u1'), ('_', 'u1')], offset=4)
        H = np.memmap(relief + '/haut.i16', '<i2', 'r', shape=(T, T)); E = np.memmap(relief + '/eau.i16', '<i2', 'r', shape=(T, T)); par = {}; A = G['anc']; Q = G['neuf']
        change = {(e, v): A[e][0] != Q[e][0] or A[e][1][v].tobytes() != Q[e][1][v].tobytes() for e in range(len(Q)) for v in range(16)}
        def base(nom, g, eau): return g if nom == 'rocher' else max(g, eau) + 1 if nom == 'saule' else g + 1
        for x, z, e, v, _, _ in P.tolist():
            if not change[e, v % 16] or x - 13 < -5632 or z - 13 < -5120 or x + 13 >= 4608 or z + 13 >= 5120: continue
            t[Q[e][0]] += 1; g = int(H[z + T // 2 + DZ, x + T // 2 + DX]); eau = int(E[z + T // 2 + DZ, x + T // 2 + DX]); r = (x, z, e, v, base(A[e][0], g, eau) if A[e][0] != Q[e][0] else None, base(Q[e][0], g, eau))
            for rx in {(x - 13) >> 9, (x + 13) >> 9}:
                for rz in {(z - 13) >> 9, (z + 13) >> 9}: par.setdefault((rx, rz), []).append(r)
        print('arbres à reprendre', dict(t)); t.clear(); L = [(monde, sortie, a, b, r) for (a, b), r in par.items() if not seul or '%d,%d' % (a, b) in seul]; f = calcul
    else: monde, d, sortie = sys.argv[2:5]; os.makedirs(sortie, exist_ok=True); L = [(monde, f, sortie) for f in sorted(glob.glob(d + '/r.*.npz'))]; f = applique
    L.sort(key=lambda a: -len(a[4]) if len(a) > 4 else 0)
    with Pool(4) as p:
        for n in p.imap_unordered(f, L): t += n
    print(len(L), 'régions', dict(t))
