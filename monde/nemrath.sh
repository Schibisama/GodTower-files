#!/bin/bash
# La ville de Nemrath sur le monde du serveur (accord ecrit de Schibi, 29/12). Appele par installer.sh.
# mode=cle : cree la cle qui ouvre les plans (gardee sur le serveur, jamais ici) et ecrit sa moitie publique dans le journal.
# mode=nemrathessai : lecture seule, pose la ville sur une copie prise sur le serveur ouvert et la controle.
# mode=nemrath : arret, sauvegarde (monde touche, fiches), pose, controle, envoi verifie, echange, relance. Rien n'est echange si un controle rate.
# Plans chiffres : monde/nemrath.bin (AES) et monde/nemrath.cle (cle AES chiffree en RSA). Journal public : des comptes seulement.
set -Eeuo pipefail; trap 'echo "Arret inattendu, ligne $LINENO"' ERR
mode=$1; fin() { echo "$1"; exit 1; }
[ -n "$EMPREINTE" ] || fin "Empreinte SFTP absente : arret."
for i in 1 2 3; do command -v lftp > /dev/null && break; timeout 100 sudo apt-get install -y -qq lftp > /dev/null 2>&1 || timeout 100 sudo apt-get update -qq > /dev/null 2>&1 || true; done; command -v lftp > /dev/null || fin "lftp introuvable : rien n'est change."
[ "$mode" = cle ] || { python3 -m venv /tmp/ve > /dev/null; /tmp/ve/bin/pip install -q numpy scipy 2>&1 | tail -3 || true; export PATH=/tmp/ve/bin:$PATH
python3 -I -c 'import numpy, scipy.ndimage' || fin "Outils de calcul absents : rien n'est change."; }
echo "Outils prets."
if [ "${PORT:-22}" = "22" ]; then nom="$HOTE"; else nom="[$HOTE]:$PORT"; fi
mkdir -p ~/.ssh; printf '%s\n' "$EMPREINTE" | grep -oE '(ssh-[a-z0-9-]+|ecdsa-sha2-[a-z0-9-]+) [A-Za-z0-9+/=]+' | sed "s|^|$nom |" > ~/.ssh/known_hosts; chmod 600 ~/.ssh/known_hosts
S() { lftp -c "set cmd:fail-exit yes; set sftp:auto-confirm no; set net:max-retries 4; set net:timeout 40; open --env-password -u $UTIL -p ${PORT:-22} sftp://$HOTE; $1"; }
liste() { S "cls -1 $1" | tr -d '\r' | sed 's|/$||; s|.*/||'; }
T=$(mktemp -d); K=/nemrath.cle.pem; racine=$(liste "/")
if [ "$mode" = cle ]; then
  if ! printf '%s\n' "$racine" | grep -qx "${K#/}"; then openssl genrsa -out "$T/k" 3072 2> /dev/null; S "put $T/k -o $K" > /dev/null; S "chmod 600 $K" > /dev/null 2>&1 || true; else S "get $K -o $T/k" > /dev/null; fi
  echo "Moitie publique :"; openssl rsa -in "$T/k" -pubout 2> /dev/null; exit 0
