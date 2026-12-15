"""15/12/2026 (Robin): imagen de un capítulo a partir de lo que su servidor de vídeo enseña en la página pública del reproductor.
VOE publica láminas con fotogramas de todo el capítulo: se elige la mejor escena sin letras. Streamtape publica una imagen HD."""
import io, re
import numpy as np
from PIL import Image
try: import chapter_filter as cf
except ImportError: import filtro as cf
VOE_JUMP = re.compile(r"window\.location\.href\s*=\s*'(https://[a-z0-9.-]+/e/[a-z0-9]+)'")
VOE_BOARD = re.compile(r'<meta name="og:image" content="(https://[a-z0-9.-]+/cache/[a-z0-9]+_storyboard_L)\d\.jpg"')
TAPE = re.compile(r'https://thumb\.tapecontent\.net/thumb/[A-Za-z0-9]+/[A-Za-z0-9]+\.jpg')

def subtitles(im):
    """Trazos blancos (o amarillos) pegados a su borde negro en la franja de abajo o de arriba: nº de columnas con letra."""
    a = np.asarray(im.convert('RGB').resize((320, 180)), dtype='int16'); g = a.min(2); best = 0
    white = (a[..., 0] > 195) & (a[..., 1] > 190); l = a.mean(2); dark = l < 95
    near = np.zeros_like(dark)
    for d in (1, 2): near[:, d:] |= dark[:, :-d]; near[:, :-d] |= dark[:, d:]; near[d:] |= dark[:-d]; near[:-d] |= dark[d:]
    m = white & near
    for y in list(range(0, 34, 4)) + list(range(126, 168, 4)):
        r = m[y:y + 13, 24:296]; cols = r.any(0); runs = np.count_nonzero(np.diff(cols.astype('int8')) == 1); best = max(best, runs if cols.sum() >= 18 else 0)
    return best

def score(im, m):
    """Nota de una escena que ya pasa el filtro: detalle en el centro, luz media, color y contraste."""
    g = np.asarray(im.convert('L'), dtype='float64')
    d = np.abs(np.diff(g, axis=1))[:, :-1]; c = d[35:150, 80:240].mean() / (d.mean() + 1)
    return min(m['nitidez'], 150) / 150 + min(m['zonas'], 1) + min(m['color'], 60) / 60 * .7 + min(m['contraste'], 65) / 65 * .6 + min(c, 1.5) * .6 - abs(m['luz'] - 118) / 118 * .9 - m['blanco'] * 2

def usable(m):
    """Mínimos para una escena que compite con otras 18: luego gana la de mejor nota."""
    return m['luz'] >= 55 and m['oscuro'] <= .42 and m['blanco'] <= .22 and m['luz'] <= 200 and m['contraste'] >= 32 and m['variedad'] >= 4.2 and m['nitidez'] >= 48 and m['zonas'] >= .55 and not m['letras']
GRID = {3: 3, 2: 4}  # lámina L3: 3x3 escenas de 426x240; L2: 4x4 de 320x180 (L1 es 5x5, demasiado pequeña)
def best_frame(boards):
    """boards: [(nivel, lámina)]. Cada escena se recorta un 6 % por arriba y por la derecha: ahí va la marca de la web de origen."""
    options = []
    for level, im in boards:
        n = GRID[level]; w, h = im.width / n, im.height / n
        for i in range(1 if n == 3 else 2, n * n - (1 if n == 3 else 2)):  # sin cabecera ni final
            x, y = i % n * w, i // n * h
            cell = im.crop((round(x) + 2, round(y) + 1, round(x + w) - 2, round(y + h) - 1)); W, H = cell.size
            for k, box in enumerate(((0, .06, .94, 1), (.13, .07, .87, .81))):  # entera; si tiene subtítulos, solo el centro (L3: casi sin ampliar)
                if k and n != 3: break
                f = cell.crop((round(W * box[0]), round(H * box[1]), round(W * box[2]), round(H * box[3]))).resize((320, 180), Image.LANCZOS)
                if subtitles(f) >= 5: continue
                m = cf.medir(f)
                if usable(m): options.append((score(f, m) + (.35 if n == 3 else 0) - .1 * k, level, i, f))
                break
    return max(options, key=lambda x: x[0])[3] if options else None

