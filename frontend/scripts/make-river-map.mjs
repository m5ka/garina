// Makes src/lib/riverMapData.js, the map on the homepage, from real coastlines and rivers: drawn with
// east at the top, like the map on the About page, and plainly, like the Thames on the map of the
// London Underground: every line runs straight or at 45 degrees (src/lib/riverMap.js rounds the corners).
//
//   node scripts/make-river-map.mjs <folder with the two files below>
//
// from Natural Earth (public domain), https://github.com/nvkelso/natural-earth-vector, geojson/:
//   ne_50m_land.geojson, ne_10m_rivers_lake_centerlines.geojson
import { readFileSync, writeFileSync } from 'node:fs'

// the part seen at first, around the Oder
const WIDTH = 124 // north (left) to south (right)
const HEIGHT = 54 // east (top) to west (bottom)
const LAT = [61, 44.8]
const LON = [24, 4.6]
// all that is drawn: from Ireland to the Sea of Azov, and south to Crete
const DRAWN = { left: -40, top: -60, right: 205, bottom: 105 }
const HIDDEN = 5 // how much of that is never dragged into view, so that nothing is seen to end
// how far a line may be from the real one, and the grid its corners are on: more makes it plainer
const COAST = { tolerance: 1.3, grid: 1.5, smallest: 7 } // smallest: area of an island worth showing
const RIVER = { tolerance: 1.5, grid: 1.5 }

const folder = process.argv[2]
const read = (name) => JSON.parse(readFileSync(`${folder}/${name}.geojson`, 'utf8')).features.filter((f) => f.geometry?.coordinates.length)
const project = ([lon, lat]) => [((LAT[0] - lat) / (LAT[0] - LAT[1])) * WIDTH, ((LON[0] - lon) / (LON[0] - LON[1])) * HEIGHT]
const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1])
const same = (a, b) => far(a, b) < 1e-6
const snap = (grid) => (p) => p.map((n) => Math.round(n / grid) * grid)
const area = (ring) => Math.abs(ring.reduce((sum, [x, y], i) => {
  const [px, py] = ring.at(i - 1)
  return sum + px * y - x * py
}, 0)) / 2

/** Douglas–Peucker */
function simplify(line, tolerance) {
  if (line.length < 3) return line
  const [a, b] = [line[0], line.at(-1)]
  const length = far(a, b)
  let most = 0
  let at = 0
  line.forEach((p, i) => {
    const d = length < 1e-6 ? far(a, p) : Math.abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / length
    if (i && i < line.length - 1 && d > most) [most, at] = [d, i]
  })
  if (most <= tolerance) return [a, b]
  return [...simplify(line.slice(0, at + 1), tolerance).slice(0, -1), ...simplify(line.slice(at), tolerance)]
}
/** Each leg as a straight and a slanting piece, in the order that turns less. */
function octilinear(points) {
  const out = [points[0]]
  const angle = (a, b) => Math.atan2(b[1] - a[1], b[0] - a[0])
  const turn = (a, b) => { const d = Math.abs(a - b) % (2 * Math.PI); return Math.min(d, 2 * Math.PI - d) }
  points.slice(1).forEach((q, i) => {
    const p = out.at(-1)
    if (same(p, q)) return
    const [dx, dy] = [q[0] - p[0], q[1] - p[1]]
    const slant = Math.min(Math.abs(dx), Math.abs(dy))
    const step = [Math.sign(dx) * slant, Math.sign(dy) * slant]
    const ways = [[p[0] + step[0], p[1] + step[1]], [q[0] - step[0], q[1] - step[1]]]
    const next = points[i + 2]
    const cost = (m) => {
      const [first, last] = [same(p, m) ? angle(p, q) : angle(p, m), same(m, q) ? angle(p, q) : angle(m, q)]
      return (out.length > 1 ? turn(angle(out.at(-2), p), first) ** 2 : 0) + (next && !same(q, next) ? turn(last, angle(q, next)) ** 2 : 0)
    }
    const m = cost(ways[0]) <= cost(ways[1]) ? ways[0] : ways[1]
    if (!same(m, p) && !same(m, q)) out.push(m)
    out.push(q)
  })
  // without corners that do not turn
  return out.filter((p, i) => !i || i === out.length - 1 || turn(angle(out[i - 1], p), angle(p, out[i + 1])) > 1e-6)
}
/** A ring without the slivers simplifying leaves: where it comes back to itself (closer than
 * `gap`) after a small loop, a lagoon or a spit, that loop is cut off. */
