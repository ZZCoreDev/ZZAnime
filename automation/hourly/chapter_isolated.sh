#!/usr/bin/env bash
# 15/12/2026 (Robin): las páginas e imágenes de fuera se abren como otro usuario, sin llaves ni acceso a la carpeta de trabajo.
# Aunque una imagen preparada engañara al lector, desde ahí no se ve ninguna llave ni se puede tocar nada del canal.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; BOX="$(mktemp -d /tmp/zzimg.XXXXXX)"; trap 'sudo rm -rf "$BOX"' EXIT
chmod o-rwx "$GITHUB_WORKSPACE" "$RUNNER_TEMP"
id zzimg >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin zzimg
mkdir "$BOX/code" "$BOX/data"; cp "$HERE"/chapter_{images,frames,match,filter}.py "$HERE/chapter-anilist.json" "$HERE/chapter-requirements.txt" "$BOX/code/"
python3 "$HERE/chapter_images.py" --export "$BOX/data"
sudo chown -R zzimg:zzimg "$BOX"
box(){ sudo -u zzimg env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$BOX" PYTHONPATH="$BOX/lib" ZZ_DATA="$BOX/data" "$@"; }
if box test -r "$GITHUB_WORKSPACE/data/.git/config" || box sudo -n true 2>/dev/null; then echo 'chapter images: not isolated, skipped'; exit 1; fi
cd /; box python3 -m pip install --quiet --no-cache-dir --only-binary :all: --require-hashes --target "$BOX/lib" -r "$BOX/code/chapter-requirements.txt"
box timeout 120 python3 "$BOX/code/chapter_images.py"
sudo pkill -KILL -u zzimg || true
sudo chown -R "$(id -u):$(id -g)" "$BOX"
python3 "$HERE/chapter_images.py" --import "$BOX/data"
