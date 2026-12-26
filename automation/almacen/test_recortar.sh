#!/usr/bin/env bash
# Prueba de recortar.sh con un almacén inventado en esta misma máquina.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; export MIN=5
git init -q --bare "$T/r"; git -C "$T/r" config uploadpack.allowFilter true; git -C "$T/r" config uploadpack.allowAnySHA1InWant true
git init -q "$T/w"; cd "$T/w"; git config user.name x; git config user.email x@x; git config core.autocrlf false; mkdir state
save(){ echo "$1" > state/dato.json; echo "$RANDOM" > "state/pub-$1.bin"; rm -f "state/pub-$(($1-1)).bin"; git add -A; GIT_AUTHOR_DATE="$2" GIT_COMMITTER_DATE="$2" git commit -qm "v$1"; }
n=0; for day in 40 35 3 2 1 0; do for hour in 01 05 09; do n=$((n+1)); save $n "$(date -u -d "-$day days" +%Y-%m-%d)T$hour:00:00Z"; done; done
R="file://$T/r"; git push -q "$R" HEAD:refs/heads/provider-data; OLD=$(git -C "$T/r" rev-parse provider-data); TREE=$(git -C "$T/r" rev-parse 'provider-data^{tree}')
OUT=$(bash "$HERE/recortar.sh" "$R"); grep -q 'guardadas: 18. Se quedarían: 4 ' <<< "$OUT"; grep -q 'no se ha cambiado nada' <<< "$OUT"; [ "$(git -C "$T/r" rev-parse provider-data)" = "$OLD" ]
OUT=$(MIN=500 bash "$HERE/recortar.sh" "$R" subir); grep -q 'no merece la pena' <<< "$OUT"; [ "$(git -C "$T/r" rev-parse provider-data)" = "$OLD" ]
# Otro proceso guarda algo mientras se recorta: no se sube nada y lo suyo sigue ahí.
printf '#!/bin/sh\nexit 1\n' > "$T/r/hooks/pre-receive"; chmod +x "$T/r/hooks/pre-receive"; ! bash "$HERE/recortar.sh" "$R" subir > /dev/null 2>&1; [ "$(git -C "$T/r" rev-parse provider-data)" = "$OLD" ]; rm "$T/r/hooks/pre-receive"
OUT=$(bash "$HERE/recortar.sh" "$R" subir); grep -q 'de 18 versiones a 4' <<< "$OUT"
[ "$(git -C "$T/r" rev-parse 'provider-data^{tree}')" = "$TREE" ]; [ "$(git -C "$T/r" rev-list --count provider-data)" = 4 ]
[ "$(git -C "$T/r" log --format=%s provider-data | tr '\n' ' ')" = 'v18 v15 v12 v9 ' ]
# La cadena sigue guardando encima como siempre, desde una copia nueva de profundidad 1.
git clone -q --depth 1 --branch provider-data "$R" "$T/c"; cd "$T/c"; git config user.name x; git config user.email x@x; echo z > state/dato.json; git commit -qam v19; git push -q origin HEAD:provider-data; [ "$(git -C "$T/r" rev-list --count provider-data)" = 5 ]
echo 'Recortar el almacén: correcto'
