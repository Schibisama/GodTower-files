#!/bin/bash
# mode=arbres (25/12) : corrige les arbres du monde deja en place, sur les fichiers du serveur lui-meme (rien a redeposer).
# 1) arret, 2) copie des fichiers de region ici, 3) correction, 4) envoi a cote et verification, 5) echange, 6) relance. En cas d'echec avant l'echange : le serveur repart tel quel.
set -euo pipefail
fin() { echo "$1"; exit 1; }
T=${T:-$(mktemp -d)}
if [ -z "${ESSAI:-}" ]; then
  [ -n "$EMPREINTE" ] || fin "Empreinte SFTP absente : arret."
  sudo apt-get install -y -qq lftp > /dev/null 2>&1; python3 -m venv /tmp/ve > /dev/null; /tmp/ve/bin/pip install -q numpy scipy > /dev/null 2>&1; export PATH=/tmp/ve/bin:$PATH   # « python3 -I » ne voit pas les outils installes pour l'utilisateur
  python3 -I -c 'import numpy, scipy.ndimage' || fin "Outils de calcul absents : rien n'est change."
  if [ "${PORT:-22}" = "22" ]; then nom="$HOTE"; else nom="[$HOTE]:$PORT"; fi
  mkdir -p ~/.ssh; printf '%s\n' "$EMPREINTE" | grep -oE '(ssh-[a-z0-9-]+|ecdsa-sha2-[a-z0-9-]+) [A-Za-z0-9+/=]+' | sed "s|^|$nom |" > ~/.ssh/known_hosts; chmod 600 ~/.ssh/known_hosts
  S() { lftp -c "set cmd:fail-exit yes; set sftp:auto-confirm no; set net:max-retries 4; set net:timeout 40; open --env-password -u $UTIL -p ${PORT:-22} sftp://$HOTE; $1"; }
  adr=$(python3 -c "import json;print(json.load(open('launcher-settings.json'))['server'])")
  ouvert() { timeout 5 bash -c "exec 3<>/dev/tcp/${adr%:*}/${adr##*:}" 2>/dev/null; }
  ordre() {
    local b64 base k c; b64=$(printf %s "$CLE" | base64 -w0)
    for base in https://mine.sttr.io https://api.minestrator.com; do for k in "$CLE" "$b64"; do
      c=$(curl -s -m 30 -o /dev/null -w '%{http_code}' -X PUT "$base/server/$SERVEUR/poweraction" -H "Authorization: Bearer $k" -H 'Content-Type: application/json' -H 'Accept: application/json' -d "{\"poweraction\":\"$1\"}" || true)
      case "$c" in 2*) return 0;; esac
    done; done; return 1; }
else source "$ESSAI"; fi
liste() { S "cls -1 $1" | tr -d '\r' | sed 's|/$||; s|.*/||'; }
S "get /server.properties -o $T/sp" > /dev/null; M=$(tr -d '\r' < "$T/sp" | sed -n 's/^level-name=//p'); M=${M:-world}; : > "$T/sp"
[[ "$M" =~ ^[A-Za-z0-9_-]+$ ]] || fin "Nom du monde inattendu : arret."
la=$(liste "/$M/"); printf '%s\n' "$la" | grep -qx level.dat || fin "Dossier du monde introuvable : arret."
if printf '%s\n' "$la" | grep -qxE 'region_neuf|region_avant'; then fin "Reste d'un essai precedent (region_neuf ou region_avant) : a regarder avant."; fi
nb=$(liste "/$M/region/" | grep -c '\.mca$'); echo "Fichiers de region sur le serveur : $nb"; [ "$nb" -ge "${MINI:-400}" ] || fin "Ce n'est pas le nouveau monde : arret."
ordre stop || fin "Arret refuse : rien n'est change."
arrete=1; echange=0
relance() { r=$?; if [ $arrete = 1 ] && [ $echange = 0 ]; then ordre start || ordre restart || true; echo "Arret en route : le monde n'a pas change, serveur relance."; fi; exit $r; }; trap relance EXIT
for i in $(seq 60); do if ouvert; then sleep 5; else break; fi; done; sleep "${PAUSE:-30}"
if ouvert; then fin "Le serveur ne reste pas arrete."; fi; echo "Serveur arrete."
mkdir -p "$T/w/region" "$T/neuf"
S "mirror --parallel=6 --include-glob *.mca /$M/region $T/w/region" > /dev/null; [ "$(ls "$T/w/region" | grep -c '\.mca$')" = "$nb" ] || fin "Copie incomplete."
echo "Copie recue."; cp -r --reflink=auto "$T/w/region" "$T/avant"
python3 -I monde/corriger_flore.py appliquer "$T/w" "${CHG:-monde/changements}" "$T/w/region"
for i in 1 2; do python3 -I monde/arbres_ville.py "$T/w" "$T/w/region" | grep -v "autres choses" ; done
(cd "$T/w/region" && for f in *.mca; do cmp -s "$f" "$T/avant/$f" || cp "$f" "$T/neuf/$f"; done); n=$(ls "$T/neuf" | wc -l); echo "Fichiers corriges : $n"; [ "$n" -gt 0 ] || fin "Rien a corriger."
S "mkdir /$M/region_neuf; mkdir /$M/region_avant; mirror -R --parallel=6 --no-perms $T/neuf /$M/region_neuf" > /dev/null
S "mirror --parallel=6 /$M/region_neuf $T/relu" > /dev/null; diff -rq "$T/neuf" "$T/relu" > /dev/null || fin "Envoi incomplet ou abime."
echo "Envoi verifie, fichier par fichier."
c=""; for f in $(ls "$T/neuf"); do c="$c; mv /$M/region/$f /$M/region_avant/$f; mv /$M/region_neuf/$f /$M/region/$f"; done
echange=1
if ! S "${c#; }" > /dev/null; then
  echo "Echange coupe : reprise."; for f in $(ls "$T/neuf"); do
    if liste "/$M/region_neuf/" | grep -qxF "$f"; then
      if liste "/$M/region/" | grep -qxF "$f"; then S "mv /$M/region/$f /$M/region_avant/$f"; fi; S "mv /$M/region_neuf/$f /$M/region/$f"; fi; done; fi
[ "$(liste "/$M/region/" | grep -c '\.mca$')" = "$nb" ] || fin "ATTENTION : il manque des fichiers, serveur laisse arrete (anciens dans region_avant)."
ordre start || ordre restart || fin "Relance refusee : a relancer depuis le panneau."
arrete=0; for i in $(seq 72); do if ouvert; then break; fi; sleep 5; done; ouvert || fin "Le serveur ne repond pas encore (anciens fichiers dans region_avant)."
sleep "${PAUSE:-45}"; S "get /logs/latest.log -o $T/log" > /dev/null; compte() { grep -ciE "$1" "$T/log" || true; }
ko=$(compte "Couldn.t load chunk|Failed to load chunk|is in the wrong location"); pl=$(compte 'Preparing crash report|Encountered an unexpected exception')
echo "Serveur relance : demarrage termine $(compte 'Done \(') fois ; morceaux illisibles $ko ; plantage $pl"
if [ "$ko" = 0 ] && [ "$pl" = 0 ]; then S "rm -r /$M/region_avant; rmdir /$M/region_neuf"; echo "Anciens fichiers retires."; else echo "Anciens fichiers gardes dans region_avant."; fi
