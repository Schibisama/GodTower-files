#!/usr/bin/env python3
"""Adapte les fiches du serveur au nouveau monde. Ne touche ni aux inventaires, ni aux niveaux, ni aux guildes.
  python3 -I adapter.py <level.dat> <dossier playerdata>     (remplace les fichiers, relus et compares avant)
level.dat : point de depart, bordure, paquets de donnees. Joueurs : seulement leur place dans l'ancien monde."""
import sys, os, struct, gzip, glob
DEP = (-467, 56, -164); BORD = (-512.0, 0.0, 10240.0); PAQUETS = ['file/godtower_biomes', 'file/worldpainter.zip']
FMT = {1: '>b', 2: '>h', 3: '>i', 4: '>q', 5: '>4s', 6: '>8s'}; PAS = {7: 1, 11: 4, 12: 8}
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
        n = struct.unpack_from('>H', b, p)[0]; nom = b[p + 2:p + 2 + n]; p += 2 + n; v, p = lit(b, p, tt); r[nom] = (tt, v)
def ecr(o, t, v):
    if t in FMT: o += struct.pack(FMT[t], v)
    elif t in PAS: o += struct.pack('>i', len(v) // PAS[t]) + v
    elif t == 8: o += struct.pack('>H', len(v)) + v
    elif t == 9:
        o += struct.pack('>bi', v[0], len(v[1]))
        for x in v[1]: ecr(o, v[0], x)
    else:
        for n, (tt, x) in v.items(): o.append(tt); o += struct.pack('>H', len(n)) + n; ecr(o, tt, x)
        o.append(0)
def lire(f):
    b = gzip.open(f).read(); assert b[:3] == b'\x0a\0\0'; v, p = lit(b, 3, 10); assert p == len(b) and ecrit(v) == b, 'relecture'; return v
def ecrit(v): o = bytearray(b'\x0a\0\0'); ecr(o, 10, v); return bytes(o)
def poser(f, v):
    with gzip.open(f + '.neuf', 'wb') as g: g.write(ecrit(v))
    lire(f + '.neuf'); os.replace(f + '.neuf', f)
D = lambda x: struct.pack('>d', x)
PLACE = (9, (6, [D(DEP[0] + .5), D(DEP[1] + .1), D(DEP[2] + .5)])); NUL = (9, (6, [D(0.0)] * 3))
def retours(t, v):
    """places de retour (donjon, Tour) notees dans l'ancien monde -> depart"""
    n = 0
    if t == 10:
        if v.get(b'Dim', (0, 0))[1] == b'minecraft:overworld' and all(v.get(k, (0,))[0] == 6 for k in (b'X', b'Y', b'Z')):
            for k, q in zip((b'X', b'Y', b'Z'), PLACE[1][1]): v[k] = (6, q)
            n = 1
        for a, b in v.values(): n += retours(a, b)
    elif t == 9:
        for x in v[1]: n += retours(v[0], x)
    return n
def joueur(v):
    ici = v.get(b'Dimension', (8, b'minecraft:overworld'))[1] == b'minecraft:overworld'
    if ici:
        v[b'Pos'] = PLACE; v[b'Motion'] = NUL
        if b'FallDistance' in v: v[b'FallDistance'] = (5, struct.pack('>f', 0.0))
        if b'RootVehicle' in v: v[b'RootVehicle'][1][b'Entity'][1][b'Pos'] = PLACE
    if v.get(b'SpawnDimension', (8, b'minecraft:overworld'))[1] == b'minecraft:overworld':
        for k in (b'SpawnX', b'SpawnY', b'SpawnZ', b'SpawnDimension', b'SpawnForced', b'SpawnAngle'): v.pop(k, None)
    return ici, retours(10, v)
if __name__ == '__main__':
    lev, pd = sys.argv[1:3]; r = lire(lev); d = r[b'Data'][1]
    for k, x in zip((b'SpawnX', b'SpawnY', b'SpawnZ'), DEP): d[k] = (3, x)
    d[b'SpawnAngle'] = (5, struct.pack('>f', -180.0)); d[b'BorderCenterX'] = (6, D(BORD[0])); d[b'BorderCenterZ'] = (6, D(BORD[1]))
    d[b'BorderSize'] = d[b'BorderSizeLerpTarget'] = (6, D(BORD[2])); d[b'BorderSizeLerpTime'] = (4, 0)
    p = d[b'DataPacks'][1]; en = p[b'Enabled'][1][1]
    for x in PAQUETS:
        x = x.encode()
        if x not in en: en.append(x)
        if x in p[b'Disabled'][1][1]: p[b'Disabled'][1][1].remove(x)
    poser(lev, r); n = m = q = 0
    for f in sorted(glob.glob(pd + '/*.dat')): v = lire(f); a, b = joueur(v); poser(f, v); n += 1; m += a; q += b
    print('Fiches relues : %d joueurs, dont %d ramenes au depart ; places de retour corrigees : %d' % (n, m, q))
