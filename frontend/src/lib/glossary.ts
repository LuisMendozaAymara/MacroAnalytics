export interface GlossaryTerm {
  term: string
  /** Variantes/sinónimos que también deben detectarse en el texto */
  aliases?: string[]
  short: string
  simple: string
  category?: string
}

export const GLOSSARY: GlossaryTerm[] = [
  {
    term: 'inflación',
    aliases: ['inflacion', 'inflacionario'],
    short: 'Aumento generalizado y sostenido de los precios.',
    simple:
      'Es cuando, en general, las cosas se vuelven más caras con el tiempo, así que con el mismo dinero puedes comprar menos.',
    category: 'Precios',
  },
  {
    term: 'IPC',
    aliases: ['índice de precios al consumidor', 'indice de precios al consumidor'],
    short: 'Índice de Precios al Consumidor: mide el costo de una canasta de bienes y servicios.',
    simple:
      'Es una especie de "carrito de compras" fijo cuyo precio se mide cada mes para saber cuánto sube el costo de vida.',
    category: 'Precios',
  },
  {
    term: 'PBI',
    aliases: ['producto bruto interno', 'pib'],
    short: 'Producto Bruto Interno: valor de todo lo que produce un país.',
    simple:
      'Es la suma del valor de todo lo que produce el país en un período. Si crece, la economía suele ir bien.',
    category: 'Actividad',
  },
  {
    term: 'tipo de cambio',
    aliases: ['tc', 'dólar', 'dolar'],
    short: 'Precio de una moneda extranjera (por ejemplo, cuántos soles cuesta un dólar).',
    simple: 'Es cuántos soles necesitas para comprar un dólar. Si sube, el dólar está más caro.',
    category: 'Sector externo',
  },
  {
    term: 'tasa de referencia',
    aliases: ['tasa de interés de referencia', 'tasa de política monetaria', 'tasa de interes'],
    short: 'Tasa que fija el BCRP para orientar el costo del dinero en la economía.',
    simple:
      'Es la tasa que usa el Banco Central como "termostato": la sube para enfriar la economía y frenar precios, o la baja para animarla.',
    category: 'Política monetaria',
  },
  {
    term: 'variación interanual',
    aliases: ['interanual', 'año a año', 'ano a ano', 'yoy'],
    short: 'Cambio respecto al mismo mes del año anterior.',
    simple:
      'Compara el valor de hoy con el de hace exactamente un año, para ver cuánto cambió sin que confundan las estaciones.',
    category: 'Estadística',
  },
  {
    term: 'variación mensual',
    aliases: ['mensual', 'mes a mes', 'mom'],
    short: 'Cambio respecto al mes inmediatamente anterior.',
    simple: 'Muestra cuánto subió o bajó algo de un mes al siguiente.',
    category: 'Estadística',
  },
  {
    term: 'media móvil',
    aliases: ['promedio móvil', 'promedio movil', 'media movil'],
    short: 'Promedio que se recalcula en una ventana de tiempo para suavizar la serie.',
    simple:
      'Suaviza los saltos de los datos promediando varios meses seguidos, para ver mejor la tendencia.',
    category: 'Estadística',
  },
  {
    term: 'tendencia',
    short: 'Dirección general de una serie a lo largo del tiempo.',
    simple: 'Es hacia dónde va la línea en general: hacia arriba, hacia abajo o de lado.',
    category: 'Estadística',
  },
  {
    term: 'índice base 100',
    aliases: ['base 100', 'indice base 100'],
    short: 'Reescala una serie para que el punto inicial valga 100 y comparar cambios relativos.',
    simple:
      'Pone el primer valor en 100, así puedes ver fácilmente en porcentaje cuánto creció o cayó desde el inicio.',
    category: 'Estadística',
  },
  {
    term: 'expectativas',
    aliases: ['expectativa'],
    short: 'Percepción de empresas o personas sobre el futuro de la economía.',
    simple: 'Es lo que la gente y las empresas creen que va a pasar con la economía más adelante.',
    category: 'Expectativas',
  },
  {
    term: 'liquidez',
    short: 'Cantidad de dinero disponible en la economía o facilidad de convertir algo en efectivo.',
    simple: 'Es qué tanto dinero "a la mano" circula, o qué tan fácil es convertir algo en efectivo.',
    category: 'Monetario',
  },
  {
    term: 'déficit',
    aliases: ['deficit'],
    short: 'Situación en la que los gastos superan a los ingresos.',
    simple: 'Es gastar más de lo que entra; lo contrario de un superávit (ahorro).',
    category: 'Fiscal',
  },
  {
    term: 'reservas internacionales',
    aliases: ['rin', 'reservas'],
    short: 'Activos en moneda extranjera que guarda el Banco Central.',
    simple:
      'Son los ahorros en dólares y oro del país, que sirven de colchón ante emergencias económicas.',
    category: 'Sector externo',
  },
  {
    term: 'balanza comercial',
    short: 'Diferencia entre lo que un país exporta y lo que importa.',
    simple: 'Compara lo que el país vende al exterior con lo que compra; si vende más, es positiva.',
    category: 'Sector externo',
  },
]

const NORMALIZE = (s: string) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')

/** Índice término-normalizado → definición, incluyendo alias. */
const INDEX: { key: string; term: GlossaryTerm }[] = (() => {
  const entries: { key: string; term: GlossaryTerm }[] = []
  for (const t of GLOSSARY) {
    entries.push({ key: NORMALIZE(t.term), term: t })
    for (const alias of t.aliases ?? []) entries.push({ key: NORMALIZE(alias), term: t })
  }
  return entries.sort((a, b) => b.key.length - a.key.length)
})()

export function lookupTerm(word: string): GlossaryTerm | null {
  const norm = NORMALIZE(word)
  return INDEX.find(e => e.key === norm)?.term ?? null
}

/** Devuelve los términos del glosario mencionados en un texto. */
export function findTermsInText(text: string): GlossaryTerm[] {
  const norm = NORMALIZE(text)
  const found = new Map<string, GlossaryTerm>()
  for (const { key, term } of INDEX) {
    const pattern = new RegExp(`\\b${key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`)
    if (pattern.test(norm) && !found.has(term.term)) {
      found.set(term.term, term)
    }
  }
  return Array.from(found.values())
}
