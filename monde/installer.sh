#!/bin/bash
# Lance par .github/workflows/monde.yml. Chaque dossier retire sur le serveur est nomme en entier ; le nom du monde est controle avant tout.
set -euo pipefail
mode=$(sed -n 's/^mode=\([a-z]*\)$/\1/p' monde/ordre.txt); sha=$(sed -n 's/^sha256=\([0-9a-f]\{64\}\)$/\1/p' monde/ordre.txt); Z=GodTower_Monde.zip
fin() { echo "$1"; exit 1; }
case "$mode" in sens|sensessai) exec bash monde/sens.sh "$mode";; ile|ileessai) exec bash monde/ile.sh "$mode";; cle|nemrathlire|nemrathessai|nemrath) exec bash monde/nemrath.sh "$mode";; essai|installer) ;; *) fin "Ordre inconnu";; esac
[ -n "$EMPREINTE" ] || fin "Empreinte SFTP absente : arret."
sudo apt-get install -y -qq lftp > /dev/null 2>&1
if [ "${PORT:-22}" = "22" ]; then nom="$HOTE"; else nom="[$HOTE]:$PORT"; fi
mkdir -p ~/.ssh; printf '%s\n' "$EMPREINTE" | grep -oE '(ssh-[a-z0-9-]+|ecdsa-sha2-[a-z0-9-]+) [A-Za-z0-9+/=]+' | sed "s|^|$nom |" > ~/.ssh/known_hosts; chmod 600 ~/.ssh/known_hosts
S() { lftp -c "set cmd:fail-exit yes; set sftp:auto-confirm no; set net:max-retries 4; set net:timeout 40; open --env-password -u $UTIL -p ${PORT:-22} sftp://$HOTE; $1"; }
liste() { S "cls -1 $1" | tr -d '\r' | sed 's|/$||; s|.*/||'; }
T=$(mktemp -d)
S "get /server.properties -o $T/sp" > /dev/null
M=$(tr -d '\r' < "$T/sp" | sed -n 's/^level-name=//p'); M=${M:-world}; : > "$T/sp"
[[ "$M" =~ ^[A-Za-z0-9_-]+$ ]] || fin "Nom du monde inattendu : arret."
la=$(liste "/$M/"); printf '%s\n' "$la" | grep -qx level.dat || fin "Dossier du monde introuvable : arret."
echo "Dossiers du monde : $(printf '%s ' $la)"
echo "Fichiers de region actuels : $(liste "/$M/region/" | wc -l) ; taille du monde : $(S "du -sm /$M" | awk '{print $1}' | tail -1) Mo"
mkdir -p "$T/avant/playerdata"
S "get /$M/level.dat -o $T/avant/level.dat; mirror --include-glob *.dat /$M/playerdata $T/avant/playerdata" > /dev/null
echo "Essai sur une copie : $(python3 -I monde/adapter.py "$T/avant/level.dat" "$T/avant/playerdata")"
racine=$(liste "/"); P=$(printf '%s\n' "$racine" | grep -xE 'GodTower_Monde\.zip\.00[1-9]' | sort || true); zip=0; [ -z "$P" ] || zip=1; echo "Morceaux du monde sur le serveur : $(printf '%s ' $P)"
if [ "$mode" = essai ]; then echo "Essai fini, rien n'a change."; exit 0; fi

