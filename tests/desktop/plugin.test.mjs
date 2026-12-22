// The man-at-arms page, loaded the way Desktop's loader loads it (harness.mjs, reads a Hermes checkout:
// .dev/hermes-agent or MAN_AT_ARMS_PIN). Run: node --test tests/desktop/*.test.mjs (Node >= 24).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { BOARDS, card, openPage, sentencesWith, source, skip, squash, within } from './page.mjs'

test('registers the page, the sidebar entry and the task directive', { skip }, async () => {
  const { loadPlugin, makeCtx, pinConstant } = await import('./harness.mjs')
  const { plugin } = await loadPlugin()
  const h = makeCtx()
  plugin.register(h.ctx)
  assert.equal(plugin.id, 'man-at-arms')
  const areas = h.contributions.map(c => c.area)
  assert.ok(areas.includes(pinConstant('ROUTES_AREA')))
  assert.ok(areas.includes(pinConstant('SIDEBAR_NAV_AREA')))
  assert.ok(areas.includes(pinConstant('TRANSCRIPT_DIRECTIVE_AREA')))
  assert.equal(h.restCalls.length, 0, 'nothing runs at register time')
})

test('the page asks /boards and shows cards, assignee and a failed source', { skip }, async () => {
  const p = await openPage()
  for (const needle of ['First card', 'k1', 'agent-x']) assert.ok(p.all().includes(needle), needle)
  // the failed source is named; its raw text is behind Details (redesign.test.mjs)
  assert.ok(sentencesWith(p, 'gh').some(n => !p.textOf(n).includes('First card')), p.all())
  assert.ok(p.h.restCalls.length >= 1)
})

test('only the SDK, react and the jsx runtime are imported', { skip }, async () => {
  const { readFileSync } = await import('node:fs')
  const { unsupportedImports, PLUGIN_URL } = await import('./harness.mjs')
  assert.deepEqual(unsupportedImports(readFileSync(PLUGIN_URL, 'utf8')), [])
})

// --- tabs, colours, polling ---

const CARD = BOARDS.cards[0]
const TABBED = {
  ...BOARDS,
  pollSeconds: 120,
  tabs: [{ name: 'Hermes', color: 'var(--ui-accent)' }, { name: 'Homelab', color: '#7a5' }, { name: 'Other', color: null }],
  sources: [{ name: 'hub', kind: 'karr', ok: true, error: null, counts: {}, total: 2 },
            { name: 'ops', kind: 'karr', ok: true, error: null, counts: {}, total: 1 }],
  cards: [
    { ...CARD, id: 'k1', title: 'Hermes card', tabs: ['Hermes'] },
    { ...CARD, id: 'k2', title: 'Both card', source: 'ops', tabs: ['Hermes', 'Homelab'], blocked: 'waiting', column: 'todo' },
    { ...CARD, id: 'k3', title: 'Loose card', tabs: [], priority: 'low', assignee: null }
  ]
}

const shown = p => ['Hermes card', 'Both card', 'Loose card'].filter(p.shows)

test('without tabs there is no tab bar; the source filter is a Select, absent for a single source', { skip }, async () => {
  const two = await openPage({ boards: { ...BOARDS, sources: [source('hub'), source('ops')] } })
  assert.equal(two.tablist(), undefined)
  assert.equal(squash(two.textOf(two.items()[0])).replace(/\W*\d+\W*$/, ''), 'Allsources')
  const one = await openPage({ boards: { ...BOARDS, sources: [source('hub')] } })
  assert.equal(one.select(), undefined)
})

test('tabs: All first, config order, card counts, colour from the config', { skip }, async () => {
  const p = await openPage({ boards: TABBED })
  assert.deepEqual(p.tabs().map(n => squash(p.textOf(n))), ['All3', 'Hermes2', 'Homelab1', 'Other0'])
  assert.deepEqual(shown(p), ['Hermes card', 'Both card', 'Loose card'])
  const dot = name => within(p.tab(name)).find(n => n.props.style?.background)
  assert.equal(dot('Hermes').props.style.background, 'var(--ui-accent)')
  assert.equal(dot('Homelab').props.style.background, '#7a5')
  assert.equal(dot('Other'), undefined)
})

test('the source filter works inside the chosen tab, with counts of that tab, and the tab is remembered', { skip }, async () => {
  const p = await openPage({ boards: TABBED })
  const counts = () => p.items().slice(1).map(n => squash(p.textOf(n)).replace(/[^a-z0-9]/gi, ''))
  assert.deepEqual(counts(), ['hub2', 'ops1'])
  await p.click(p.tab('Homelab'))
  assert.deepEqual(counts(), ['hub0', 'ops1'])
  await p.click(p.tab('Hermes'))
  assert.deepEqual(counts(), ['hub1', 'ops1'])
  assert.deepEqual(shown(p), ['Hermes card', 'Both card'])
  assert.equal(p.tab('Hermes').props['aria-selected'], true)
  await p.pickSource('ops')
  assert.deepEqual(shown(p), ['Both card'])
  await p.pickSource('All sources')
  assert.deepEqual(shown(p), ['Hermes card', 'Both card'])
  assert.equal(p.stored.tab, 'Hermes')
  const again = await openPage({ boards: TABBED, stored: p.stored })
  assert.deepEqual(shown(again), ['Hermes card', 'Both card'])
})