function withoutSlivers(ring, gap, small) {
  const n = ring.length
  for (let i = 0; i < n; i++) {
    const [a, b] = [ring[i], ring[(i + 1) % n]]
    const length2 = far(a, b) ** 2
    for (let k = 2; k < n - 1; k++) {
      // the corners from b on to p, and back to the line from a to b
      const p = ring[(i + 1 + k) % n]
      const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length2))
      const near = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
      if (far(p, near) > gap) continue
      const ahead = Array.from({ length: k + 1 }, (_, j) => ring[(i + 1 + j) % n])
      const behind = Array.from({ length: n - k }, (_, j) => ring[(i + 1 + k + j) % n])
      for (const [loop, rest] of [[ahead, behind], [behind, ahead]]) {
        if (area([near, ...loop]) >= small) continue
        const cut = cleaned([...rest, near])
        if (around(cut) < around(ring) - 0.1) return withoutSlivers(cut, gap, small)
      }
    }
  }
  return ring
}
const around = (ring) => ring.reduce((sum, p, i) => sum + far(p, ring.at(i - 1)), 0)
const cleaned = (ring) => octilinear([...ring, ring[0]].map(snap(COAST.grid))).slice(0, -1)
const tidy = (points) => points.map((p) => p.map((n) => Number(n.toFixed(2))))

// --- land
const box = [[0, DRAWN.left, 1], [0, DRAWN.right, -1], [1, DRAWN.top, 1], [1, DRAWN.bottom, -1]] // axis, where, side kept
/** The part of a ring on the map (Sutherland–Hodgman). */
const clip = (ring) => box.reduce((points, [axis, at, side]) => points.flatMap((p, i) => {
  const from = points.at(i - 1)
  const [now, before] = [p, from].map((q) => (q[axis] - at) * side >= 0)
  const t = (at - from[axis]) / (p[axis] - from[axis])
  const cut = now !== before ? [[from[0] + (p[0] - from[0]) * t, from[1] + (p[1] - from[1]) * t]] : []
  return now ? [...cut, p] : cut
}), ring)
const inside = ([px, py], ring) => ring.reduce((inside, [x1, y1], i) => {
  const [x2, y2] = ring.at(i - 1)
  return y1 > py !== y2 > py && px < ((x2 - x1) * (py - y1)) / (y2 - y1) + x1 ? !inside : inside
}, false)
const coast = read('ne_50m_land').flatMap(({ geometry: g }) => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates)).map(([outer]) => outer)
  .map((ring) => clip(ring.slice(0, -1).map(project)))
  .filter((ring) => ring.length > 2 && area(ring) >= COAST.smallest)
  .map((ring) => {
    // a ring has no ends: it is simplified in two halves
    const half = ring.reduce((best, p, i) => (far(p, ring[0]) > far(ring[best], ring[0]) ? i : best), 0)
    const points = [...simplify(ring.slice(0, half + 1), COAST.tolerance).slice(0, -1), ...simplify([...ring.slice(half), ring[0]], COAST.tolerance)]
    return withoutSlivers(cleaned(points.slice(0, -1)), 1.6, 40)
  })
  .filter((ring) => ring.length > 2 && area(ring) >= COAST.smallest)
  // an island so near the coast that, drawn this plainly, it would lie across it
  .filter((ring, i, all) => !all.some((other) => other !== ring && area(other) > area(ring) && ring.some((p) => inside(p, other))))

