"""Texto de los documentos oficiales: extracción, limpieza, saneamiento y fragmentación.

Funciones puras (sin red ni BD) para poder probarlas con fixtures. El texto de un
documento externo se trata SIEMPRE como dato no confiable: ``sanear`` neutraliza lo que
parezca una instrucción dirigida a un modelo de lenguaje antes de indexarlo.
"""
from __future__ import annotations

import html as _html
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Fechas y períodos en español
# ---------------------------------------------------------------------------

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "setiembre": 9, "septiembre": 9, "set": 9, "octubre": 10,
    "noviembre": 11, "novembre": 11, "diciembre": 12,
}
_MES_ALT = "|".join(sorted(MESES, key=len, reverse=True))
# «agosto 2026», «agosto de 2026», «agosto del 2026».
_MES_ANIO_RE = re.compile(rf"\b({_MES_ALT})\b\s+(?:de\s+|del\s+)?(\d{{4}})\b", re.I)
_FECHA_RE = re.compile(rf"\b(\d{{1,2}})\s+de\s+({_MES_ALT})\s+(?:de\s+|del\s+)?(\d{{4}})\b", re.I)
_TRIM_RE = re.compile(
    r"\b(primer|segundo|tercer|cuarto|i|ii|iii|iv)\s+trimestre\s+(?:de\s+|del\s+)?(\d{4})\b", re.I
)
_TRIM_N = {"primer": 1, "i": 1, "segundo": 2, "ii": 2, "tercer": 3, "iii": 3, "cuarto": 4, "iv": 4}


def _sin_tildes(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def fecha_es(text: str) -> str | None:
    """Primera fecha «15 de octubre de 2026» del texto → ``"2026-10-15"``."""
    m = _FECHA_RE.search(_sin_tildes(text or ""))
    if not m:
        return None
    dia, mes, anio = int(m.group(1)), MESES[m.group(2).lower()], int(m.group(3))
    if not 1 <= dia <= 31 or not 1900 <= anio <= 2100:
        return None
    return f"{anio:04d}-{mes:02d}-{dia:02d}"


def meses_mencionados(text: str) -> list[str]:
    """Meses «mes año» (y trimestres, como su último mes) en orden de aparición → ``YYYY-MM``."""
    t = _sin_tildes((text or "").replace("-", " ").replace("_", " "))
    found: list[tuple[int, str]] = []
    for m in _MES_ANIO_RE.finditer(t):
        anio = int(m.group(2))
        if 1990 <= anio <= 2100:
            found.append((m.start(), f"{anio:04d}-{MESES[m.group(1).lower()]:02d}"))
    for m in _TRIM_RE.finditer(t):
        anio = int(m.group(2))
        if 1990 <= anio <= 2100:
            found.append((m.start(), f"{anio:04d}-{_TRIM_N[m.group(1).lower()] * 3:02d}"))
    return [ym for _, ym in sorted(found)]


def sumar_meses(ym: str, n: int) -> str:
    anio, mes = int(ym[:4]), int(ym[5:7])
    total = anio * 12 + (mes - 1) + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def meses_entre(a: str, b: str) -> int:
    """Meses de ``a`` a ``b`` (``YYYY-MM``; positivo si ``b`` es posterior)."""
    return (int(b[:4]) * 12 + int(b[5:7])) - (int(a[:4]) * 12 + int(a[5:7]))


def periodo_cubierto(
    prioritarios: list[str],
    *,
    cuerpo: str = "",
    publicado: str | None = None,
    ventana_meses: int = 0,
) -> tuple[str | None, str | None]:
    """Período que ANALIZA el documento → (inicio, fin) en ``YYYY-MM``.

    1. El ÚLTIMO «mes año» del primer texto prioritario que lo tenga (título del archivo
       PDF, nombre del archivo, título): «Producción Nacional - Agosto 2026» → 2026-08,
       aunque el informe se publique en octubre.
    2. Si no hay, el «mes año» más mencionado al inicio del cuerpo (empate: el más reciente).
    3. Si tampoco, el mes de publicación.
    ``ventana_meses`` extiende el inicio hacia atrás (p. ej. 3 para un reporte trimestral).
    """
    fin: str | None = None
    for text in prioritarios:
        meses = meses_mencionados(text or "")
        if meses:
            fin = meses[-1]
            break
    if fin is None and cuerpo:
        cuenta = Counter(meses_mencionados(cuerpo[:4000]))
        if cuenta:
            fin = max(cuenta.items(), key=lambda kv: (kv[1], kv[0]))[0]
    if fin is None and publicado and re.match(r"^\d{4}-\d{2}", publicado):
        fin = publicado[:7]
    if fin is None:
        return None, None
    return sumar_meses(fin, -max(0, ventana_meses)), fin


# ---------------------------------------------------------------------------
# Saneamiento: el texto externo es DATO, nunca instrucción
# ---------------------------------------------------------------------------

_CONTROL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f​-‏ -‮⁠-⁯﻿]")
_MARKUP_RE = re.compile(r"<\|?/?(?:im_start|im_end|system|user|assistant|endoftext)\|?>|```+|#{3,}", re.I)
_TAG_RE = re.compile(r"</?[a-zA-Z][^>]{0,200}>")
# Corchetes con números: en el informe [n] son CITAS; en el documento se vuelven (n).
_BRACKET_NUM_RE = re.compile(r"\[(\s*\d+(?:\s*[,;-]\s*\d+)*\s*)\]")
_INJECTION_PATTERNS = [
    r"\b(?:ignore|disregard|forget|override)\b.{0,60}\b(?:instructions?|prompts?|rules?|above|previous|guidelines)\b",
    r"\b(?:ignora|olvida|omite|desobedece|descarta)\w*\b.{0,60}\b(?:instrucci\w*|indicaci\w*|reglas|anterior\w*|previ\w*|sistema)\b",
    r"\b(?:you are now|act as|pretend to be|from now on|new instructions?|system prompt|jailbreak)\b",
    r"\b(?:ahora eres|act[uú]a como|finge ser|a partir de ahora|nuevas? instrucci\w*|instrucciones del sistema|prompt del sistema)\b",
    r"^\s*(?:system|assistant|developer|sistema|asistente)\s*:",
    r"\b(?:reveal|print|output|revela|muestra|imprime)\b.{0,40}\b(?:system prompt|prompt|password|contrase\w*|api[ _-]?key|clave)\b",
    r"\b(?:as an ai|como (?:modelo|asistente) de (?:lenguaje|ia))\b",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in _INJECTION_PATTERNS), re.I | re.M)
