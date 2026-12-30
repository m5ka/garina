import assert from 'node:assert/strict'
import { test } from 'node:test'
import { MONTHS, moonPhase, oderianDate, ordinalEnding } from './calendar.js'
import { nightAt, nightDate, nightOf } from './night.js'

const night = (day) => Date.parse(day) / 864e5
const show = (d) => [d.month.name, d.night, d.week.name, d.weekNight.name].join(' ')

test('Oderian dates', () => {
  // by the common date on which the night begins
  for (const [day, expected] of [
    ['2026-12-07', 'kruwanes 30 dencis aktadin'],
    ['2026-12-08', 'jeqlā 1 newi kentudin'],
    ['2026-12-14', 'jeqlā 7 newi sefdin'],
    ['2026-12-15', 'jeqlā 8 eiskī kentudin'],
    ['2026-12-22', 'jeqlā 15 eiskī aktadin'],
    ['2026-12-23', 'jeqlā 16 sāti kentudin'],
    ['2026-12-29', 'jeqlā 22 sāti sefdin'],
    ['2026-12-30', 'jeqlā 23 dencis kentudin'],
    ['2027-01-06', 'jeqlā 30 dencis aktadin'],
    ['2027-01-07', 'gejām 1 newi kentudin'],
    ['2027-06-04', 'lentān 1 newi kentudin'],
    ['2027-11-27', 'jeqlā 1 newi kentudin'],
    ['2028-11-15', 'qeqlikas 1 newi kentudin'],
    ['2028-12-15', 'jeqlā 1 newi kentudin'],
  ]) assert.equal(show(oderianDate(night(day))), expected, day)
})

test('the months of 2027', () => {
  const starts = ['01-07', '02-05', '03-07', '04-06', '05-05', '06-04', '07-03', '08-01', '08-31', '09-29', '10-28', '11-27', '12-27']
  const names = ['gejām', 'krnā', 'krātjān', 'wesrān', 'melgintī', 'lentān', 'dassinī', 'esanes', 'kaitinān', 'kerublēnt', 'kruwanes', 'jeqlā', 'gejām']
  starts.forEach((day, i) => {
    const date = oderianDate(night(`2027-${day}`))
    assert.deepEqual([date.month.name, date.night], [names[i], 1], day)
  })
})

test('every night from 2026 to 2040 follows the one before', () => {
  const wheels = []
  let last = oderianDate(night('2025-12-31'))
  for (let n = night('2026-01-01'); n < night('2041-01-01'); n++) {
    const date = oderianDate(n)
    const day = new Date(n * 864e5).toISOString().slice(0, 10)
    assert.ok(date.month && date.week && date.weekNight, day)
    assert.ok(date.nights === 29 || date.nights === 30, day)
    if (date.night === 1) {
      assert.equal(last.night, last.nights, day)
      const after = MONTHS.indexOf(last.month) + 1
      assert.ok(date.month === MONTHS[after % 13] || (after === 12 && date.month === MONTHS[0]), day)
      if (date.month.name === 'qeqlikas') wheels.push(day)
    } else {
      assert.deepEqual([date.month, date.night], [last.month, last.night + 1], day)
    }
    if (date.month.name === 'qeqlikas' && date.night === date.nights) wheels.push(day)
    last = date
  }
  assert.deepEqual(wheels.slice(0, 8), ['2028-11-15', '2028-12-14', '2031-11-14', '2031-12-12', '2034-11-10', '2034-12-09', '2036-11-17', '2036-12-15'])
})

test('a date as it is written', () => {
  const write = (day) => { const d = oderianDate(night(day)); return `${d.night}${ordinalEnding(d.night)} ${d.month.genitive}` }
  assert.equal(write('2026-12-29'), '22tān jeqlās')
  assert.equal(write('2027-01-07'), '1us gejames')
  assert.equal(write('2027-01-27'), '21tān gejames') // only the first is -us
  assert.ok(MONTHS.every((m) => m.genitive))
  assert.equal(new Set(MONTHS.map((m) => m.emoji).filter(Boolean)).size, 13) // each its own
})

test('the date changes at dusk by the visitor’s clock', () => {
  assert.equal(show(oderianDate(nightAt(new Date(2026, 11, 30, 17, 59)))), 'jeqlā 22 sāti sefdin')
  assert.equal(show(oderianDate(nightAt(new Date(2026, 11, 30, 18, 0)))), 'jeqlā 23 dencis kentudin')
  assert.equal(nightAt(new Date(2027, 0, 1, 0, 30)), night('2026-12-31')) // not at midnight
  assert.equal(nightDate(nightAt(new Date(2027, 0, 1, 12))), '2026-12-31')
  assert.equal(nightOf('2026-12-31'), night('2026-12-31'))
  // across the changes of the clocks, a day later is a night later
  for (const [m, d] of [[2, 28], [9, 31]]) assert.equal(nightAt(new Date(2027, m, d, 20)) - nightAt(new Date(2027, m, d - 1, 20)), 1)
})

test('phases of the moon', () => {
  // from almanacs: full 2024-01-25 17:54, new 2024-04-08 18:21, first quarter 2025-02-05 08:02 (UTC)
  assert.equal(moonPhase(new Date('2024-01-25T18:00Z')).name, 'Full moon')
  assert.equal(moonPhase(new Date('2024-04-08T18:00Z')).name, 'New moon') // just before: 360°, not 0°
  assert.equal(moonPhase(new Date('2025-02-05T08:00Z')).emoji, '🌓')
  assert.equal(moonPhase(new Date('2025-02-02T08:00Z')).emoji, '🌒')
})