// --- rivers, from the source to the mouth. The names are Natural Earth's for their stretches.
const RIVERS = {
  // (from: where it starts on the map, past bends too small for it)
  oder: { names: ['Oder'], source: [18.0, 49.7], from: [18.2, 49.9] },
  vistula: { names: ['Vistula'], source: [18.9, 49.6] },
  elbe: { names: ['Elbe'], source: [15.8, 50.1], from: [15.4, 50.1] },
  rhine: { names: ['Rhein', 'Rhin', 'Rhine', 'Waal'], source: [9.4, 46.7] },
  danube: { names: ['Donau', 'Danube'], source: [8.2, 47.9] },
  dnieper: { names: ['Dnepre', 'Dnepr', 'Dnieper', 'Dnyapro', 'Dnipro'], source: [33.7, 55.9] },
  dniester: { names: ['Dniester'], source: [23, 49.2] },
  thames: { names: ['Thames'], source: [-2, 51.7] },
  seine: { names: ['Seine'], source: [4.7, 47.5] },
  loire: { names: ['Loire'], source: [4.2, 44.8] },
  garonne: { names: ['Garonne', 'Gironde'], source: [0.7, 42.7] },
  rhone: { names: ['Rhône', 'Rhne'], source: [8.4, 46.6] },
  ebro: { names: ['Ebro'], source: [-4, 43] },
  tagus: { names: ['Tajo', 'Tejo'], source: [-1.7, 40.3] },
  douro: { names: ['Duero', 'Douro'], source: [-2.9, 42] },
}
const features = read('ne_10m_rivers_lake_centerlines')

/** Its stretches one after the other, each starting where the last one ended. */
function course({ names, source, from }) {
  const left = features.filter((f) => names.includes(f.properties.name))
    .flatMap(({ geometry: g }) => (g.type === 'LineString' ? [g.coordinates] : g.coordinates))
    .map((line) => line.map((p) => p.slice(0, 2)))
  const out = []
  let at = source
  while (left.length) {
    const next = left.map((line, i) => ({ i, d: Math.min(far(at, line[0]), far(at, line.at(-1))) })).sort((a, b) => a.d - b.d)[0]
    if (out.length && next.d > 0.8) break // another river of that name
    const [line] = left.splice(next.i, 1)
    out.push(...(far(at, line[0]) <= far(at, line.at(-1)) ? line : line.reverse()))
    at = out.at(-1)
  }
  const start = from ? out.reduce((best, p, i) => (far(p, from) < far(out[best], from) ? i : best), 0) : 0
  return out.slice(start).map(project)
}
const isLand = (p) => coast.some((ring) => inside(p, ring))
const onMap = ([x, y]) => x > DRAWN.left && x < DRAWN.right && y > DRAWN.top && y < DRAWN.bottom
/** The nearest open water: where the river has to go on to, since the coast is drawn plainer than it is. */
function sea(from) {
  for (let r = 0; r < 12; r += 0.5) {
    for (let a = 0; a < 8; a++) {
      const p = [from[0] + r * Math.cos((a * Math.PI) / 4), from[1] + r * Math.sin((a * Math.PI) / 4)]
      if (!isLand(p)) return [p[0] + Math.cos((a * Math.PI) / 4), p[1] + Math.sin((a * Math.PI) / 4)]
    }
  }
  return from
}
const rivers = {}
const surveyed = {}
for (const [name, river] of Object.entries(RIVERS)) {
  const all = course(river)
  const line = all.slice(0, all.findIndex((p) => !onMap(p)) >>> 0) // up to where it leaves the map
  const points = simplify(line, RIVER.tolerance).map(snap(RIVER.grid))
  if (isLand(points.at(-1)) && onMap(all.at(-1))) points.push(sea(points.at(-1)))
  rivers[name] = tidy(octilinear(points))
  surveyed[name] = simplify(line, 0.12).map((p) => p.map((n) => Number(n.toFixed(1))))
}

const lines = (o) => Object.entries(o).map(([k, v]) => `  ${k}: ${JSON.stringify(v)},`).join('\n')
writeFileSync(new URL('../src/lib/riverMapData.js', import.meta.url), `// Made by scripts/make-river-map.mjs from Natural Earth (public domain): change that, not this.
export const WIDTH = ${WIDTH}
export const HEIGHT = ${HEIGHT}
export const BOUNDS = ${JSON.stringify([DRAWN.left + HIDDEN, DRAWN.top + HIDDEN, DRAWN.right - HIDDEN, DRAWN.bottom - HIDDEN])} // left, top, right, bottom: how far it can be dragged
export const LAT = ${JSON.stringify(LAT)} // left and right edge
export const LON = ${JSON.stringify(LON)} // top and bottom edge
// the corners of each piece of land; lines run straight or at 45 degrees
export const COAST = [
${coast.map((r) => `  ${JSON.stringify(tidy(r))},`).join('\n')}
]
// the corners of each river, from its source to its mouth
export const RIVERS = {
${lines(rivers)}
}
// their real courses, in the same measure
export const SURVEYED = {
${lines(surveyed)}
}
`)
