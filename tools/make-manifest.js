// Usage: node tools/make-manifest.js client > client/manifest.json
// Le dossier client contient mods/, kubejs/, config/, etc. (ce que les joueurs doivent avoir).
const fs = require('fs'), path = require('path'), crypto = require('crypto')
const root = path.resolve(process.argv[2] || 'client')
const settings = fs.existsSync(path.join(root, '..', 'launcher-settings.json'))
  ? JSON.parse(fs.readFileSync(path.join(root, '..', 'launcher-settings.json'), 'utf8')) : {}
function walk(d) {
  return fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(d, e.name)
    return e.isDirectory() ? walk(p) : [p]
  })
}
const files = walk(root).filter((p) => path.basename(p) !== 'manifest.json' || path.dirname(p) !== root).map((p) => {
  const rel = path.relative(root, p).split(path.sep).join('/')
  const buf = fs.readFileSync(p)
  return {
    path: rel,
    sha1: crypto.createHash('sha1').update(buf).digest('hex'),
    size: buf.length,
    ...(rel.startsWith('config/') && settings.configOnce !== false ? { once: true } : {}),
  }
})
// Mods téléchargés depuis leur source officielle (ex. Modrinth) : jamais copiés dans ce dépôt (licences).
for (const e of settings.external || []) files.push({ path: e.path, sha1: e.sha1, size: e.size, url: e.url })
files.sort((a, b) => a.path.localeCompare(b.path))
const seuls = path.join(root, '..', 'ordinateur')
const ordinateur = (fs.existsSync(seuls) ? walk(seuls) : []).map((p) => {
  const rel = path.relative(seuls, p).split(path.sep).join('/'), buf = fs.readFileSync(p)
  return { path: rel, sha1: crypto.createHash('sha1').update(buf).digest('hex'), size: buf.length,
    url: 'https://raw.githubusercontent.com/Schibisama/GodTower-files/main/ordinateur/' + rel.split('/').map(encodeURIComponent).join('/') }
})
console.log(JSON.stringify({
  version: new Date().toISOString(),
  minecraft: settings.minecraft || '1.21.1',
  neoforge: settings.neoforge || '21.1.259',
  managed: settings.managed || ['mods', 'kubejs', 'shaderpacks', 'resourcepacks'],
  server: settings.server || '',
  files,
  // lu par le lanceur PC seulement (Iris et Sodium ne marchent pas sur Android)
  // + le contenu du dossier ordinateur/ de ce dépôt (écran de chargement), donné par son adresse complète
  ordinateur: [...(settings.externalOrdinateur || []).map((e) => ({ path: e.path, sha1: e.sha1, size: e.size, url: e.url })), ...ordinateur],
}, null, 1))
