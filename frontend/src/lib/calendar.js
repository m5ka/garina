// The Oderian calendar, as the homepage shows it: a lunar one, which counts nights.
//
// A night is a whole number (see night.js). The months are the same everywhere (they turn at a fixed
// hour in UTC+1); only when it is dusk depends on where one is. The constants marked "not confirmed" are proposals that the editors may still change.
import { MoonPhase, SearchMoonPhase, Seasons } from 'astronomy-engine'

const DAY = 864e5 // in milliseconds
/** When a night begins (night.js) for new moons and solstices: 18:00 in UTC+1, wherever the visitor is (not confirmed). */
const SKY_DUSK = 17 * 36e5 // in UTC
/** The night of each month on which its weeks begin (not confirmed). */
const WEEK_STARTS = [1, 8, 16, 23]

// Names as they are stored, each with the number of its entry. `emoji`: after
// what the month is called for, where possible that of the word for it in the dictionary.
/** From the month of the winter solstice, which decides the others (not confirmed). */
export const MONTHS = [
  { name: 'jeqlā', genitive: 'jeqlās', meaning: 'moon of festivals', entry: 1478, emoji: '🌲' },
  { name: 'gejām', genitive: 'gejames', meaning: 'moon of winter', entry: 1468, emoji: '❄️' },
  { name: 'krnā', genitive: 'krnās', meaning: 'moon of hornung', entry: 1469, emoji: '🐏' },
  { name: 'krātjān', genitive: 'krātjanes', meaning: 'moon of victory', entry: 1470, emoji: '🏆' },
  { name: 'wesrān', genitive: 'wesranes', meaning: 'moon of dawn', entry: 693, emoji: '🌅' },
  { name: 'melgintī', genitive: 'melgintīs', meaning: 'moon of milking', entry: 1471, emoji: '🐄' },
  { name: 'lentān', genitive: 'lentanes', meaning: 'moon of mildness', entry: 1472, emoji: '🌤️' },
  { name: 'dassinī', genitive: 'dassinīs', meaning: 'moon of haystacks', entry: 1473, emoji: '🌾' },
  { name: 'esanes', genitive: 'esanām', meaning: 'moon of harvest', entry: 1474, emoji: '🧺' },
  { name: 'kaitinān', genitive: 'kaitinanes', meaning: 'moon of heather', entry: 1475, emoji: '🪻' },
  { name: 'kerublēnt', genitive: 'kerublēntes', meaning: 'month of stag-bellowing', entry: 1476, emoji: '🦌' },
  { name: 'kruwanes', genitive: 'kruwanām', meaning: 'moon of slaughter', entry: 1477, emoji: '🥟' },
  // only when there are 13 months from one solstice to the next: the last before jeqlā (not confirmed)
  { name: 'qeqlikas', genitive: 'qeqlikes', meaning: 'wheel moon', entry: 1479, emoji: '🛞' },
]
export const WEEKS = [
  { name: 'newi', meaning: 'new moon', entry: 1432 },
  { name: 'eiskī', meaning: 'first quarter', entry: 1434 },
  { name: 'sāti', meaning: 'full moon', entry: 1436 },
  { name: 'dencis', meaning: 'last quarter', entry: 1438 },
]
/** Of a week of the moon. Not the days of the common week, though most of the words mean those too. */
export const WEEK_NIGHTS = [
  { name: 'kentudin', meaning: '1st night of the week', entry: 1480 },
  { name: 'dwidin', meaning: '2nd night of the week', entry: 1481 },
  { name: 'tridin', meaning: '3rd night of the week', entry: 1482 },
  { name: 'qeturdin', meaning: '4th night of the week', entry: 1483 },
  { name: 'fenqedin', meaning: '5th night of the week', entry: 1484 },
  { name: 'sweksdin', meaning: '6th night of the week', entry: 1485 },
  { name: 'sefdin', meaning: '7th night of the week', entry: 1486 },
  { name: 'aktadin', meaning: '8th night of the week', entry: 1487 },
]

/** The night in which something happens in the sky. */
const skyNight = (time) => Math.floor((time.date.getTime() - SKY_DUSK) / DAY)

/** The first nights of the month that a night is in, and of the one after it. */
function monthAround(night) {
  // (a month has at most 30 nights, so the new moon found first is that of this month or the one before)
  let start
  let next = night - 31
  do {
    start = next
    next = skyNight(SearchMoonPhase(0, new Date((start + 1) * DAY + SKY_DUSK), 40))
  } while (next <= night)
  return { start, next }
}

/** The first night of the month with the December solstice of a (common) year. */
const solsticeMonth = (year) => monthAround(skyNight(Seasons(year).dec_solstice)).start

/** The Oderian date of a night: { month, night, nights (in this month), week, weekNight }. */
export function oderianDate(nightNumber) {
  const { start, next } = monthAround(nightNumber)
  const year = new Date(nightNumber * DAY).getUTCFullYear()
  let first = solsticeMonth(year)
  if (first > start) first = solsticeMonth(year - 1)
  const night = nightNumber - start + 1
  const week = WEEK_STARTS.findLastIndex((n) => n <= night)
  return {
    month: MONTHS[Math.round((start - first) / 29.53)], // months since the solstice
    night,
    nights: next - start,
    week: WEEKS[week],
    weekNight: WEEK_NIGHTS[night - WEEK_STARTS[week]],
  }
}

/** What makes a number an ordinal, as it is written in a date: 1us, 2tān, 22tān. */
export const ordinalEnding = (n) => (n === 1 ? 'us' : 'tān')

const PHASES = [
  ['🌑', 'New moon'], ['🌒', 'Waxing crescent'], ['🌓', 'First quarter'], ['🌔', 'Waxing gibbous'],
  ['🌕', 'Full moon'], ['🌖', 'Waning gibbous'], ['🌗', 'Last quarter'], ['🌘', 'Waning crescent'],
].map(([emoji, name]) => ({ emoji, name }))
/** The moon as it really is, which may be a night or two off from the week. */
export const moonPhase = (date) => PHASES[Math.round(MoonPhase(date) / 45) % 8]

/** Slots for the time of day and the season: { emoji, name, meaning, entry }, once the editors have
 * chosen the words. The widget shows whatever these return. */
export const timeOfDay = (date) => null
export const season = (nightNumber) => null