test('Radix refuses an empty SelectItem value', { skip }, async () => {
  const p = await openPage({ boards: TABBED })
  assert.ok(p.items().length >= 3)
  for (const item of p.items()) assert.ok(typeof item.props.value === 'string' && item.props.value !== '', p.textOf(item))
})

test('a remembered tab that is gone falls back to All', { skip }, async () => {
  const p = await openPage({ boards: TABBED, stored: { tab: 'Unreal' } })
  assert.equal(p.tab('All').props['aria-selected'], true)
  assert.equal(shown(p).length, 3)
})

test('colours in styles are theme variables, only a tab has the colour of the config', { skip }, async () => {
  const p = await openPage({ boards: { ...TABBED, cards: [...TABBED.cards, card('Urgent one', 'review', { priority: 'urgent', tabs: [] })] } })
  const inTabs = new Set(p.tabs().flatMap(within))
  const literal = p.elements()
    .filter(n => !inTabs.has(n))
    .map(n => JSON.stringify(n.props.style ?? {}))
    .filter(style => /#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch)\(/i.test(style))
  const sheets = p.elements().filter(n => n.type === 'style').flatMap(n => n.children)
  literal.push(...sheets.filter(css => /#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch)\(/i.test(css)))
  assert.deepEqual(literal, [])
})

test('it polls at the backend\'s interval and only while the page is open', { skip }, async () => {
  const p = await openPage({ boards: TABBED })
  assert.equal(p.h.restCalls.length, 1)
  p.h.clock.advance(119000)
  await p.settle()
  assert.equal(p.h.restCalls.length, 1)
  p.h.clock.advance(1000)
  await p.settle()
  assert.equal(p.h.restCalls.length, 2)
  p.page.unmount()
  p.h.clock.advance(3600000)
  await p.settle()
  assert.equal(p.h.restCalls.length, 2)
  assert.equal(p.h.clock.active().length, 0)
})

test('a hidden document is not polled for; the next tick after it shows is', { skip }, async () => {
  const doc = { hidden: false }
  globalThis.document = doc
  try {
    const p = await openPage({ boards: TABBED })
    const tick = async () => {
      p.h.clock.advance(120000)
      await p.settle()
    }
    doc.hidden = true
    await tick()
    await tick()
    assert.equal(p.h.restCalls.length, 1)
    doc.hidden = false
    await tick()
    assert.equal(p.h.restCalls.length, 2)
    p.page.unmount()
  } finally {
    delete globalThis.document
  }
})

test('the default interval is 60 s, also after a failed read; never below 15 s', { skip }, async () => {
  for (const [boards, ms] of [[BOARDS, 60000], [null, 60000], [{ ...BOARDS, pollSeconds: 1 }, 15000]]) {
    const p = await openPage({ boards })
    p.h.clock.advance(ms - 1000)
    await p.settle()
    assert.equal(p.h.restCalls.length, 1)
    p.h.clock.advance(1000)
    await p.settle()
    assert.equal(p.h.restCalls.length, 2)
    p.page.unmount()
  }
})

test('task directives in one transcript share one read; a failure is not kept', { skip }, async () => {
  const { loadPlugin, makeCtx, pinConstant, settle } = await import('./harness.mjs')
  const { mount } = await import('./fake-react.mjs')
  const { plugin } = await loadPlugin()
  const h = makeCtx()
  let fail = true
  h.restHandler = async () => {
    if (fail) throw new Error('backend away')
    return TABBED
  }
  plugin.register(h.ctx)
  const { render } = h.contributions.find(c => c.area === pinConstant('TRANSCRIPT_DIRECTIVE_AREA')).data
  const card = id => mount(render({ attrs: { id }, streaming: false }))
  const failed = card('k1')
  await settle()
  // the text may be behind a Details button
  const details = failed.elements().find(n => n.props['aria-expanded'] === false)
  if (!failed.text().includes('backend away') && details) failed.fire(details, 'onClick')
  await settle()
  assert.ok(failed.text().includes('backend away'))
  fail = false
  const many = ['k1', 'k2', 'k3'].map(card)
  await settle()
  const later = card('k1')
  await settle()
  assert.equal(h.restCalls.length, 2)
  assert.ok(many[1].text().includes('Both card'))
  assert.ok(later.text().includes('Hermes card'))
})
