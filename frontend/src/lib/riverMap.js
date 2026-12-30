// The map on the homepage: the waterways around the Oder with east at the top, like the map on the
// About page, and drawn like the Thames on the map of the London Underground. Coast and rivers follow
// the real ones (riverMapData.js); the names are entries of the dictionary.
import { BOUNDS, COAST, HEIGHT, LAT, LON, RIVERS, SURVEYED, WIDTH } from './riverMapData.js'

export { HEIGHT, WIDTH }

/** The part of the map to show, { x, y, width, height }: around a point, but within the bounds. */
export function part([x, y], width, height) {
  const [left, top, right, bottom] = BOUNDS
  const start = (at, size, from, to) => (size >= to - from ? (from + to - size) / 2 : Math.min(Math.max(at - size / 2, from), to - size))
  return { x: start(x, width, left, right), y: start(y, height, top, bottom), width, height }
}

const at = (lat, lon) => ({ x: ((LAT[0] - lat) / (LAT[0] - LAT[1])) * WIDTH, y: ((LON[0] - lon) / (LON[0] - LON[1])) * HEIGHT })

/** A path through these corners, rounded: each by `radius`, or less where the next one is near. */
export function rounded(points, radius, closed = false) {
  const n = points.length
  const towards = (p, q, d) => {
    const t = d / Math.hypot(q[0] - p[0], q[1] - p[1])
    return [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t].map((v) => Number(v.toFixed(2))).join(' ')
  }
  const length = (p, q) => Math.hypot(q[0] - p[0], q[1] - p[1])
  const corners = points.map((p, i) => {
    if (!closed && (!i || i === n - 1)) return p.join(' ')
    const [before, after] = [points.at(i - 1), points[(i + 1) % n]]
    const r = Math.min(radius, length(p, before) / 2, length(p, after) / 2)
    return `${towards(p, before, r)}Q${p.join(' ')} ${towards(p, after, r)}`
  })
  return `M${corners.join('L')}${closed ? 'Z' : ''}`
}
export const landPath = COAST.map((ring) => rounded(ring, 2.5, true)).join('')
export const rivers = Object.keys(RIVERS).map((id) => ({
  id, d: rounded(RIVERS[id], 3), surveyed: `M${SURVEYED[id].map((p) => p.join(' ')).join('L')}`,
}))

/** Where the Oder rises, and where it ends in the sea, whose colour it takes on towards there. */
export const [oderSource, oderMouth] = [RIVERS.oder[0], RIVERS.oder.at(-1)]

// --- the names. id: the number of its entry; word: as stored
export const WATERS = [
  { id: 339, word: 'wadrā', name: 'the Oder', river: 'oder', x: 61, y: 20.8 },
  { id: 1975, word: 'weislā', name: 'the Vistula', river: 'vistula', x: 68.5, y: 14.1 },
  { id: 691, word: 'albī', name: 'the Elbe', river: 'elbe', x: 67.5, y: 36 },
  { id: 3021, word: 'reinas', name: 'the Rhine', river: 'rhine', x: 82, y: 48.4 },
  { id: 2177, word: 'dāneujas', name: 'the Danube', river: 'danube', x: 104, y: 21 },
  { id: 6561, word: 'bēlamari', name: 'the Baltic Sea', x: 46.2, y: 18.5 },
  { id: 331, word: 'kleimari', name: 'the North Sea', x: 49, y: 49 },
  { id: 5399, word: 'dānucabras', name: 'the Dnieper', river: 'dnieper', ...at(50.6, 32.5) },
  { id: 5400, word: 'dānunisdjās', name: 'the Dniester', river: 'dniester', ...at(47.4, 28.1) },
  { id: 682, word: 'tamesī', name: 'the Thames', river: 'thames', ...at(51.5, -2.4) },
  { id: 683, word: 'seiqenī', name: 'the Seine', river: 'seine', ...at(48.4, 1.9) },
  { id: 3178, word: 'legjēs', name: 'the Loire', river: 'loire', ...at(48, -0.3) },
  { id: 5413, word: 'grgmnā', name: 'the Garonne', river: 'garonne', ...at(45.1, 1.2) },
  { id: 5177, word: 'ratān', name: 'the Rhône', river: 'rhone', ...at(44.3, 4) },
  { id: 5406, word: 'tagas', name: 'the Tagus', river: 'tagus', ...at(40.1, -5.7) },
  { id: 3164, word: 'dubrjas', name: 'the Douro', river: 'douro', ...at(40.9, -4.2) },
  { id: 5113, word: 'līras', name: 'the Irish Sea', ...at(53.8, -5) },
]
const people = (families, rows) => rows.map(([id, word, name, lat, lon, size]) => ({ id, word, name, families, size, ...at(lat, lon) }))
/** About where they lived, moved a little where names would touch each other or a river (at the larger size
 * they have on phones too). The last number is how important they are, from 1 to 3, as is how large
 * they are written. Both follow the editors' map of Europe, which has many more; who is on it more than once is here only once. */
