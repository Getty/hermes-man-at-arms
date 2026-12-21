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
