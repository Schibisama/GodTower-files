'use strict'
// Etat reel du serveur : la question que pose la liste des serveurs de Minecraft (« status »), sans rejoindre.
const net = require('net')
const TAILLE_MAX = 262144

function varint(n) { const o = []; n >>>= 0; do { let b = n & 127; n >>>= 7; if (n) b |= 128; o.push(b) } while (n); return Buffer.from(o) }
function lire(b, p) { let v = 0; for (let i = 0; i < 5; i++) { if (p + i >= b.length) return null; const x = b[p + i]; v |= (x & 127) << (7 * i); if (!(x & 128)) return [v >>> 0, p + i + 1] } throw new Error('varint') }
function paquet(...m) { const c = Buffer.concat(m); return Buffer.concat([varint(c.length), c]) }

// adresse « hote:port » deja verifiee ; rend { enLigne, joueurs, max }, ne leve jamais
function etatServeur(adresse, delai = 6000) {
  return new Promise((rendre) => {
    const [hote, port] = [adresse.split(':')[0], Number(adresse.split(':')[1] || 25565)]
    let recu = Buffer.alloc(0), fini = false
    const s = net.connect({ host: hote, port })
    const fin = (r) => { if (fini) return; fini = true; clearTimeout(t); s.destroy(); rendre(r) }
    const t = setTimeout(() => fin({ enLigne: false }), delai)
    s.on('error', () => fin({ enLigne: false })); s.on('close', () => fin({ enLigne: false }))
    s.on('connect', () => {
      const h = Buffer.from(hote, 'utf8'), p = Buffer.alloc(2); p.writeUInt16BE(port)
      s.write(Buffer.concat([paquet(varint(0), varint(767), varint(h.length), h, p, varint(1)), paquet(varint(0))]))
    })
    s.on('data', (d) => {
      recu = Buffer.concat([recu, d])
      if (recu.length > TAILLE_MAX) return fin({ enLigne: false })
      try {
        const l = lire(recu, 0); if (!l) return
        if (l[0] > TAILLE_MAX) return fin({ enLigne: false })
        if (recu.length < l[1] + l[0]) return
        const id = lire(recu, l[1]), n = lire(recu, id[1])
        const j = JSON.parse(recu.subarray(n[1], n[1] + n[0]).toString('utf8'))
        const nb = (x) => Number.isInteger(x) && x >= 0 && x < 1e6 ? x : null
        fin({ enLigne: true, joueurs: nb(j.players && j.players.online), max: nb(j.players && j.players.max) })
      } catch { fin({ enLigne: false }) }
    })
  })
}
module.exports = { etatServeur }
