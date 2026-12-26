#!/usr/bin/env python3
"""Pose la ville de départ (build acheté, déjà converti en 1.21.1) dans le monde exporté.
  python3 -I coller_build.py <build converti> <cartes de relief.py> <monde exporté> [biome]
Seuls les morceaux de <cartes>/ville_garde.bin sont posés (la ville sans son anneau de montagnes), remontés de MONTE blocs :
blocs, meubles et coffres (blocs-entités), habitants (entités) et points d'intérêt. Les arbres coupés par le bord (ville_retire.bin,
x y z d'origine) sont enlevés. Le vide sous la ville est rempli (pierre, ardoise des abîmes, roche-mère à y -64), la lumière est à recalculer."""
import sys, os, struct, re, zlib, collections
import numpy as np
from multiprocessing import Pool
MONTE = 16
# ---------- NBT avec ses types : (type, valeur) ; un composé = dict nom -> (type, valeur) ; une liste = (9, (type des éléments, [valeurs]))
FMT = {1: '>b', 2: '>h', 3: '>i', 4: '>q', 5: '>f', 6: '>d'}; PAS = {7: 1, 11: 4, 12: 8}
def lit(b, p, t):
    if t in FMT: return struct.unpack_from(FMT[t], b, p)[0], p + struct.calcsize(FMT[t])
    if t in PAS: n = struct.unpack_from('>i', b, p)[0]; f = p + 4 + n * PAS[t]; return b[p + 4:f], f
    if t == 8: n = struct.unpack_from('>H', b, p)[0]; return b[p + 2:p + 2 + n], p + 2 + n
    if t == 9:
        tt, n = struct.unpack_from('>bi', b, p); p += 5; r = []
        for _ in range(n): v, p = lit(b, p, tt); r.append(v)
        return (tt, r), p
    assert t == 10, t; r = {}
    while True:
        tt = b[p]; p += 1
        if not tt: return r, p
        n = struct.unpack_from('>H', b, p)[0]; nom = b[p + 2:p + 2 + n].decode(); p += 2 + n; v, p = lit(b, p, tt); r[nom] = (tt, v)
