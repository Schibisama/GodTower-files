#!/usr/bin/env python3
"""python3 -I ile_sens.py <monde> <table des pièces.json> <sortie|voir> : meubles de l'île posés un demi-tour à l'envers (chaque case tournée à sa place, 02/01) remis dans le bon sens.
Ne change que « facing » de nos meubles à plusieurs cases posés à l'envers et de ceux à une case ; refuse si l'île est déjà bonne."""
import sys, os, json, zlib, time, collections, numpy as np
import multiprocessing; Pool = multiprocessing.get_context("fork").Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import coller_build as N, nemrath_poser as P
X0, Z0, X1, Z1 = 2600, -64, 3840, 1024; OP = dict(north='south', south='north', east='west', west='east'); BON = dict(south=0, west=1, north=2, east=3); T = {}
def tour(k, x, z):
    for _ in range(k % 4): x, z = -z, x
    return x, z
def lire(a):
    f, rx, rz = a; O = []
    for i, (b, _) in N.lire(f).items():
        cx, cz = rx * 32 + i % 32, rz * 32 + i // 32
        if not (X0 <= cx * 16 + 15 and cx * 16 < X1 and Z0 <= cz * 16 + 15 and cz * 16 < Z1): continue
        _, y0, pal, V = P.lire_blocs(N.nbt_lit(zlib.decompress(b[5:])))
        for k, q in enumerate(pal):
            n = q['Name'][1].decode()
            if n not in T: continue
            p = q['Properties'][1]
            for y, z, x in np.argwhere(V == k): O.append((int(x) + cx * 16, int(y) + y0, int(z) + cz * 16, n, p['facing'][1].decode(), int(p['partie'][1]) if 'partie' in p else 0))
    return O
def bilan(L):
    W = {q[:3]: q for q in L}; c = collections.Counter()
    for x, y, z, n, f, i in L:
        C = T[n]
        if len(C) < 2: c['une case'] += 1; continue
        if i >= len(C): c['ancien'] += 1; continue
        for nom, k in (('bon', BON[f]), ('envers', BON[f] + 2)):
            a, b = tour(k, C[i][0] - C[0][0], C[i][2] - C[0][2]); q = W.get((x - a, y - C[i][1] + C[0][1], z - b))
            if (q and q[3:] == (n, f, 0)) and i: c[nom] += 1
        c['cases'] += i > 0
    return c
def refaire(a):
    f, rx, rz, s = a; R = N.lire(f); n = 0
    for i, (b, t) in list(R.items()):
        cx, cz = rx * 32 + i % 32, rz * 32 + i // 32
        if not (X0 <= cx * 16 + 15 and cx * 16 < X1 and Z0 <= cz * 16 + 15 and cz * 16 < Z1): continue
        c = N.nbt_lit(zlib.decompress(b[5:])); m = 0
        for q in c['sections'][1][1]:
            if 'block_states' not in q: continue
            for e in q['block_states'][1]['palette'][1][1]:
                if e['Name'][1].decode() in T: p = e['Properties'][1]; p['facing'] = (8, OP[p['facing'][1].decode()].encode()); m += 1
        if m: R[i] = (N.morceau(N.nbt_ecrit(c)), int(time.time())); n += 1
    if n: N.ecrire(s, R)
    return n
if __name__ == '__main__':
    M, table, S = sys.argv[1:4]; T.update({'bestiaire:' + q['id']: [c['p'] for c in q['cases']] for q in json.load(open(table, encoding='utf8'))}); F = []
    for x in range(X0 >> 9, (X1 - 1 >> 9) + 1):
        for z in range(Z0 >> 9, (Z1 - 1 >> 9) + 1):
            f = '%s/region/r.%d.%d.mca' % (M, x, z)
            if os.path.exists(f): F.append((f, x, z))
    with Pool(4) as p:
        c = bilan([q for r in p.map(lire, F, chunksize=1) for q in r]); print('avant :', dict(c))
        if S == 'voir': sys.exit(0)
        assert c['envers'] > .95 * c['cases'] > 500, "L'île n'est pas à l'envers : rien n'est changé"
        os.makedirs(S + '/region', exist_ok=True); print('morceaux réécrits', sum(p.map(refaire, [(f, x, z, '%s/region/r.%d.%d.mca' % (S, x, z)) for f, x, z in F], chunksize=1)))
        c = bilan([q for r in p.map(lire, [('%s/region/r.%d.%d.mca' % (S, x, z) if os.path.exists('%s/region/r.%d.%d.mca' % (S, x, z)) else f, x, z) for f, x, z in F], chunksize=1) for q in r]); print('après :', dict(c)); assert c['bon'] > .95 * c['cases'], 'résultat faux'
