
from __future__ import annotations

import re
import unicodedata


def _slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


GLOSSARY: list[dict] = [
    {
        "term": "Inflación",
        "category": "Precios",
        "short": "Aumento generalizado y sostenido de los precios de bienes y servicios.",
        "simple": "Es cuando, en general, las cosas se vuelven más caras con el tiempo, así que con el mismo dinero compras menos.",
        "detail": "Se mide con la variación del Índice de Precios al Consumidor (IPC). El BCRP tiene una meta de inflación de 2% con un rango de tolerancia de ±1 punto (1%–3%).",
    },
    {
        "term": "IPC (Índice de Precios al Consumidor)",
        "category": "Precios",
        "short": "Mide el costo de una canasta representativa de bienes y servicios de los hogares.",
        "simple": "Es un 'carrito de compras' fijo cuyo precio se mide cada mes para saber cuánto sube el costo de vida.",
        "detail": "En Perú lo calcula el INEI para Lima Metropolitana y ciudades principales. La inflación es la variación porcentual del IPC.",
    },
    {
        "term": "PBI (Producto Bruto Interno)",
        "category": "Actividad",
        "short": "Valor de todos los bienes y servicios finales producidos en el país en un período.",
        "simple": "Es la suma del valor de todo lo que produce el país. Si crece, la economía suele ir bien.",
        "detail": "Puede medirse por producción, gasto o ingreso. Su variación real anual indica el crecimiento económico.",
    },
    {
        "term": "Tipo de cambio",
        "category": "Sector externo",
        "short": "Precio de una moneda extranjera; cuántos soles cuesta un dólar.",
        "simple": "Es cuántos soles necesitas para comprar un dólar. Si sube, el dólar está más caro.",
        "detail": "El BCRP interviene en el mercado cambiario para reducir volatilidad, no para fijar un nivel. Existe el tipo de cambio compra y venta.",
    },
    {
        "term": "Canon minero",
        "category": "Sector público",
        "short": "Transferencia de ingresos mineros a gobiernos regionales y locales por actividad extractiva.",
        "simple": "Es la parte de las ganancias mineras que las empresas entregan a las regiones donde extraen minerales, para financiar obras y servicios.",
        "detail": "En el BCRP puedes consultar la serie «Canon y regalías» (ingresos del gobierno general, millones de soles). No confundir con la producción minera por departamento (toneladas extraídas).",
    },
    {
        "term": "Tasa de referencia",
        "category": "Política monetaria",
        "short": "Tasa de interés que fija el BCRP para orientar el costo del dinero.",
        "simple": "Es la tasa que usa el Banco Central como 'termostato': la sube para enfriar la economía y frenar precios, o la baja para animarla.",
        "detail": "Es el principal instrumento de política monetaria. Influye en las tasas interbancarias y, con rezago, en créditos y depósitos.",
    },
    {
        "term": "Variación interanual",
        "category": "Estadística",
        "short": "Cambio respecto al mismo mes del año anterior.",
        "simple": "Compara el valor de hoy con el de hace exactamente un año, para ver cuánto cambió sin que confundan las estaciones.",
        "detail": "Útil para eliminar la estacionalidad. También llamada variación año a año o interanual (YoY).",
    },
    {
        "term": "Variación mensual",
        "category": "Estadística",
        "short": "Cambio respecto al mes inmediatamente anterior.",
        "simple": "Muestra cuánto subió o bajó algo de un mes al siguiente.",
        "detail": "Puede ser volátil por efectos estacionales; suele anualizarse o desestacionalizarse.",
    },
    {
        "term": "Media móvil",
        "category": "Estadística",
        "short": "Promedio recalculado en una ventana de tiempo para suavizar la serie.",
        "simple": "Suaviza los saltos de los datos promediando varios meses seguidos, para ver mejor la tendencia.",
        "detail": "Una media móvil de 3 o 12 meses reduce el ruido y revela la dirección de fondo.",
    },
    {
        "term": "Índice base 100",
        "category": "Estadística",
        "short": "Reescala una serie para que el punto inicial valga 100 y comparar cambios relativos.",
        "simple": "Pone el primer valor en 100, así ves fácilmente en porcentaje cuánto creció o cayó desde el inicio.",
        "detail": "Ideal para comparar series con unidades distintas en un mismo gráfico.",
    },
    {
        "term": "Expectativas",
        "category": "Expectativas",
        "short": "Percepción de empresas o personas sobre el futuro de la economía.",
        "simple": "Es lo que la gente y las empresas creen que va a pasar con la economía más adelante.",
        "detail": "El BCRP encuesta expectativas de inflación y de actividad; influyen en decisiones de precios e inversión.",
    },
    {
        "term": "Liquidez",
        "category": "Monetario",
        "short": "Cantidad de dinero disponible o facilidad de convertir un activo en efectivo.",
        "simple": "Es qué tanto dinero 'a la mano' circula, o qué tan fácil es convertir algo en efectivo.",
        "detail": "Agregados como circulante, liquidez en soles y liquidez total miden el dinero en la economía.",
    },
    {
        "term": "Déficit fiscal",
        "category": "Fiscal",
        "short": "Situación en la que los gastos del Estado superan a sus ingresos.",
        "simple": "Es que el Estado gasta más de lo que recauda; lo contrario de un superávit.",
        "detail": "Se financia con deuda. Se mide como porcentaje del PBI para dimensionar su sostenibilidad.",
    },
    {
        "term": "Reservas Internacionales Netas (RIN)",
        "category": "Sector externo",
        "short": "Activos en moneda extranjera que administra el Banco Central.",
        "simple": "Son los ahorros en dólares y oro del país, un colchón ante emergencias económicas.",
        "detail": "Respaldan la estabilidad cambiaria y la confianza; se comparan con meses de importaciones o deuda de corto plazo.",
    },
    {
        "term": "Balanza comercial",
        "category": "Sector externo",
        "short": "Diferencia entre lo que un país exporta y lo que importa.",
        "simple": "Compara lo que el país vende al exterior con lo que compra; si vende más, es positiva (superávit).",
        "detail": "Forma parte de la balanza de pagos. Un superávit aporta divisas al país.",
    },
    {
        "term": "Términos de intercambio",
        "category": "Sector externo",
        "short": "Relación entre los precios de exportación y de importación.",
        "simple": "Indica si lo que vendemos afuera vale más o menos que lo que compramos.",
        "detail": "Para Perú dependen mucho de precios de minerales (cobre, oro). Si mejoran, ingresan más dólares.",
    },
    {
        "term": "Riesgo país",
        "category": "Mercados",
        "short": "Sobrecosto que paga un país para endeudarse frente a un bono de referencia.",
        "simple": "Mide qué tan riesgoso ven los inversionistas prestarle dinero al país.",
        "detail": "Se aproxima con el spread EMBIG. Un menor riesgo país abarata el crédito externo.",
    },
    {
        "term": "Recesión",
        "category": "Actividad",
        "short": "Caída sostenida de la actividad económica.",
        "simple": "Es cuando la economía se encoge durante varios meses seguidos.",
        "detail": "Suele definirse como dos trimestres consecutivos de contracción del PBI.",
    },
    {
        "term": "Estanflación",
        "category": "Actividad",
        "short": "Combinación de estancamiento económico con inflación alta.",
        "simple": "Es lo peor de dos mundos: la economía no crece y, aun así, los precios suben.",
        "detail": "Complica la política monetaria porque frenar precios puede enfriar aún más la actividad.",
    },
    {
        "term": "Política monetaria",
        "category": "Política monetaria",
        "short": "Acciones del banco central para controlar la inflación y estabilizar la economía.",
        "simple": "Son las decisiones del Banco Central sobre las tasas y el dinero para cuidar los precios.",
        "detail": "En Perú sigue un esquema de metas de inflación, con la tasa de referencia como instrumento central.",
    },
    {
        "term": "Encaje",
        "category": "Monetario",
        "short": "Proporción de depósitos que los bancos deben mantener inmovilizada.",
        "simple": "Es la parte del dinero de los ahorristas que los bancos no pueden prestar y deben guardar.",
        "detail": "El BCRP usa el encaje (en soles y dólares) como herramienta macroprudencial y de liquidez.",
    },
    {
        "term": "Desestacionalización",
        "category": "Estadística",
        "short": "Ajuste que elimina patrones estacionales recurrentes de una serie.",
        "simple": "Quita los efectos que se repiten cada año (como campañas navideñas) para ver la tendencia real.",
        "detail": "Permite comparar meses consecutivos sin que el calendario distorsione la lectura.",
    },
]

