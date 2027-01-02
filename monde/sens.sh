#!/bin/bash
# Meubles et tombes de l'ile poses un demi-tour a l'envers (02/01) : remis dans le bon sens. mode=sensessai : lecture seule. mode=sens : arret, sauvegarde, correction, envoi verifie, relance.
set -Eeuo pipefail; trap 'echo "Arret inattendu, ligne $LINENO"' ERR
mode=$1; fin() { echo "$1"; exit 1; }
[ -n "$EMPREINTE" ] || fin "Empreinte SFTP absente : arret."
for i in 1 2 3; do command -v lftp > /dev/null && break; timeout 100 sudo apt-get install -y -qq lftp > /dev/null 2>&1 || timeout 100 sudo apt-get update -qq > /dev/null 2>&1 || true; done; command -v lftp > /dev/null || fin "lftp introuvable : rien n'est change."
{ python3 -m venv /tmp/ve > /dev/null; /tmp/ve/bin/pip install -q numpy scipy 2>&1 | tail -3 || true; export PATH=/tmp/ve/bin:$PATH
python3 -I -c 'import numpy, scipy.ndimage' || fin "Outils de calcul absents : rien n'est change."; }
echo "Outils prets."
if [ "${PORT:-22}" = "22" ]; then nom="$HOTE"; else nom="[$HOTE]:$PORT"; fi
mkdir -p ~/.ssh; printf '%s\n' "$EMPREINTE" | grep -oE '(ssh-[a-z0-9-]+|ecdsa-sha2-[a-z0-9-]+) [A-Za-z0-9+/=]+' | sed "s|^|$nom |" > ~/.ssh/known_hosts; chmod 600 ~/.ssh/known_hosts
S() { lftp -c "set cmd:fail-exit yes; set sftp:auto-confirm no; set net:max-retries 4; set net:timeout 40; open --env-password -u $UTIL -p ${PORT:-22} sftp://$HOTE; $1"; }
liste() { S "cls -1 $1" | tr -d '\r' | sed 's|/$||; s|.*/||'; }
T=$(mktemp -d); K=/nemrath.cle.pem; racine=$(liste "/")
S "get $K -o $T/k" > /dev/null; mkdir "$T/p"; openssl pkeyutl -decrypt -inkey "$T/k" -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 -in monde/ile.cle -out "$T/aes"; openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$T/aes" -in monde/ile.bin | tar xz -C "$T/p"; P=$T/p
S "get /server.properties -o $T/sp" > /dev/null; M=$(tr -d '\r' < "$T/sp" | sed -n 's/^level-name=//p'); M=${M:-world}; : > "$T/sp"
[[ "$M" =~ ^[A-Za-z0-9_-]+$ ]] || fin "Nom du monde inattendu : arret."
la=$(liste "/$M/"); printf '%s\n' "$la" | grep -qx level.dat || fin "Dossier du monde introuvable : arret."
W=$T/w; N=$T/neuf; F=""; for x in 4 5 6 7 8; do for z in -2 -1 0 1 2 3; do F="$F r.$x.$z.mca"; done; done
prendre() { rm -rf "$W" "$N"; mkdir -p "$W" "$N"; local d f c; for d in region entities poi; do mkdir -p "$W/$d"; if printf '%s\n' "$la" | grep -qx "$d"; then l=$(liste "/$M/$d/"); c=""; for f in $F; do if printf '%s\n' "$l" | grep -qxF "$f"; then c="$c; get /$M/$d/$f -o $W/$d/$f"; fi; done; [ -z "$c" ] || S "${c#; }" > /dev/null; fi; done; echo "Fichiers pris : $(find "$W" -name '*.mca' | wc -l)"; }
[ -d "$T/p" ]; cp monde/ile_sens.py "$P/"; unzip -p client/mods/bestiaire-*.jar bestiaire_pieces.json > "$T/pieces.json"; I="python3 -I $P/ile_sens.py"
prendre() { rm -rf "$T/w" "$T/neuf"; mkdir -p "$T/w/region" "$T/neuf"; local l c="" f; l=$(liste "/$M/region/"); for x in 5 6 7; do for z in -1 0 1; do f=r.$x.$z.mca; if printf '%s\n' "$l" | grep -qxF "$f"; then c="$c; get /$M/region/$f -o $T/w/region/$f"; fi; done; done; S "${c#; }" > /dev/null; echo "Fichiers pris : $(ls "$T/w/region" | wc -l)"; }
if [ "$mode" = sensessai ]; then prendre; $I "$T/w" "$T/pieces.json" "$T/neuf"; echo "Essai fini, rien n'a change."; exit 0; fi
[ "$mode" = sens ] || fin "Ordre inconnu"
B=/sauvegarde_avant_sens; if printf '%s\n' "$racine" | grep -qx "${B#/}" || printf '%s\n' "$la" | grep -qx ile_neuf; then fin "Reste d'une pose precedente : a regarder avant."; fi
adr=$(python3 -c "import json;print(json.load(open('launcher-settings.json'))['server'])")
ouvert() { timeout 5 bash -c "exec 3<>/dev/tcp/${adr%:*}/${adr##*:}" 2>/dev/null; }
ordre() {
  local b64 base k c; b64=$(printf %s "$CLE" | base64 -w0)
  for base in https://mine.sttr.io https://api.minestrator.com; do for k in "$CLE" "$b64"; do
    c=$(curl -s -m 30 -o /dev/null -w '%{http_code}' -X PUT "$base/server/$SERVEUR/poweraction" -H "Authorization: Bearer $k" -H 'Content-Type: application/json' -H 'Accept: application/json' -d "{\"poweraction\":\"$1\"}" || true)
    case "$c" in 2*) return 0;; esac
  done; done; return 1; }