export const PEOPLES = [
  ...people(['celtic'], [
    [2903, 'caujas', 'the Boii', 49.6, 14, 3],
    [3250, 'walqāi', 'the Volcae', 49, 16.6, 3],
    [2929, 'kattīn', 'the Cotini', 48.7, 19.4, 1],
    [3240, 'felufeitjas', 'the Helvetii', 47.0, 6.6, 2],
    [3241, 'tauriskas', 'the Taurisci', 46.9, 14.2, 2],
    [3133, 'widnaflakkas', 'the Vindelici', 47.6, 11, 1],
    [3285, 'freimas', 'the Remi', 49.3, 4.4, 2],
    [3131, 'aidwas', 'the Aedui', 47, 4.6, 2],
    [3332, 'balgāi', 'the Belgae', 50.6, 2.7, 2],
    [3245, 'kenagmān', 'the Cenomani', 45.3, 10.3, 2],
    [3342, 'weidnis', 'the Féni, or Irish', 53.2, -7.8, 3],
    [2889, 'kaletān', 'the Caledonians', 57.2, -4.2, 2],
    [3323, 'brgnts', 'the Brigantes', 54.2, -2.2, 2],
    [3293, 'karnawis', 'the Cornovii', 52.7, -2.8, 2],
    [3326, 'karjaltān', 'the Corieltauvi', 53, -0.4, 2],
    [3289, 'frmarikanas', 'the Armoricans', 48.4, -2.4, 2],
    [2931, 'cīturīgs', 'the Bituriges', 46.4, 1.6, 3],
    [3287, 'frwernas', 'the Arverni', 45.4, 2.5, 3],
    [3258, 'aljamragis', 'the Allobroges', 45.2, 6.4, 2],
    [3263, 'kalnāi', 'the Gallaeci', 42.9, -7.8, 3],
    [3260, 'āsdubris', 'the Astures', 42.8, -5.5, 2],
    [5450, 'ferqrān', 'the Querquerni', 42.1, -7.5, 2],
    [3460, 'ibār', 'the Celtiberians', 41.1, -1.7, 3],
    [3261, 'lūsān', 'the Lusitanians', 39.2, -7.1, 3],
    [3262, 'keltikas', 'the Celtici', 38.3, -6.9, 2],
    [3353, 'skardiskas', 'the Scordisci', 44.4, 19.1, 3],
    [3253, 'talistabagjas', 'the Tolistobogii', 39.4, 31.3, 2],
    [3252, 'tektasagis', 'the Tectosages', 39.9, 33.1, 2],
    [3251, 'aigasagis', 'the Aigosages', 39.8, 27.9, 2],
    [5447, 'bebruks', 'the Bebryces', 40.5, 30.5, 2],
  ]),
  // counted as either, or as both
  ...people(['celtic', 'germanic'], [
    [3075, 'tkimras', 'the Cimbri', 56.6, 9.8, 2],
    [2912, 'laugāi', 'the Lugii', 50.5, 18.7, 3],
    [3129, 'eburān', 'the Eburones', 50.6, 5.2, 2],
    [3283, 'nerwis', 'the Nervii', 50.4, 4, 2],
    [3083, 'nemetēs', 'the Nemetes', 48.6, 6.4, 1],
  ]),
  ...people(['germanic'], [
    [3046, 'swekān', 'the Suiones, or Swedes', 59.2, 16.3, 3],
    [3025, 'gaudas', 'the Geats', 58, 13.8, 2],
    [2908, 'erlas', 'the Heruli', 55.9, 14.1, 3],
    [3020, 'karutas', 'the Charudes', 56.6, 8.9, 2],
    [2900, 'eudas', 'the Jutes', 55.8, 8.9, 2],
    [2907, 'ankljas', 'the Angles', 55.1, 10, 2],
    [2905, 'saksān', 'the Saxons', 53, 9.4, 2],
    [3024, 'nqāi', 'the Ingvaeones', 53, 7.8, 3],
    [3074, 'frīsān', 'the Frisii', 52.8, 6.6, 2],
    [3079, 'kamāwas', 'the Chamavi', 52.3, 5.8, 2],
    [3082, 'brktiwarjas', 'the Bructeri', 51.9, 8.2, 2],
    [2971, 'ermnān', 'the Irminones', 51.5, 10.4, 3],
    [2904, 'dlagubardas', 'the Langobards', 53, 12.7, 2],
    [2886, 'rugīn', 'the Rugii', 53.8, 17, 3],
    [3066, 'skeiris', 'the Sciri', 53.5, 19, 3],
    [3450, 'gebets', 'the Gepids', 53.6, 19.9, 3],
    [2981, 'gudān', 'the Goths', 53.7, 20.8, 3],
    [2896, 'brgntjān', 'the Burgundians', 52, 17.5, 3],
    [2898, 'sebnān', 'the Semnones', 52.1, 13.5, 2],
    [2916, 'alwajān', 'the Helvaeones', 51.2, 15.8, 2],
    [2914, 'narwāl', 'the Nahanarvali', 50.5, 17.5, 2],
    [2911, 'wandlas', 'the Vandals', 51.1, 19.6, 3],
    [2968, 'karimntulas', 'the Hermunduri', 50.7, 11.6, 2],
    [3081, 'kattas', 'the Chatti', 50.9, 9.2, 1],
    [2800, 'swēbas', 'the Suebi', 49.4, 9.5, 3],
    [2965, 'margagmān', 'the Marcomanni', 49.4, 10.9, 2],
    [2925, 'catān', 'the Quadi', 49.6, 14.8, 2],
    [3456, 'baskirān', 'the Bastarnae', 48.6, 23.8, 3],
    [3452, 'sedān', 'the Sitones', 60.4, 16.3, 3],
  ]),
  ...people(['eastern'], [
    [2802, 'wenets', 'the Veneti, or Wends', 51.6, 23, 3],
    [2979, 'calndāi', 'the Galindians', 53.4, 22.2, 1],
    [2973, 'aisdjas', 'the Aesti', 55.6, 22.8, 3],
    [2991, 'sūdaujas', 'the Sudovians', 54.4, 23.4, 1],
    [5694, 'newār', 'the Neuri', 51.2, 27.4, 3],
  ]),
  // none of the three
  ...people([], [
    [2927, 'āsān', 'the Osi', 49.1, 18.6, 2],
    [2918, 'kerumnts', 'the Sarmatians', 48.2, 31.2, 3],
    [3351, 'cetāi', 'the Getae, or Dacians', 47, 23.7, 3],
    [2920, 'fannān', 'the Pannonians', 46.4, 17, 3],
    [3349, 'uraitjāi', 'the Rhaetians', 46.5, 10.8, 3],
    [3352, 'liburān', 'the Liburnians', 45.1, 15.9, 2],
    [3264, 'bardulijas', 'the Varduli', 43, -1.3, 2],
    [3076, 'slicār', 'the Ligurians', 44.6, 7.9, 3],
    [1694, 'rasnas', 'the Etruscans', 43.1, 11, 3],
    [3078, 'mbras', 'the Umbrians', 42.7, 11.8, 3],
    [3107, 'tlatjas', 'the Latins', 42, 13, 2],
    [3106, 'afiskas', 'the Oscans', 41.5, 15.3, 3],
    [3458, 'sardāi', 'the Sardinians', 40.1, 10, 3],
    [5455, 'udlurāi', 'the Illyrians', 43.3, 19.1, 3],
    [3098, 'sellān', 'the Greeks', 39.5, 21.9, 3],
    [3097, 'aiwalas', 'the Aeolians', 39.1, 28.7, 3],
    [3095, 'jāwān', 'the Ionians', 37.9, 27.9, 3],
    [3072, 'skudān', 'the Scythians', 47.6, 35.9, 3],
    [3047, 'arjān', 'the Iranians', 47.8, 39, 3],
    [3272, 'tūris', 'the Phoenicians', 37.3, -4.3, 3],
    [5187, 'āfār', 'the Carthaginians', 36.2, 9.3, 3],
  ]),
]
export const FAMILIES = [
  { id: 'celtic', label: 'Celtic', text: 'Celtic peoples had long lived along these rivers when the others came.' },
  { id: 'germanic', label: 'Germanic', text: 'Germanic groups moved south and east from Jutland, inland and along the Baltic coast.' },
  { id: 'eastern', label: 'Baltic and Slavic', text: 'Baltic and Slavic groups came west to the Oder to trade.' },
]