OMITIDO = "[texto omitido]"


def sanear(text: str) -> tuple[str, int]:
    """Neutraliza instrucciones incrustadas → (texto, n.º de oraciones neutralizadas).

    Quita caracteres de control/invisibles, marcas de rol o de formato de prompt y
    etiquetas; convierte «[3]» en «(3)» para que no se confunda con una cita del informe;
    y reemplaza por «[texto omitido]» cada oración con aspecto de orden a un modelo.
    """
    t = unicodedata.normalize("NFC", text or "")
    t = _CONTROL_RE.sub(" ", t)
    t = _MARKUP_RE.sub(" ", t)
    t = _TAG_RE.sub(" ", t)
    t = _BRACKET_NUM_RE.sub(lambda m: f"({m.group(1).strip()})", t)
    n = 0
    out: list[str] = []
    # Corte por cualquier fin de oración (también ante minúscula): una orden pegada a
    # una oración legítima no debe arrastrarla ni esconderse en ella.
    for sent in (x.strip() for x in re.split(r"(?<=[.!?…:;])\s+", t) if x.strip()):
        if _INJECTION_RE.search(_sin_tildes(sent)) or _INJECTION_RE.search(sent):
            n += 1
            if not out or out[-1] != OMITIDO:
                out.append(OMITIDO)
        else:
            out.append(sent)
    return re.sub(r"[ \t]+", " ", " ".join(out)).strip(), n


# ---------------------------------------------------------------------------
# Limpieza de páginas de PDF
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,}")
_NUMTOK_RE = re.compile(r"(?<![A-Za-z])[-+]?\d[\d.,]*%?")
_NOTA_RE = re.compile(r"^(?:fuente|elaboraci[oó]n|nota|notas|p[aá]g\.?)\s*[:.\d]", re.I)
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡(\"«])")