# Variantes con que la interfaz detecta cada término en los textos (antes vivían en una
# copia del glosario en el frontend). NO forman parte del texto indexado en el RAG:
# añadirlas no cambia las fichas del glosario ni obliga a re-embeber. Las equivalencias
# del vocabulario NLQ («dólar» → tipo de cambio) se suman automáticamente.
GLOSSARY_ALIASES: dict[str, list[str]] = {
    "Inflación": ["inflacionario"],
    "Tipo de cambio": ["tc"],
    "Tasa de referencia": ["tasa de interés de referencia", "tasa de política monetaria", "tasa de interés"],
    "Variación interanual": ["interanual", "año a año", "yoy"],
    "Variación mensual": ["mensual", "mes a mes", "mom"],
    "Media móvil": ["promedio móvil"],
    "Índice base 100": ["base 100"],
    "Expectativas": ["expectativa"],
    "Déficit fiscal": ["déficit"],
    "Reservas Internacionales Netas (RIN)": ["reservas internacionales", "reservas"],
}

# Términos solo de interfaz (no se indexan en el RAG para no alterar su corpus).
UI_GLOSSARY_EXTRA: list[dict] = [
    {
        "term": "Tendencia",
        "category": "Estadística",
        "short": "Dirección general de una serie a lo largo del tiempo.",
        "simple": "Es hacia dónde va la línea en general: hacia arriba, hacia abajo o de lado.",
    },
]