fi
S "get $K -o $T/k" > /dev/null; mkdir "$T/p"; openssl pkeyutl -decrypt -inkey "$T/k" -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 -in monde/nemrath.cle -out "$T/aes"; openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$T/aes" -in monde/nemrath.bin | tar xz -C "$T/p"; P=$T/p; echo "Plans ouverts."
S "get /server.properties -o $T/sp" > /dev/null; M=$(tr -d '\r' < "$T/sp" | sed -n 's/^level-name=//p'); M=${M:-world}; : > "$T/sp"
[[ "$M" =~ ^[A-Za-z0-9_-]+$ ]] || fin "Nom du monde inattendu : arret."
la=$(liste "/$M/"); printf '%s\n' "$la" | grep -qx level.dat || fin "Dossier du monde introuvable : arret."
W=$T/w; N=$T/neuf; F=""; for x in -4 -3 -2 -1 0 1; do for z in -2 -1 0 1 2; do F="$F r.$x.$z.mca"; done; done
prendre() { rm -rf "$W" "$N"; mkdir -p "$W" "$N"; local d f c; for d in region entities poi; do mkdir -p "$W/$d"; if printf '%s\n' "$la" | grep -qx "$d"; then l=$(liste "/$M/$d/"); c=""; for f in $F; do if printf '%s\n' "$l" | grep -qxF "$f"; then c="$c; get /$M/$d/$f -o $W/$d/$f"; fi; done; [ -z "$c" ] || S "${c#; }" > /dev/null; fi; done; echo "Fichiers pris : $(find "$W" -name '*.mca' | wc -l)"; }
poser() {
  python3 -I "$P/nemrath_lire.py" "$W" "$T/reel.npz"; python3 -I "$P/nemrath_relief.py" "$P/carte.npz" "$P/sol.npz" "$P/relief.npz" "$T/reel.npz" | tee "$T/rel"
  python3 -I - "$T/rel" <<'PY' || fin "Le raccord avec le monde n'est pas bon : rien n'est change."
import re, sys
s = open(sys.argv[1], encoding='utf-8').read(); m = re.search(r'marche au bord de la zone : max (\d+)  part > 2 blocs ([\d.]+)', s); sys.exit(0 if m and float(m[2]) < .02 and 'au bord : False' in s else 1)
PY
  python3 -I "$P/nemrath_poser.py" "$W" "$P/relief.npz" "$P/ville.npz" "$P/palette.json" "$P/bes.json" "$P/especes.bin" "$N" voir | tee "$T/bord"
  python3 -I - "$T/bord" <<'PY' || fin "Le bord du monde ne ressemble pas a nos cartes : rien n'est change."
import re, sys
m = re.search(r'comparé : (\d+) colonnes, écart nul ([\d.]+) %, 1 bloc au plus ([\d.]+) %', open(sys.argv[1], encoding='utf-8').read()); sys.exit(0 if m and int(m[1]) > 5000 and float(m[3]) > 93 else 1)
PY
  python3 -I "$P/nemrath_poser.py" "$W" "$P/relief.npz" "$P/ville.npz" "$P/palette.json" "$P/bes.json" "$P/especes.bin" "$N"
  mkdir -p "$T/vu/region"; rm -f "$T"/vu/region/*; cp "$W"/region/*.mca "$T/vu/region/"; cp "$N"/region/*.mca "$T/vu/region/"; python3 -I "$P/nemrath_controle.py" "$T/vu" "$P/relief.npz" "$P/ville.npz" "$P/palette.json" | tee "$T/ctl"; grep -q "différents 0," "$T/ctl" || fin "La ville relue n'est pas celle du plan : rien n'est change."; }
if [ "$mode" = nemrathlire ]; then prendre; python3 -I "$P/nemrath_lire.py" "$W" "$T/reel.npz" "$P/carte.npz"; exit 0; fi
if [ "$mode" = nemrathessai ]; then
  prendre; poser; mkdir -p "$T/a/playerdata"; S "get /$M/level.dat -o $T/a/level.dat; mirror --include-glob *.dat /$M/playerdata $T/a/playerdata" > /dev/null; python3 -I monde/adapter.py "$T/a/level.dat" "$T/a/playerdata"
  echo "Taille du monde : $(S "du -sm /$M" | awk '{print $1}' | tail -1) Mo. Essai fini, rien n'a change."; exit 0
fi
[ "$mode" = nemrath ] || fin "Ordre inconnu"
B=/sauvegarde_avant_nemrath; if printf '%s\n' "$racine" | grep -qx "${B#/}" || printf '%s\n' "$la" | grep -qx nemrath_neuf; then fin "Reste d'une pose precedente : a regarder avant."; fi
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
prendre; poser
mkdir -p "$T/a/playerdata"; S "get /$M/level.dat -o $T/a/level.dat; mirror --include-glob *.dat /$M/playerdata $T/a/playerdata" > /dev/null; cp -r "$T/a" "$T/avant"
# sauvegarde COMPLETE du monde et des fiches, sur le serveur ; tailles comparees partout, fichiers qui vont changer relus octet par octet
S "mirror --parallel=8 --no-perms /$M $T/tout" > /dev/null; for d in region entities poi; do for f in $(ls "$W/$d" 2>/dev/null); do cmp -s "$W/$d/$f" "$T/tout/$d/$f" || fin "Copie du monde incomplete."; done; done; echo "Monde copie : $(du -sm "$T/tout" | cut -f1) Mo, $(find "$T/tout" -type f | wc -l) fichiers"
S "mkdir $B; mirror -R --parallel=8 --no-perms $T/tout $B/monde" > /dev/null || fin "Sauvegarde refusee (place ?)."
S "mirror -R --dry-run --ignore-time --no-perms $T/tout $B/monde" > "$T/reste" || fin "Sauvegarde illisible."; [ "$(grep -cE '^(get|put)' "$T/reste" || true)" = 0 ] || fin "Sauvegarde incomplete."
for d in region entities poi; do c=""; mkdir -p "$T/relu/$d"; for f in $(ls "$W/$d" 2>/dev/null); do c="$c; get $B/monde/$d/$f -o $T/relu/$d/$f"; done; [ -z "$c" ] || S "${c#; }" > /dev/null; diff -rq "$W/$d" "$T/relu/$d" > /dev/null || fin "Sauvegarde abimee."; done
S "mirror $B/monde/playerdata $T/relu/playerdata; get $B/monde/level.dat -o $T/relu/level.dat" > /dev/null; diff -rq "$T/tout/playerdata" "$T/relu/playerdata" > /dev/null && cmp -s "$T/tout/level.dat" "$T/relu/level.dat" || fin "Sauvegarde des fiches abimee."; rm -rf "$T/tout"; echo "Sauvegarde complete faite et verifiee."
python3 -I monde/adapter.py "$T/a/level.dat" "$T/a/playerdata" || fin "Fiches illisibles."
S "mkdir /$M/nemrath_neuf; mirror -R --parallel=6 --no-perms $N /$M/nemrath_neuf" > /dev/null; S "mirror --parallel=6 /$M/nemrath_neuf $T/relu2" > /dev/null; diff -rq "$N" "$T/relu2" > /dev/null || fin "Envoi incomplet ou abime."; echo "Envoi verifie, fichier par fichier : $(find "$N" -name '*.mca' | wc -l)"
echange=1
for d in region entities poi; do [ -d "$N/$d" ] || continue; for f in $(ls "$N/$d"); do
  for t in 1 2 3; do if S "rm -f /$M/$d/$f; mv /$M/nemrath_neuf/$d/$f /$M/$d/$f" > /dev/null 2>&1; then break; elif ! S "cls -1 /$M/nemrath_neuf/$d/$f" > /dev/null 2>&1; then break; fi; sleep 5; done
done; done
mkdir -p "$T/fin"; c=""; for f in $(ls "$N/region"); do c="$c; get /$M/region/$f -o $T/fin/$f"; done; S "${c#; }" > /dev/null; for f in $(ls "$N/region"); do cmp -s "$N/region/$f" "$T/fin/$f" || fin "ATTENTION : $f n'est pas en place, serveur laisse arrete (anciens dans la sauvegarde)."; done
S "rm -r /$M/nemrath_neuf; put $T/a/level.dat -o /$M/level.dat; mirror -R --no-perms $T/a/playerdata /$M/playerdata" > /dev/null
dt=$(liste "/$M/data/"); S "mkdir $B/data" > /dev/null
for f in bestiaire_repousse bestiaire_couchages bestiaire_campements chunks raids; do if printf '%s\n' "$dt" | grep -qx "$f.dat"; then S "mv /$M/data/$f.dat $B/data/$f.dat" > /dev/null; fi; done
echo "Ville en place."
ordre start || ordre restart || fin "Relance refusee : a relancer depuis le panneau."
fini=1; for i in $(seq 72); do if ouvert; then break; fi; sleep 5; done; ouvert || fin "Le serveur ne repond pas encore."
sleep 45; S "get /logs/latest.log -o $T/log" > /dev/null; compte() { grep -ciE "$1" "$T/log" || true; }
echo "Serveur relance : demarrage termine $(compte 'Done \(') fois ; morceaux illisibles $(compte "Couldn.t load chunk|Failed to load chunk|is in the wrong location") ; plantage $(compte 'Preparing crash report|Encountered an unexpected exception')"
echo "Anciens fichiers gardes dans ${B#/}."