def page(get, url):
    b = get(url); return b.decode('utf-8', 'replace') if b else ''
def opened(raw):
    try: return cf.abre(raw).convert('RGB')
    except Exception: return None

DIGITS = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
def unpack(t):
    """Texto del guion comprimido (p,a,c,k,e,r) de la página. Solo sustituye palabras: nunca ejecuta nada."""
    # sin expresiones que busquen hacia atrás: una página preparada para ello podía dejarlo colgado
    end = t.find("'.split('|')"); start = t.rfind("}('", 0, max(end, 0))
    if start < 0 or end - start > 300_000: return ''
    seg = t[start + 3:end]; cut = seg.rfind("'"); m = re.search(r"',(\d{1,2}),\d{1,5},$", seg[max(0, cut - 12):cut]) if cut > 0 else None
    if not m or not 2 <= int(m[1]) <= 62: return ''
    a, words, body = int(m[1]), [w if len(w) <= 120 else '' for w in seg[cut + 1:].split('|')], seg[:cut - len(m[0])]
    def name(x): return (name(x // a) if x >= a else '') + DIGITS[x % a]
    d = {name(i): w or name(i) for i, w in enumerate(words)}
    return re.sub(r'\b\w+\b', lambda k: d.get(k[0], k[0]), body)
MP4 = re.compile(r'https://[a-z0-9]{1,8}\.mp4upload\.com/i/\d+/[a-z0-9]+\.jpg')
MIX = re.compile(r'//([a-z0-9-]+\.mxcontent\.net/thumbs/[a-z0-9]+\.jpg)')
def clean(im):
    """Una sola imagen grande (no hay para elegir): filtro estricto y sin la marca de la esquina ni la franja de subtítulos."""
    if not im or im.width < 600 or cf.elegir(im)[2]: return None
    return im.crop((round(im.width * .02), round(im.height * .07), round(im.width * .98), round(im.height * .80)))
def from_tape(get, url):
    m = TAPE.search(page(get, url)); return clean(opened(get(m[0]) or b'')) if m else None
def from_mp4(get, url):
    t = page(get, url); m = MP4.search(t) or MP4.search(unpack(t)); return clean(opened(get(m[0]) or b'')) if m else None
def from_mix(get, url):
    t = page(get, url); m = MIX.search(t) or MIX.search(unpack(t)); return clean(opened(get('https://' + m[1]) or b'')) if m else None
def from_voe(get, url):
    t = page(get, url); m = VOE_JUMP.search(t); t = page(get, m[1]) if m else t; m = VOE_BOARD.search(t)
    if not m: return None
    L = [(k, opened(get(f'{m[1]}{k}.jpg') or b'')) for k in (3, 2)]
    return best_frame([(k, x) for k, x in L if x and 1200 <= x.width <= 1300 and 680 <= x.height <= 740])
def frame(get, links):
    """(fuente, imagen) o (None, None). links: direcciones de reproductor del propio capítulo."""
    for pattern, fn, name in HOSTS:
        for u in [x for x in links if re.match(pattern, x)][:1]:
            im = fn(get, u)
            if im: return name, im
    return None, None
HOSTS = ((r'https://(?:www\.)?streamtape\.com/e/[A-Za-z0-9]+', from_tape, 'streamtape'), (r'https://(?:www\.)?mp4upload\.com/embed-[a-z0-9]+\.html', from_mp4, 'mp4upload'),
         (r'https://voe\.sx/e/[a-z0-9]+', from_voe, 'voe'), (r'https://(?:mixdrop\.[a-z]{2,4}|mxdrop\.to|mixdropjmk\.pw|md[a-z0-9]{6,14}\.(?:pw|com|net))/e/[a-z0-9]+', from_mix, 'mixdrop'))