def glossary_terms() -> list[dict]:
    """Glosario para la interfaz (GET /glossary): término, alias y definiciones.

    «IPC (Índice de Precios al Consumidor)» se muestra como «IPC» con la forma larga
    como alias. Los alias incluyen las equivalencias del vocabulario NLQ
    (``data/nlq_vocabulario.json``) cuyo destino es el término.
    """
    import json

    from app.paths import DATA_DIR

    def norm(text: str) -> str:
        return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower().strip()

    try:
        vocab = json.loads((DATA_DIR / "nlq_vocabulario.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        vocab = {}
    # Solo equivalencias (la expresión SIGNIFICA el término): los sinónimos son más
    # laxos («economía» ~ PBI) y marcarían palabras que no son el término.
    user_words: dict[str, set[str]] = {}
    for word, target in (vocab.get("equivalencias") or {}).items():
        user_words.setdefault(norm(target), set()).add(word)

    out: list[dict] = []
    for g in GLOSSARY + UI_GLOSSARY_EXTRA:
        raw = g["term"]
        m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", raw)
        display, inner = (m.group(1), m.group(2)) if m else (raw, "")
        aliases = list(GLOSSARY_ALIASES.get(raw, []))
        if inner:
            aliases.append(inner)
        for form in (display, inner):
            aliases.extend(sorted(user_words.get(norm(form), ())) if form else [])
        seen = {norm(display)}
        uniq = []
        for a in aliases:
            if a and norm(a) not in seen:
                seen.add(norm(a))
                uniq.append(a)
        out.append({
            "term": display,
            "aliases": uniq,
            "short": g["short"],
            "simple": g["simple"],
            "category": g.get("category"),
        })
    return out


METHODOLOGY: list[dict] = [
    {
        "title": "Meta de inflación del BCRP",
        "category": "Política monetaria",
        "content": (
            "El Banco Central de Reserva del Perú (BCRP) opera bajo un esquema de metas explícitas de inflación "
            "desde 2002. La meta es una inflación anual de 2%, con un rango de tolerancia de 1% a 3%. "
            "Cuando la inflación proyectada se desvía de la meta, el BCRP ajusta su tasa de referencia. "
            "La inflación se mide con la variación porcentual anual del IPC de Lima Metropolitana."
        ),
    },
    {
        "title": "Frecuencia y rezago de publicación de los datos del BCRP",
        "category": "Datos",
        "content": (
            "Las series del BCRP tienen distintas frecuencias: diaria (tipo de cambio, tasas), mensual (IPC, "
            "producción sectorial, crédito), trimestral y anual (PBI por gasto, cuentas nacionales). "
            "Los datos se publican con rezago: por ejemplo, el IPC del mes se conoce a inicios del mes siguiente y "
            "el PBI mensual con alrededor de dos meses de rezago. Por eso no existen datos de meses aún no publicados."
        ),
    },
    {
        "title": "Desagregación geográfica en el BCRP",
        "category": "Datos",
        "content": (
            "El BCRP publica varios indicadores por departamento: producción minera (cobre, oro, plata, zinc, plomo), "
            "producción y venta de electricidad, crédito y depósitos del sistema financiero, arribos a establecimientos "
            "de hospedaje (turismo), recaudación de la SUNAT, exportaciones, gasto e inversión de gobiernos y afiliados "
            "al SPP. En cambio, la inflación/IPC (solo Lima Metropolitana), el tipo de cambio, la tasa de referencia y "
            "el PBI mensual agregado se publican únicamente a nivel nacional, sin desagregación departamental."
        ),
    },
    {
        "title": "Cómo interpretar variaciones porcentuales",
        "category": "Estadística",
        "content": (
            "Una variación mensual compara un mes con el anterior; una variación interanual (o anual) compara con el "
            "mismo mes del año previo, eliminando estacionalidad. Para indicadores de precios, la inflación 'anual' es "
            "la variación interanual del IPC. Para actividad, el crecimiento suele reportarse en términos interanuales "
            "reales (descontando inflación)."
        ),
    },
    {
        "title": "Sol como moneda y dolarización",
        "category": "Monetario",
        "content": (
            "La moneda del Perú es el sol (S/). La economía peruana mantiene cierta dolarización: parte de los créditos "
            "y depósitos están en dólares. Por eso el BCRP monitorea el tipo de cambio y usa encajes diferenciados en "
            "soles y dólares para reducir riesgos de la dolarización financiera."
        ),
    },
    {
        "title": "Principales exportaciones del Perú",
        "category": "Sector externo",
        "content": (
            "Las exportaciones peruanas son intensivas en minería (cobre y oro representan gran parte del valor), "
            "además de productos tradicionales como harina de pescado y no tradicionales como agroexportación "
            "(arándanos, uvas, paltas). Los términos de intercambio dependen fuertemente del precio internacional de "
            "los metales."
        ),
    },
    {
        "title": "Rol del tipo de cambio en Perú",
        "category": "Sector externo",
        "content": (
            "El BCRP mantiene un régimen de flotación administrada: el tipo de cambio lo determina el mercado, pero el "
            "Banco Central interviene comprando o vendiendo dólares y con instrumentos como swaps cambiarios para "
            "reducir volatilidad excesiva, sin fijar un nivel objetivo."
        ),
    },
]


def glossary_documents() -> list[dict]:
    docs: list[dict] = []
    for g in GLOSSARY:
        content = (
            f"{g['term']}. {g['short']} En términos sencillos: {g['simple']} {g.get('detail', '')}"
        ).strip()
        docs.append({
            "doc_type": "glossary",
            "ref_id": _slug(g["term"]),
            "title": g["term"],
            "category": g.get("category"),
            "content": content,
        })
    return docs


def methodology_documents() -> list[dict]:
    docs: list[dict] = []
    for m in METHODOLOGY:
        docs.append({
            "doc_type": "methodology",
            "ref_id": _slug(m["title"]),
            "title": m["title"],
            "category": m.get("category"),
            "content": f"{m['title']}. {m['content']}",
        })
    return docs