def ecr(o, t, v):
    if t in FMT: o += struct.pack(FMT[t], v)
    elif t in PAS: o += struct.pack('>i', len(v) // PAS[t]); o += v
    elif t == 8: o += struct.pack('>H', len(v)); o += v
    elif t == 9:
        o += struct.pack('>bi', v[0], len(v[1]))
        for x in v[1]: ecr(o, v[0], x)
    else:
        for nom, (tt, x) in v.items(): n = nom.encode(); o.append(tt); o += struct.pack('>H', len(n)); o += n; ecr(o, tt, x)
        o.append(0)
def nbt_lit(b): v, p = lit(b, 3, 10); assert b[:3] == b'\x0a\0\0' and p == len(b), 'NBT inattendu'; return v
def nbt_ecrit(v): o = bytearray(b'\x0a\0\0'); ecr(o, 10, v); return bytes(o)
# ---------- fichiers de région
def lire(f):
    r = {}
    if not os.path.exists(f): return r
    d = open(f, 'rb').read()
    if len(d) < 8192: return r
    for i in range(1024):
        loc = struct.unpack_from('>I', d, i * 4)[0]; o = (loc >> 8) * 4096
        if not o: continue
        ln = struct.unpack_from('>I', d, o)[0]
        if d[o + 4] != 2: raise SystemExit('compression %d inattendue : %s' % (d[o + 4], f))
        r[i] = (d[o:o + 4 + ln], struct.unpack_from('>I', d, 4096 + i * 4)[0])
    return r
def ecrire(f, r):
    tete = bytearray(8192); corps = bytearray(); sect = 2
    for i in sorted(r):
        b, t = r[i]; n = -(-len(b) // 4096)
        if n > 255: raise SystemExit('morceau trop gros : ' + f)
        struct.pack_into('>I', tete, i * 4, (sect << 8) | n); struct.pack_into('>I', tete, 4096 + i * 4, t)
        corps += b + bytes(n * 4096 - len(b)); sect += n
    open(f, 'wb').write(bytes(tete) + bytes(corps))
def morceau(b): z = zlib.compress(b, 9); return struct.pack('>IB', len(z) + 1, 2) + z
# ---------- blocs d'une section
def cases(bs):
    pal = bs['palette'][1][1]
    if 'data' not in bs: return pal, np.zeros(4096, int)
    bits = max(4, (len(pal) - 1).bit_length()); par = 64 // bits; d = np.frombuffer(bs['data'][1], '>u8')
    return pal, ((d[:, None] >> (np.arange(par, dtype=np.uint64) * np.uint64(bits))) & np.uint64((1 << bits) - 1)).reshape(-1)[:4096].astype(int)
def section(pal, v):
    """palette réduite aux blocs présents, données rangées comme le jeu (le plus petit nombre de bits, 4 au moins, jamais à cheval)"""
    u, w = np.unique(v, return_inverse=True); pal = [pal[k] for k in u]; r = {'palette': (9, (10, pal))}
    if len(pal) > 1:
        bits = max(4, (len(pal) - 1).bit_length()); par = 64 // bits; w = np.concatenate([w.reshape(-1), np.zeros(-4096 % par, int)]).astype('u8').reshape(-1, par)
        r['data'] = (12, np.bitwise_or.reduce(w << (np.arange(par, dtype='u8') * np.uint64(bits)), 1).astype('>u8').tobytes())
    return r
def bloc(nom, **p): r = {'Name': (8, b'minecraft:' + nom.encode())}; return dict(r, Properties=(10, {k: (8, v.encode()) for k, v in p.items()})) if p else r
def monter_pos(t, v, nom=''):
    """+MONTE sur toute position en x y z (tableau de 3 entiers) : lit, cloche, poste de travail d'un habitant…"""
    if t == 11 and len(v) == 12: x, y, z = struct.unpack('>3i', v); return struct.pack('>3i', x, y + MONTE, z)
    if t == 10: return {k: (a, monter_pos(a, b, k)) for k, (a, b) in v.items()}
    if t == 9: return (v[0], [monter_pos(v[0], x) for x in v[1]])
    return v
C = collections.Counter
def terrain(b, ret, biome):
    c = nbt_lit(b); n = C(); assert c['Status'][1] == b'minecraft:full', c['Status']; ys = {s['Y'][1]: s for s in c['sections'][1][1]}; bio = {'palette': (9, (8, [biome]))}; neuf = []
    par = {}
    for x, y, z in ret: par.setdefault(y >> 4, []).append(((y & 15) << 8) | ((z & 15) << 4) | (x & 15))
    for Y in range(-4, 32):
        s = ys.get(Y - MONTE // 16) if Y > 0 else None
        if Y < 0 or (Y == 0): pal, v = [bloc('stone' if Y == 0 else 'deepslate', **({} if Y == 0 else {'axis': 'y'}))], np.zeros(4096, int)
        elif s is None: pal, v = [bloc('air')], np.zeros(4096, int)
        else: pal, v = cases(s['block_states'][1]); pal = list(pal); v = v.copy()
        if Y == -4: pal.append(bloc('bedrock')); v[:256] = 1
        if Y == 1:          # socle d'origine : roche-mère et trous éventuels à y 0 -> pierre
            noms = [q['Name'][1] for q in pal]; pal.append(bloc('stone')); m = np.isin(v[:512], [k for k, q in enumerate(noms) if q == b'minecraft:bedrock']); m[:256] |= np.isin(v[:256], [k for k, q in enumerate(noms) if q.endswith(b'air')]); n['socle'] += int(m.sum()); v[:512][m] = len(pal) - 1
        if Y - 1 in par and s is not None:
            pal.append(bloc('air')); k = np.array(par[Y - 1]); n['arbres coupés retirés'] += int((np.array([not q['Name'][1].endswith(b'air') for q in pal])[v[k]]).sum()); v[k] = len(pal) - 1
        if Y > 0 and s is not None: n['blocs'] += int((~np.array([q['Name'][1].endswith(b'air') for q in pal])[v]).sum())
        neuf.append({'Y': (1, Y), 'block_states': (10, section(pal, v)), 'biomes': (10, bio)})
    out = {'DataVersion': c['DataVersion'], 'xPos': c['xPos'], 'yPos': (3, -4), 'zPos': c['zPos'], 'Status': c['Status'], 'LastUpdate': (4, 0), 'InhabitedTime': (4, 0), 'isLightOn': (1, 0), 'sections': (9, (10, neuf)), 'Heightmaps': (10, {}),
           'structures': (10, {'starts': (10, {}), 'References': (10, {})}), 'PostProcessing': (9, (9, [(0, [])] * 36))}
    pris = set(ret); be = []
    for q in c['block_entities'][1][1]:
        if (q['x'][1], q['y'][1], q['z'][1]) in pris: n['blocs-entités retirés'] += 1; continue
        q = monter_pos(10, q); q['y'] = (3, q['y'][1] + MONTE); be.append(q)
    out['block_entities'] = (9, (10 if be else 0, be)); n['blocs-entités'] += len(be)
    for k in ('block_ticks', 'fluid_ticks'): l = [dict(q, y=(3, q['y'][1] + MONTE)) for q in c[k][1][1]]; out[k] = (9, (10 if l else 0, l)); n[k] += len(l)
    return nbt_ecrit(out), n
def entites(b, ret):
    c = nbt_lit(b); n = C(); r = []
    for e in c['Entities'][1][1]:
        e = monter_pos(10, e); p = e['Pos'][1][1]; e['Pos'] = (9, (6, [p[0], p[1] + MONTE, p[2]])); assert 'TileY' not in e and 'Passengers' not in e, e['id']; r.append(e); n['habitants et animaux'] += 1
    c['Entities'] = (9, (10, r)); return nbt_ecrit(c), n
def interets(b, ret):
    c = nbt_lit(b); n = C(); s = {}
    for k, (t, v) in c['Sections'][1].items(): s[str(int(k) + MONTE // 16)] = (t, monter_pos(t, v)); n["points d'intérêt"] += len(v['Records'][1][1]) if 'Records' in v else 0
    c['Sections'] = (10, s); return nbt_ecrit(c), n
def un(a):
    build, monde, rx, rz, garde, ret, biome = a; n = C(); nom = 'r.%d.%d.mca' % (rx, rz)
    for genre, fct in (('region', terrain), ('entities', entites), ('poi', interets)):
        src = lire(os.path.join(build, genre, nom)); cible = os.path.join(monde, genre, nom); dst = lire(cible)
        for cx, cz in garde:
            i = (cz & 31) * 32 + (cx & 31)
            if genre != 'region': dst.pop(i, None)
            if i not in src: assert genre != 'region', (cx, cz); continue
            b = zlib.decompress(src[i][0][5:]); q = ret.get((cx, cz), []); b, k = fct(b, q, biome) if genre == 'region' else fct(b, q); n += k
            if genre == 'region': assert i in dst, ('hors du monde exporté', cx, cz)
            dst[i] = (morceau(b), src[i][1]); n['morceaux ' + genre] += 1
        if dst: os.makedirs(os.path.dirname(cible), exist_ok=True); ecrire(cible, dst)
        elif os.path.exists(cible): os.remove(cible)
    return n
if __name__ == '__main__':
    build, cartes, monde = sys.argv[1:4]; biome = (sys.argv[4] if len(sys.argv) > 4 else 'minecraft:plains').encode()
    g = np.fromfile(cartes + '/ville_garde.bin', '<i4', offset=4).reshape(-1, 2).tolist(); r = np.fromfile(cartes + '/ville_retire.bin', '<i2').reshape(-1, 3).tolist(); ret = {}; reg = {}
    for x, y, z in r: ret.setdefault((x >> 4, z >> 4), []).append((x, y, z))
    for cx, cz in g: reg.setdefault((cx >> 5, cz >> 5), []).append((cx, cz))
    t = C()
    with Pool(4) as pool:
        for n in pool.imap_unordered(un, [(build, monde, a, b, l, {k: ret[k] for k in l if k in ret}, biome) for (a, b), l in reg.items()]): t += n
    print('ville posée, remontée de %d blocs, biome %s :' % (MONTE, biome.decode())); [print('  %-28s %d' % kv) for kv in sorted(t.items())]; print('  arbres coupés demandés       %d' % len(r))
