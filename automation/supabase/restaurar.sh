#!/usr/bin/env bash
# 26/12/2026 (Robin): prueba de que la copia semanal de Supabase sirve de verdad. Coge la más nueva, la descifra, la
# restaura en una base de usar y tirar (sin red, dentro de la máquina de GitHub) y cuenta que esté cada fila de cada tabla.
# El registro es público: solo salen fechas y totales de tablas; nunca datos, ni mensajes de error tal cual.
# Uso: PASS=... restaurar.sh CARPETA_DE_COPIAS   (BIN = programas de PostgreSQL 17)
set -euo pipefail
umask 077
COPIES=$(cd "$1" && pwd); BIN=${BIN:-/usr/lib/postgresql/17/bin}; MAX_DAYS=${MAX_DAYS:-9}
[ -n "${PASS:-}" ] || { echo 'Falta la contraseña de la copia.'; exit 1; }
WORK=$(mktemp -d); trap '"$BIN/pg_ctl" -D "$WORK/base" -m immediate stop > /dev/null 2>&1 || true; rm -rf "$WORK"' EXIT

# 1. La copia completa más nueva (una parcial, sin cuentas, no vale como prueba).
NAME=$(ls -1 "$COPIES" | sed -E 's/\.part[0-9]{2}$//' | grep -E '^supabase-[0-9]{8}-[0-9]{4}\.dump\.enc$' | sort -u | tail -1 || true)
[ -n "$NAME" ] || { echo 'No hay ninguna copia completa guardada.'; exit 1; }
WHEN=$(echo "$NAME" | sed -E 's/^supabase-([0-9]{4})([0-9]{2})([0-9]{2})-([0-9]{2})([0-9]{2}).*/\1-\2-\3 \4:\5/')
AGE=$(( ( $(date -u +%s) - $(date -u -d "$WHEN UTC" +%s) ) / 86400 ))
echo "Copia más nueva: $WHEN UTC (hace $AGE días)."
[ "$AGE" -le "$MAX_DAYS" ] || { echo "Es demasiado vieja: la copia semanal no se está haciendo."; exit 1; }
if [ -f "$COPIES/$NAME" ]; then cp "$COPIES/$NAME" "$WORK/copia.enc"; else cat "$COPIES/$NAME".part[0-9][0-9] > "$WORK/copia.enc"; fi
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -in "$WORK/copia.enc" -out "$WORK/copia.dump" -pass env:PASS 2> /dev/null || { echo 'No se descifra con la contraseña guardada.'; exit 1; }
rm "$WORK/copia.enc"
"$BIN/pg_restore" --list "$WORK/copia.dump" > "$WORK/list" 2> /dev/null || { echo 'La copia descifrada está dañada.'; exit 1; }

# 2. Base nueva y vacía, solo por conexión local, con lo que Supabase ya trae puesto.
"$BIN/initdb" -D "$WORK/base" -U postgres -A trust -E UTF8 --locale=C.UTF-8 > /dev/null
mkdir "$WORK/s"; "$BIN/pg_ctl" -D "$WORK/base" -l "$WORK/log" -w -o "-c listen_addresses='' -k $WORK/s -c fsync=off -c max_wal_size=4GB" start > /dev/null
sql(){ "$BIN/psql" -X -q -v ON_ERROR_STOP=1 -h "$WORK/s" -U postgres -d postgres "$@"; }
{ for role in anon authenticated authenticator dashboard_user pgbouncer service_role supabase_admin supabase_auth_admin supabase_etl_admin supabase_privileged_role supabase_read_only_user supabase_realtime_admin supabase_replication_admin supabase_storage_admin; do echo "create role $role;"; done
  echo 'create schema extensions; create extension pgcrypto schema extensions; create extension "uuid-ossp" schema extensions; drop schema public;'
  grep -qE ' SCHEMA - public ' "$WORK/list" || echo 'create schema public;'; } | sql

# 3. Restaurar. Cualquier error cuenta como fallo; se enseña el tipo, no el mensaje (podría llevar datos).
"$BIN/pg_restore" --no-owner -h "$WORK/s" -U postgres -d postgres "$WORK/copia.dump" 2> "$WORK/err" > /dev/null || true
ERRORS=$(grep -c 'error: ' "$WORK/err" || true)
if [ "$ERRORS" -gt 0 ]; then
  echo "La restauración da $ERRORS errores:"
  grep -oE '(role|schema|relation|function|type|extension|constraint|column) "?[A-Za-z0-9_.]+"?(\([a-z, ]*\))? (does not exist|already exists)|violates [a-z-]+ constraint|permission denied for [a-z]+|syntax error|invalid input syntax|out of memory|No space left' "$WORK/err" | sort | uniq -c | sort -rn | head -20 || true
  exit 1
fi

# 4. Contar: las filas que lleva la copia, tabla a tabla, contra las que han quedado en la base.
"$BIN/pg_restore" --data-only -f - "$WORK/copia.dump" | awk '/^COPY .* FROM stdin;$/ && !t {t=$2;n=0;next} t && $0=="\\." {print t"\t"n;t="";next} t {n++}' | sort > "$WORK/copy"
[ "$(wc -l < "$WORK/copy")" -eq "$(grep -c ' TABLE DATA ' "$WORK/list")" ] || { echo 'No se han podido leer todas las tablas de la copia.'; exit 1; }
while IFS=$'\t' read -r table _; do printf "select '%s', count(*) from %s;\n" "${table//\'/\'\'}" "$table"; done < "$WORK/copy" | sql -At -F $'\t' | sort > "$WORK/live"
if ! cmp -s "$WORK/copy" "$WORK/live"; then echo "Faltan o sobran filas en $(diff "$WORK/copy" "$WORK/live" | grep -c '^<' || true) tablas."; exit 1; fi
grep -qP '^auth\.users\t[1-9]' "$WORK/live" || { echo 'La copia no lleva las cuentas.'; exit 1; }
echo "Copia restaurada de verdad: $(wc -l < "$WORK/live") tablas con todas sus filas, $(grep -cE '^[0-9]+; [0-9]+ [0-9]+ FUNCTION ' "$WORK/list" || true) funciones y $(grep -cE '^[0-9]+; [0-9]+ [0-9]+ POLICY ' "$WORK/list" || true) reglas de acceso, sin errores."
