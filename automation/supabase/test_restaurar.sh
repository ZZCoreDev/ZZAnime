#!/usr/bin/env bash
# Prueba de restaurar.sh sin red ni base: programas de PostgreSQL de mentira, cifrado de verdad y datos inventados.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/bin" "$T/c"; export BIN="$T/bin" FAKE="$T" PASS='una-clave-inventada'
echo '#!/usr/bin/env bash' | tee "$T/bin/initdb" "$T/bin/pg_ctl" > /dev/null
cat > "$T/bin/pg_restore" <<'X'
#!/usr/bin/env bash
case "$*" in
 --list*) grep -q '^COPIA$' "$2" || exit 1; printf '1; 0 1 TABLE DATA auth users x\n2; 0 2 TABLE DATA public "B c" x\n3; 0 3 FUNCTION public f() x\n4; 0 4 POLICY public p x\n';;
 --data-only*) printf 'SET a;\nCOPY auth.users (id) FROM stdin;\n1\nCOPY x FROM stdin;\n\\.\n\nCOPY public."B" (id) FROM stdin;\n\\.\n';;
 *) [ ! -f "$FAKE/errors" ] || { cat "$FAKE/errors" >&2; exit 1; };;
esac
X
cat > "$T/bin/psql" <<'X'
#!/usr/bin/env bash
in=$(cat); case "$in" in *'create role'*) echo "$in" > "$FAKE/prep";; *) printf 'auth.users\t%s\npublic."B"\t0\n' "$(cat "$FAKE/rows")";; esac
X
chmod +x "$T/bin/"*; echo 2 > "$T/rows"
copy(){ printf 'COPIA\n' > "$T/plain"; openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -salt -in "$T/plain" -out "$T/enc" -pass env:PASS; split -b 20 -d -a 2 "$T/enc" "$T/c/supabase-$1.dump.enc.part"; }
run(){ OUT=$(bash "$HERE/restaurar.sh" "$T/c" 2>&1) && CODE=0 || CODE=$?; }
want(){ [ "$CODE" = "$1" ] && grep -qF "$2" <<< "$OUT" || { echo "MAL: esperaba $1 «$2»; salió $CODE: $OUT"; exit 1; }; }
run; want 1 'No hay ninguna copia'
copy "$(date -u -d '-20 days' +%Y%m%d-%H%M)"; run; want 1 'demasiado vieja'
copy "$(date -u -d '-1 day' +%Y%m%d-%H%M)"; touch "$T/c/supabase-$(date -u +%Y%m%d-%H%M)-parcial.dump.enc.part00"; run; want 0 'Copia restaurada de verdad: 2 tablas'
grep -q 'create role anon' "$T/prep"; grep -q 'create schema public' "$T/prep"
echo 1 > "$T/rows"; run; want 1 'Faltan o sobran filas en 1 tablas'; echo 2 > "$T/rows"
printf 'pg_restore: error: could not execute query: ERROR:  role "nuevo" does not exist\nDETAIL: correo@secreto.com\n' > "$T/errors"; run; want 1 'role "nuevo" does not exist'; ! grep -q secreto <<< "$OUT"; rm "$T/errors"
PASS=otra-clave run; want 1 'No se descifra'
echo 'Restaurar la copia: correcto'
