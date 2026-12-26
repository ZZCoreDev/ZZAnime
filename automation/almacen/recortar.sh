#!/usr/bin/env bash
# 26/12/2026 (Robin): el almacén privado guardaba para siempre las ~130 versiones que se publican cada día (2,5 GB y subiendo).
# Este recorte deja el estado actual intacto y, del pasado, una foto por día de los últimos DAYS días. Reglas:
#  - el contenido actual tiene que quedar idéntico, archivo por archivo, o no se sube nada;
#  - si alguien ha guardado algo mientras tanto, la subida se rechaza sola (force-with-lease) y no se pierde.
# Uso: recortar.sh REMOTO [subir]      Sin «subir» solo mide.
set -euo pipefail
REMOTE=$1; MODE=${2:-medir}; BRANCH=${BRANCH:-provider-data}; DAYS=${DAYS:-30}; MIN=${MIN:-300}
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
# Lista de versiones: solo fechas, sin descargar contenido.
git init -q --bare "$WORK/lista"; git -C "$WORK/lista" fetch -q --filter=tree:0 "$REMOTE" "+refs/heads/$BRANCH:refs/heads/x"
TIP=$(git -C "$WORK/lista" rev-parse x); git -C "$WORK/lista" log --first-parent --format='%H %cd' --date=format-local:%Y-%m-%d x > "$WORK/todas"
TOTAL=$(wc -l < "$WORK/todas"); FROM=$(date -u -d "-$DAYS days" +%Y-%m-%d)
# La última versión de cada día (el registro va de la más nueva a la más vieja); la primera línea es la actual.
awk -v from="$FROM" 'NR==1||($2>=from&&!($2 in d)){print $1} {d[$2]=1}' "$WORK/todas" | tac > "$WORK/fotos"
KEEP=$(wc -l < "$WORK/fotos"); echo "Versiones guardadas: $TOTAL. Se quedarían: $KEEP (la actual y una por día desde el $FROM)."
if [ "$((TOTAL-KEEP))" -lt "$MIN" ]; then echo 'Todavía no merece la pena recortar.'; exit 0; fi
git init -q --bare "$WORK/nuevo"; cd "$WORK/nuevo"; PREV=''
sed -E 's#(.*)#\1:refs/fotos/\1#' "$WORK/fotos" | xargs git fetch -q --depth 1 "$REMOTE"   # todas de una vez: una sola descarga
while read -r sha; do
  export GIT_AUTHOR_NAME='ZZAnime automation' GIT_AUTHOR_EMAIL='automation@users.noreply.github.com' GIT_COMMITTER_NAME='ZZAnime automation' GIT_COMMITTER_EMAIL='automation@users.noreply.github.com'
  GIT_AUTHOR_DATE=$(git show -s --format=%aI "$sha"); GIT_COMMITTER_DATE=$(git show -s --format=%cI "$sha"); export GIT_AUTHOR_DATE GIT_COMMITTER_DATE
  PREV=$(git commit-tree "$sha^{tree}" ${PREV:+-p "$PREV"} -m "$(git show -s --format=%s "$sha")")
done < "$WORK/fotos"
[ "$(git rev-parse "$PREV^{tree}")" = "$(git rev-parse "$TIP^{tree}")" ] && [ "$(git rev-list --count "$PREV")" -eq "$KEEP" ] || { echo 'El resultado no es idéntico al actual: no se sube nada.'; exit 1; }
git update-ref refs/heads/nuevo "$PREV"
# Empaquetarlo todo falla si falta un solo archivo: es a la vez la comprobación y la medida.
git rev-list --objects nuevo | git pack-objects -q "$WORK/peso" > /dev/null; echo "Ocuparía $(( $(cat "$WORK"/peso-*.pack | wc -c) / 1000000 )) MB."
[ "$MODE" = subir ] || { echo 'Solo medido: no se ha cambiado nada.'; exit 0; }
git push -q --force-with-lease="refs/heads/$BRANCH:$TIP" "$REMOTE" "$PREV:refs/heads/$BRANCH"
[ "$(git ls-remote "$REMOTE" "refs/heads/$BRANCH" | cut -f1)" = "$PREV" ] || { echo 'La rama ha cambiado después de subir: revisar.'; exit 1; }
echo "Recortado: de $TOTAL versiones a $KEEP. El contenido actual es idéntico."