[ $zip = 1 ] && [ -n "$sha" ] || fin "Zip ou empreinte absents : rien n'est change."
sudo mkdir -p /mnt/gt; sudo chown "$USER" /mnt/gt
for q in $P; do S "pget -n 4 /$q -o /mnt/gt/$q" > /dev/null; done; (cd /mnt/gt && cat GodTower_Monde.zip.00[1-9] > $Z && rm GodTower_Monde.zip.00[1-9]); echo "$sha  /mnt/gt/$Z" | sha256sum -c --quiet || fin "Le zip n'est pas le bon (ou mal copie) : rien n'est change."; echo "Zip recu, empreinte exacte."
unzip -q "/mnt/gt/$Z" -d /mnt/gt/n; N=/mnt/gt/n/GodTower_Monde; n=$(ls $N/region | grep -c '\.mca$'); [ "$n" -ge 400 ] || fin "Zip incomplet : rien n'est change."
# 1) envoi a cote, serveur encore ouvert
printf '%s\n' "$la" | grep -qx nouveau && S "rm -r /$M/nouveau"
S "mkdir /$M/nouveau; mirror -R --parallel=6 --no-perms $N /$M/nouveau" > /dev/null
S "mirror --dry-run -R --no-perms --ignore-time $N /$M/nouveau" > "$T/reste"
# lftp annonce toujours la creation du dossier d'arrivee, meme quand tout y est deja
sed -i -E '\#^mkdir -p sftp://.*/nouveau/?$#d' "$T/reste"; [ ! -s "$T/reste" ] || fin "Envoi incomplet : l'ancien monde reste en place."
echo "Monde envoye et verifie : $n fichiers de region."
# 2) arret
adr=$(python3 -c "import json;print(json.load(open('launcher-settings.json'))['server'])")
ouvert() { timeout 5 bash -c "exec 3<>/dev/tcp/${adr%:*}/${adr##*:}" 2>/dev/null; }
ordre() {
  local b64 base k c; b64=$(printf %s "$CLE" | base64 -w0)
  for base in https://mine.sttr.io https://api.minestrator.com; do for k in "$CLE" "$b64"; do
    c=$(curl -s -m 30 -o /dev/null -w '%{http_code}' -X PUT "$base/server/$SERVEUR/poweraction" -H "Authorization: Bearer $k" -H 'Content-Type: application/json' -H 'Accept: application/json' -d "{\"poweraction\":\"$1\"}" || true)
    case "$c" in 2*) return 0;; esac
  done; done; return 1; }
ordre stop || fin "Arret refuse : rien n'est change."
for i in $(seq 60); do if ouvert; then sleep 5; else break; fi; done; sleep 30
if ouvert; then fin "Le serveur ne reste pas arrete : rien n'est change."; fi; echo "Serveur arrete."
# 3) fiches relues apres l'arret, puis echange
mkdir -p "$T/apres/playerdata"
S "get /$M/level.dat -o $T/apres/level.dat; mirror --include-glob *.dat /$M/playerdata $T/apres/playerdata" > /dev/null
python3 -I monde/adapter.py "$T/apres/level.dat" "$T/apres/playerdata" || { ordre start || true; fin "Fiches illisibles : rien n'est change."; }
for d in region entities poi; do
  if printf '%s\n' "$la" | grep -qx "$d"; then S "rm -r /$M/$d"; fi
  if [ -d "$N/$d" ]; then S "mv /$M/nouveau/$d /$M/$d"; fi
done
S "mirror -R --no-perms $N/datapacks /$M/datapacks; put $T/apres/level.dat -o /$M/level.dat; mirror -R --no-perms $T/apres/playerdata /$M/playerdata" > /dev/null
S "rm -r /$M/nouveau"
# bordure : notre mod impose celle de son fichier de reglages, il faut donc y mettre celle du nouveau monde
S "get /config/bestiaire_monde.json -o $T/bm.json" > /dev/null
python3 -I - "$T/bm.json" <<'PY'
import json, sys
f = sys.argv[1]; d = json.load(open(f, encoding='utf-8')); d.update(centre_x=-512, centre_z=0, taille_monde=10240)
json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
PY
S "put $T/bm.json -o /config/bestiaire_monde.json" > /dev/null; echo "Bordure reglee."
# places notees dans l'ancien monde (repousse, sacs de couchage, campements, coins de peche, cordes, raids) : mises de cote
dt=$(liste "/$M/data/")
for f in bestiaire_repousse bestiaire_couchages bestiaire_campements bestiaire_peche chunks raids; do
  if printf '%s\n' "$dt" | grep -qx "$f.dat"; then S "mv /$M/data/$f.dat /$M/data/$f.dat.ancien_$(date +%s)"; fi
done
echo "Nouveau monde en place : $(liste "/$M/region/" | wc -l) fichiers de region."
ordre start || ordre restart || fin "Relance refusee : a relancer depuis le panneau."
for i in $(seq 72); do if ouvert; then break; fi; sleep 5; done; ouvert || fin "Le serveur ne repond pas encore."
sleep 45; S "get /logs/latest.log -o $T/log" > /dev/null
compte() { grep -ciE "$1" "$T/log" || true; }
echo "Serveur relance : demarrage termine $(compte 'Done \(') fois ; morceaux illisibles $(compte "Couldn.t load chunk|Failed to load chunk|is in the wrong location") ; plantage $(compte 'Preparing crash report|Encountered an unexpected exception')"
for q in $P; do S "rm /$q"; done; echo "Morceaux retires du serveur."
