// The man-at-arms page, loaded the way Desktop's loader loads it (harness.mjs, reads a Hermes checkout:
// .dev/hermes-agent or MAN_AT_ARMS_PIN). Run: node --test tests/desktop/*.test.mjs (Node >= 24).
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { test } from 'node:test'

const havePin = existsSync(new URL('.dev/hermes-agent/apps/desktop/src/', new URL('../../', import.meta.url))) || !!process.env.MAN_AT_ARMS_PIN
const skip = havePin ? false : 'no Hermes checkout (make dev-env or MAN_AT_ARMS_PIN)'

const BOARDS = {
  generatedAt: '2026-12-21T10:00:00Z',
  columns: ['backlog', 'todo', 'in-progress', 'review', 'done'],
  sources: [{ name: 'hub', kind: 'karr', ok: true, error: null, counts: { 'in-progress': 1 }, total: 1 },
            { name: 'gh', kind: 'github', ok: false, error: 'unknown source kind', counts: {}, total: 0 }],
  cards: [{ source: 'hub', kind: 'karr', id: 'k1', title: 'First card', column: 'in-progress', status: 'in-progress',
            priority: 'high', tags: ['a'], assignee: 'agent-x', blocked: null, created: null, updated: null, claimedAt: null, body: 'B' }]
}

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
  const { loadPlugin, makeCtx, pinConstant, settle } = await import('./harness.mjs')
  const { mount } = await import('./fake-react.mjs')
  const { plugin } = await loadPlugin()
  const h = makeCtx()
  h.restHandler = async () => BOARDS
  plugin.register(h.ctx)
  const route = h.contributions.find(c => c.area === pinConstant('ROUTES_AREA'))
  const page = mount(route.render())
  await settle()
  const all = page.textNodes().map(n => n.text).join('\n')
  for (const needle of ['First card', 'k1', 'agent-x', 'unknown source kind']) assert.ok(all.includes(needle), needle)
  assert.ok(h.restCalls.length >= 1)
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

async function openPage({ boards = TABBED, stored = {} } = {}) {
  const { loadPlugin, makeCtx, pinConstant, settle } = await import('./harness.mjs')
  const { mount } = await import('./fake-react.mjs')
  const { plugin } = await loadPlugin()
  const h = makeCtx()
  h.ctx.storage = {
    get: (k, fallback) => (k in stored ? stored[k] : fallback),
    set: (k, v) => {
      stored[k] = v
    },
    remove: k => delete stored[k]
  }
  h.restHandler = async () => boards
  plugin.register(h.ctx)
  const route = h.contributions.find(c => c.area === pinConstant('ROUTES_AREA'))
  const page = mount(route.render())
  await settle()
  const tablist = () => page.elements().find(n => n.props.role === 'tablist')
  const tabs = () => (tablist() ? tablist().children.filter(n => n.props?.role === 'tab') : [])
  const label = n => page.text(n).replace(/\s+/g, ' ').trim()
  const cards = () =>
    ['Hermes card', 'Both card', 'Loose card'].filter(t => page.texts().includes(t))
  const button = name => page.elements().find(n => n.type === 'Button' && label(n) === name)
  const click = async node => {
    node.props.onClick()
    await settle()
  }
  const tab = name => tabs().find(n => label(n).startsWith(name + ' '))
  return { h, page, tablist, tabs, tab, label, cards, button, click, stored, settle }
}

test('without tabs there is no tab bar and the source filter is as before', { skip }, async () => {
  const p = await openPage({ boards: BOARDS })
  assert.equal(p.tablist(), undefined)
  assert.ok(p.button('All'))
})

test('tabs: All first, config order, card counts, colour from the config', { skip }, async () => {
  const p = await openPage()
  assert.deepEqual(p.tabs().map(p.label), ['All 3', 'Hermes 2', 'Homelab 1', 'Other 0'])
  assert.deepEqual(p.cards(), ['Hermes card', 'Both card', 'Loose card'])
  const dot = name => p.tab(name).children.find(n => n.props?.style?.background)
  assert.equal(dot('Hermes').props.style.background, 'var(--ui-accent)')
  assert.equal(dot('Homelab').props.style.background, '#7a5')
  assert.equal(dot('Other'), undefined)
})

test('the source filter works inside the chosen tab, and the tab is remembered', { skip }, async () => {
  const p = await openPage()
  await p.click(p.tab('Hermes'))
  assert.deepEqual(p.cards(), ['Hermes card', 'Both card'])
  assert.equal(p.tab('Hermes').props['aria-selected'], true)
  await p.click(p.button('ops'))
  assert.deepEqual(p.cards(), ['Both card'])
  await p.click(p.button('All sources'))
  assert.deepEqual(p.cards(), ['Hermes card', 'Both card'])
  assert.equal(p.stored.tab, 'Hermes')
  const again = await openPage({ stored: p.stored })
  assert.deepEqual(again.cards(), ['Hermes card', 'Both card'])
})

test('a remembered tab that is gone falls back to All', { skip }, async () => {
  const p = await openPage({ stored: { tab: 'Unreal' } })
  assert.equal(p.tab('All').props['aria-selected'], true)
  assert.equal(p.cards().length, 3)
})

test('colours are theme variables and the words stay', { skip }, async () => {
  const p = await openPage()
  const styles = p.page.elements().map(n => JSON.stringify(n.props.style ?? {})).join('\n')
  for (const v of ['--ui-yellow', '--ui-blue', '--ui-red', '--ui-orange', '--ui-purple', '--ui-green']) assert.ok(styles.includes(v), v)
  const blocked = p.page.elements().find(n => n.type === 'li' && p.page.text(n).includes('Both card'))
  assert.ok(JSON.stringify(blocked.props.style).includes('--ui-red'))
  assert.ok(p.page.text(blocked).includes('blocked: waiting'))
  assert.ok(p.page.text(blocked).includes('high'))
  const plain = p.page.elements().find(n => n.type === 'li' && p.page.text(n).includes('Hermes card'))
  assert.ok(!JSON.stringify(plain.props.style ?? {}).includes('--ui-red'))
  assert.ok(p.page.text(plain).includes('agent-x'))
})

test('it polls at the backend\'s interval and only while the page is open', { skip }, async () => {
  const p = await openPage()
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
    const p = await openPage()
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