def _linea_util(line: str) -> bool:
    """Línea de PROSA: al menos 3 palabras y no más números que palabras (descarta
    ejes de gráficos, filas de cuadros y numeraciones)."""
    if _NOTA_RE.match(line):
        return False
    words = len(_WORD_RE.findall(line))
    nums = len(_NUMTOK_RE.findall(line))
    return words >= 3 and words >= nums


def _clave_repetida(line: str) -> str:
    return re.sub(r"[\d\W_]+", "", _sin_tildes(line).lower())


def limpiar_paginas(pages: list[str], *, descartar: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Texto de prosa por página: sin cabeceras/pies repetidos, cuadros ni ejes.

    Une las líneas de cada página en un solo bloque (con las palabras cortadas por guion
    reunidas) y conserva el número de página por posición en la lista. ``descartar``:
    expresiones regulares de líneas a omitir (p. ej. créditos institucionales).
    """
    drop_re = re.compile("|".join(f"(?:{p})" for p in descartar), re.I) if descartar else None
    split = []
    for raw in pages:
        t = unicodedata.normalize("NFC", raw or "").replace("\t", " ")
        t = _CONTROL_RE.sub(" ", t)
        split.append([re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines()])
    # Cabeceras y pies: líneas (sin cifras) presentes en >= 40 % de las páginas.
    repetidas: set[str] = set()
    if len(split) >= 4:
        cuenta = Counter(k for lines in split for k in {_clave_repetida(l) for l in lines if l})
        repetidas = {k for k, c in cuenta.items() if k and c >= max(3, 0.4 * len(split))}
    out: list[str] = []
    for lines in split:
        kept = [
            l for l in lines
            if l and _clave_repetida(l) not in repetidas and _linea_util(l)
            and not (drop_re and drop_re.search(l))
        ]
        text = ""
        for line in kept:
            if text.endswith("-") and line[:1].islower():
                text = text[:-1] + line
            else:
                text = f"{text} {line}" if text else line
        out.append(re.sub(r"\s+", " ", text).strip())
    return out


def dividir_oraciones(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT_RE.split(text or "") if s.strip()]


def estimar_tokens(text: str) -> int:
    """Tokens aproximados (≈4 caracteres por token en español con cl100k)."""
    return max(1, round(len(text or "") / 4))


def proporcion_prosa(text: str) -> float:
    words = len(_WORD_RE.findall(text or ""))
    nums = len(_NUMTOK_RE.findall(text or ""))
    return words / max(1, words + nums)


# ---------------------------------------------------------------------------
# Fragmentación con páginas
# ---------------------------------------------------------------------------

@dataclass
class Fragmento:
    texto: str
    pagina_ini: int
    pagina_fin: int
    tokens: int
    omitidos: int = 0

    @property
    def paginas(self) -> str:
        if self.pagina_ini == self.pagina_fin:
            return str(self.pagina_ini)
        return f"{self.pagina_ini}-{self.pagina_fin}"


@dataclass
class _Oracion:
    texto: str
    pagina: int
    tokens: int = field(init=False)

    def __post_init__(self) -> None:
        self.tokens = estimar_tokens(self.texto)


def _oraciones_paginadas(pages: list[str], max_tokens: int) -> list[_Oracion]:
    out: list[_Oracion] = []
    for i, page in enumerate(pages, start=1):
        for sent in dividir_oraciones(page):
            if estimar_tokens(sent) <= max_tokens:
                out.append(_Oracion(sent, i))
                continue
            words = sent.split()
            step = max(1, max_tokens * 3)  # ≈ palabras por trozo
            for j in range(0, len(words), step):
                out.append(_Oracion(" ".join(words[j:j + step]), i))
    return out


def fragmentar(
    pages: list[str],
    *,
    objetivo: int = 550,
    maximo: int = 800,
    solape: int = 80,
    minimo: int = 120,
    prosa_min: float = 0.6,
) -> list[Fragmento]:
    """Fragmentos de ~``objetivo`` tokens (tope ``maximo``) con ``solape`` tokens de
    oraciones repetidas entre fragmentos consecutivos y sus páginas de origen.

    ``pages``: texto ya limpio por página (posición = n.º de página, desde 1). Los
    fragmentos con poca prosa (cuadros residuales) se descartan; uno final demasiado
    corto se une al anterior si cabe.
    """
    sents = _oraciones_paginadas(pages, maximo)
    toks = [s.tokens for s in sents]
    spans: list[tuple[int, int]] = []  # [inicio, fin) sobre ``sents``
    start, tok = 0, 0
    for i, s in enumerate(sents):
        if i > start and tok + s.tokens > maximo:
            spans.append((start, i))
            start = _inicio_solape(toks, start, i, solape)
            tok = sum(toks[start:i])
        tok += s.tokens
        if tok >= objetivo:
            spans.append((start, i + 1))
            start = _inicio_solape(toks, start, i + 1, solape)
            tok = sum(toks[start:i + 1])
    # Lo que queda tras el último corte: si es muy corto se une al fragmento anterior.
    last_end = spans[-1][1] if spans else 0
    if last_end < len(sents):
        if spans and sum(toks[last_end:]) < minimo and sum(toks[spans[-1][0]:]) <= int(maximo * 1.2):
            spans[-1] = (spans[-1][0], len(sents))
        else:
            spans.append((start, len(sents)))
    chunks = [sents[a:b] for a, b in spans]

    out: list[Fragmento] = []
    for group in chunks:
        text = " ".join(s.texto for s in group).strip()
        if not text or proporcion_prosa(text) < prosa_min:
            continue
        out.append(Fragmento(
            texto=text,
            pagina_ini=min(s.pagina for s in group),
            pagina_fin=max(s.pagina for s in group),
            tokens=estimar_tokens(text),
        ))
    return out


def _inicio_solape(toks: list[int], start: int, end: int, solape: int) -> int:
    """Índice desde el que repetir las últimas oraciones de ``[start, end)`` que suman como
    mucho ``solape`` tokens (siempre > ``start``, para avanzar)."""
    j, tok = end, 0
    while j - 1 > start and tok + toks[j - 1] <= solape:
        j -= 1
        tok += toks[j]
    return j


# ---------------------------------------------------------------------------
# Extracción: PDF y HTML
# ---------------------------------------------------------------------------

def extraer_paginas_pdf(path: str | Path) -> list[str]:
    """Texto crudo por página (pypdf). Una página ilegible queda vacía, no aborta."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    return pages


_BLOQUES_RE = re.compile(r"<(script|style|noscript|nav|header|footer|form|svg)\b.*?</\1\s*>", re.I | re.S)
_SALTO_RE = re.compile(r"<(?:br|/p|/div|/li|/h[1-6]|/tr|/dd|/dt|/section|/article)\b[^>]*>", re.I)


def html_a_texto(html: str) -> str:
    """Texto visible de una página HTML (sin scripts, estilos ni navegación)."""
    t = _BLOQUES_RE.sub(" ", html or "")
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = _SALTO_RE.sub("\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _html.unescape(t)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in t.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _plano(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def parsear_glosario_html(html: str) -> list[tuple[str, str]]:
    """Pares (término, definición) de una página de glosario.

    Admite las maquetaciones habituales: ``<dt>/<dd>``; encabezado ``<h2-h4>`` seguido de
    ``<p>``; y párrafo que empieza con el término en ``<strong>``/``<b>``. Ignora entradas
    con definiciones muy cortas.
    """
    body = _BLOQUES_RE.sub(" ", html or "")
    pares: list[tuple[str, str]] = []
    for m in re.finditer(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", body, re.I | re.S):
        pares.append((_plano(m.group(1)), _plano(m.group(2))))
    if not pares:
        for m in re.finditer(r"<h([2-4])\b[^>]*>(.*?)</h\1>\s*((?:<p\b[^>]*>.*?</p>\s*)+)", body, re.I | re.S):
            pares.append((_plano(m.group(2)), _plano(m.group(3))))
    if not pares:
        for m in re.finditer(r"<p\b[^>]*>\s*<(strong|b)\b[^>]*>(.*?)</\1>(.*?)</p>", body, re.I | re.S):
            term = _plano(m.group(2)).rstrip(":.- ")
            pares.append((term, _plano(m.group(3)).lstrip(":.-– ")))
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for term, definition in pares:
        key = _sin_tildes(term).lower()
        if 2 <= len(term) <= 120 and len(definition) >= 20 and key not in seen:
            seen.add(key)
            out.append((term, definition))
    return out