ordre stop || fin "Arret refuse : rien n'est change."
echange=0; fini=0
relance() { r=$?; if [ $fini = 0 ] && [ $echange = 0 ]; then ordre start || ordre restart || true; echo "Arret en route : le monde n'a pas change, serveur relance."; fi; exit $r; }; trap relance EXIT
for i in $(seq 60); do if ouvert; then sleep 5; else break; fi; done; sleep 30
if ouvert; then fin "Le serveur ne reste pas arrete."; fi; echo "Serveur arrete."
prendre; $I "$T/w" "$T/pieces.json" "$T/neuf" || fin "Correction refusee : rien n'est change."
mkdir "$T/av"; for f in $(ls "$T/neuf/region"); do cp "$T/w/region/$f" "$T/av/"; done; S "mkdir $B; mirror -R --no-perms $T/av $B/region" > /dev/null || fin "Sauvegarde refusee."; S "mirror $B/region $T/av2" > /dev/null; diff -rq "$T/av" "$T/av2" > /dev/null || fin "Sauvegarde abimee."; echo "Sauvegarde faite et verifiee."
S "mkdir /$M/ile_neuf; mirror -R --parallel=4 --no-perms $T/neuf/region /$M/ile_neuf/region" > /dev/null; S "mirror /$M/ile_neuf/region $T/relu" > /dev/null; diff -rq "$T/neuf/region" "$T/relu" > /dev/null || fin "Envoi incomplet ou abime."; echo "Envoi verifie, fichier par fichier : $(ls "$T/relu" | wc -l)"
echange=1
for f in $(ls "$T/neuf/region"); do for t in 1 2 3; do if S "rm -f /$M/region/$f; mv /$M/ile_neuf/region/$f /$M/region/$f" > /dev/null 2>&1; then break; elif ! S "cls -1 /$M/ile_neuf/region/$f" > /dev/null 2>&1; then break; fi; sleep 5; done; done
mkdir -p "$T/fin"; c=""; for f in $(ls "$T/neuf/region"); do c="$c; get /$M/region/$f -o $T/fin/$f"; done; S "${c#; }" > /dev/null; diff -rq "$T/neuf/region" "$T/fin" > /dev/null || fin "ATTENTION : un fichier n'est pas en place, serveur laisse arrete (anciens dans la sauvegarde)."
S "rm -r /$M/ile_neuf" > /dev/null; echo "Meubles de l'ile remis dans le bon sens."
ordre start || ordre restart || fin "Relance refusee : a relancer depuis le panneau."
fini=1; for i in $(seq 72); do if ouvert; then break; fi; sleep 5; done; ouvert || fin "Le serveur ne repond pas encore."
sleep 45; S "get /logs/latest.log -o $T/log" > /dev/null; compte() { grep -ciE "$1" "$T/log" || true; }
echo "Serveur relance : demarrage termine $(compte 'Done \(') fois ; morceaux illisibles $(compte "Couldn.t load chunk|Failed to load chunk|is in the wrong location") ; plantage $(compte 'Preparing crash report|Encountered an unexpected exception')"
echo "Anciens fichiers gardes dans ${B#/}."
