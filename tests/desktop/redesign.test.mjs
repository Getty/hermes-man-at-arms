// What the page shows and does: heading, summary, tabs by keyboard, columns, tiles, highlighting and order,
// Show more, error and empty states, the `::task` card. Run: node --test 'tests/desktop/*.test.mjs'.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { BOARDS, boards, card, flat, openPage, openTask, sentences, sentencesWith, skip, source, squash, within } from './page.mjs'

const titlesIn = (p, column, titles) => {
  const texts = within(p.column(column)).flatMap(n => n.children.filter(c => typeof c === 'string').map(flat))
  return texts.filter(t => titles.includes(t))
}

const headings = p => p.elements().filter(n => n.type === 'h1').map(p.textOf)

test('the heading is Man At Arms, or the configured name', { skip }, async () => {
  assert.deepEqual(headings(await openPage()), ['Man At Arms'])
  assert.deepEqual(headings(await openPage({ boards: { ...BOARDS, title: 'Workshop' } })), ['Workshop'])
})

const register = async stored => {
  const { loadPlugin, makeCtx, pinConstant } = await import('./harness.mjs')
  const { plugin } = await loadPlugin()
  const h = makeCtx(stored)
  plugin.register(h.ctx)
  const labels = () => h.contributions.filter(c => c.area === pinConstant('SIDEBAR_NAV_AREA')).map(c => c.data.label)
  const page = h.contributions.find(c => c.area === pinConstant('ROUTES_AREA'))
  return { h, labels, read: page.render().props.read }
}

test('the sidebar is called Man At Arms and takes the configured name with an answer', { skip }, async () => {
  const { h, labels, read } = await register()
  assert.deepEqual(labels(), ['Man At Arms'])
  h.restHandler = async () => ({ ...BOARDS, title: 'Workshop' })
  await read()
  assert.deepEqual(labels(), ['Workshop'], 'one entry, renamed')
  assert.deepEqual((await register(h.stored)).labels(), ['Workshop'], 'kept for the next start')
  h.restHandler = async () => BOARDS // a backend from before the key
  await read()
  assert.deepEqual(labels(), ['Man At Arms'])
})

test('an answer after the plugin was switched off does not bring the sidebar entry back', { skip }, async () => {
  const { h, read } = await register()
  h.restHandler = async () => ({ ...BOARDS, title: 'Workshop' })
  h.dispose()
  h.contributions.length = 0
  await read()
  assert.equal(h.contributions.length, 0)
})

// --- summary line ---

const SUMMARY = /\d ?(blocked|urgent|waiting for review)/

const NEEDY = boards(
  [
    card('Alpha', 'todo', { blocked: 'no access' }),
    card('Bravo', 'backlog', { blocked: 'no reply', source: 'ops' }),
    card('Charlie', 'in-progress', { priority: 'critical', source: 'ops' }),
    card('Delta', 'review'),
    card('Echo', 'review'),
    card('Foxtrot', 'review', { source: 'ops' }),
    card('Golf', 'done', { priority: 'urgent', blocked: 'old reason' }),
    card('Hotel', 'todo', { priority: 'high' })
  ],
  { sources: [source('hub'), source('ops')] }
)

test('the summary counts what needs a person among the cards shown', { skip }, async () => {
  const p = await openPage({ boards: NEEDY })
  assert.ok(p.exact('2 blocked · 1 urgent · 3 waiting for review'), p.all())
  await p.pickSource('ops')
  assert.ok(p.exact('1 blocked · 1 urgent · 1 waiting for review'), p.all())
})

test('the summary leaves out what is zero, and is absent when all is', { skip }, async () => {
  const one = await openPage({ boards: boards([card('Alpha', 'review')]) })
  assert.ok(one.exact('1 waiting for review'), one.all())
  assert.doesNotMatch(one.all(), /0 ?(blocked|urgent)/)
  const none = await openPage({ boards: boards([card('Alpha', 'todo', { priority: 'high' })]) })
  assert.ok(none.shows('Alpha'))
  assert.doesNotMatch(none.all(), SUMMARY)
})

test('the summary follows the chosen tab', { skip }, async () => {
  const p = await openPage({
    boards: boards([card('Alpha', 'review', { tabs: ['One'] }), card('Bravo', 'todo', { tabs: ['Two'], blocked: 'x' })], {
      tabs: [{ name: 'One', color: null }, { name: 'Two', color: null }]
    })
  })
  assert.ok(p.exact('1 blocked · 1 waiting for review'), p.all())
  await p.click(p.tab('Two'))
  assert.ok(p.exact('1 blocked'), p.all())
})

// --- tabs by keyboard ---

const THREE = boards([card('Alpha', 'todo', { tabs: ['One'] })], {
  tabs: [{ name: 'One', color: null }, { name: 'Two', color: null }]
})

test('only the selected tab is in the tab order', { skip }, async () => {
  const p = await openPage({ boards: THREE })
  const order = () => p.tabs().map(n => n.props.tabIndex)
  assert.deepEqual(order(), [0, -1, -1])
  await p.click(p.tab('Two'))
  assert.deepEqual(order(), [-1, -1, 0])
})

for (const [key, from, to] of [
  ['ArrowRight', 'All', 'One'],
  ['ArrowLeft', 'Two', 'One'],
  ['End', 'All', 'Two'],
  ['Home', 'Two', 'All']
]) {
  test(`${key} on the tab ${from} moves to ${to}`, { skip }, async () => {
    const p = await openPage({ boards: THREE, stored: { tab: from } })
    const before = globalThis.document
    globalThis.document = p.page.document
    try {
      p.tab(from).dom.focus()
      p.page.fire(p.tab(from), 'onKeyDown', { key })
      await p.settle()
      p.page.check()
      assert.equal(p.page.focused(), p.tab(to).dom, `focus is not on ${to}`)
      const order = p.tabs().map(n => n.props.tabIndex)
      assert.equal(order.filter(i => i === 0).length, 1, `tabIndex ${order}`)
      assert.equal(p.tabs().filter(n => n.props['aria-selected'] === true).length, 1)
    } finally {
      p.page.unmount()
      if (before === undefined) delete globalThis.document
      else globalThis.document = before
    }
  })
}

// --- columns ---

test('columns have readable headings with their counts; an unknown column keeps its name', { skip }, async () => {
  const names = ['Backlog', 'Todo', 'In progress', 'Review', 'Done', 'parked']
  const sizes = [1, 2, 3, 4, 5, 6]
  const keys = ['backlog', 'todo', 'in-progress', 'review', 'done', 'parked']
  const cards = keys.flatMap((column, i) => Array.from({ length: sizes[i] }, (_, n) => card(`${column} item ${'abcdef'[n]}`, column)))
  const p = await openPage({ boards: boards(cards, { columns: keys }) })
  for (const [i, name] of names.entries()) {
    const scope = p.column(name, names)
    const head = []
    for (const n of within(scope)) {
      if (['li', 'article'].includes(n.type)) break
      head.push(...n.children.filter(c => typeof c === 'string').map(flat))
    }
    assert.ok(squash(head.join(' ')).includes(squash(`${name}${sizes[i]}`)), `${name}: ${head}`)
  }
})

// --- tiles ---

test('a tile is one button that opens and closes the description', { skip }, async () => {
  const p = await openPage({ boards: boards([card('Alpha', 'todo', { body: 'The long story' })]) })
  const toggles = () => p.buttons(p.tile('Alpha'))
  assert.equal(toggles().length, 1)
  assert.ok(['button', 'Button', 'RowButton'].includes(toggles()[0].type))
  assert.equal(toggles()[0].props['aria-expanded'], false)
  assert.ok(!within(p.tile('Alpha')).some(n => n.props.role === 'button' && !['button', 'Button', 'RowButton'].includes(n.type)))
  assert.ok(!p.all().includes('The long story'))
  await p.click(toggles()[0])
  assert.equal(toggles()[0].props['aria-expanded'], true)
  assert.ok(p.textOf(p.tile('Alpha')).includes('The long story'))
  await p.click(toggles()[0])
  assert.equal(toggles()[0].props['aria-expanded'], false)
  assert.ok(!p.all().includes('The long story'))
})

test('a tile has no native title attribute', { skip }, async () => {
  const p = await openPage({ boards: boards([card('Alpha', 'todo', { body: 'B', assignee: 'agent-x', tags: ['t'] })]) })
  assert.deepEqual(within(p.tile('Alpha')).filter(n => n.props.title !== undefined).map(n => n.type), [])
})

test('card content stays plain text', { skip }, async () => {
  const p = await openPage({
    boards: boards([card('<i>Alpha</i>', 'todo', { body: '<b>x</b>', assignee: '<u>who</u>', blocked: '<s>why</s>' })])
  })
  await p.click(p.buttons(p.tile('<i>Alpha</i>'))[0])
  const texts = p.page.textNodes().map(t => t.text)
  assert.ok(texts.includes('<i>Alpha</i>'))
  assert.ok(texts.includes('<b>x</b>'))
  for (const needle of ['<u>who</u>', '<s>why</s>']) assert.ok(texts.some(t => t.includes(needle)), needle)
  assert.deepEqual(p.elements().filter(n => 'dangerouslySetInnerHTML' in n.props), [])
  assert.deepEqual(p.elements().filter(n => ['b', 'i', 'u', 's', 'a', 'img'].includes(n.type)), [])
})

// --- what needs a person ---

const tileText = async (extra, column = 'todo') => {
  const p = await openPage({ boards: boards([card('Alpha', column, extra)]) })
  return p.textOf(p.tile('Alpha'))
}

test('a blocked card says Blocked and why', { skip }, async () => {
  const text = await tileText({ blocked: 'no access' })
  assert.match(text, /Blocked/)
  assert.ok(text.includes('no access'))
})

test('critical and urgent are Urgent, high is High priority', { skip }, async () => {
  for (const priority of ['critical', 'urgent']) assert.match(await tileText({ priority }), /Urgent/, priority)
  const high = await tileText({ priority: 'high' })
  assert.ok(squash(high).includes('Highpriority'), high)
  assert.doesNotMatch(high, /Urgent/)
})

test('every card in review is Waiting for review', { skip }, async () => {
  assert.ok(squash(await tileText({}, 'review')).includes('Waitingforreview'))
  assert.ok(!squash(await tileText({}, 'todo')).includes('Waitingforreview'))
})

test('medium, normal and low priority are not shown', { skip }, async () => {
  for (const priority of ['medium', 'normal', 'low']) {
    assert.doesNotMatch(await tileText({ priority }), /\b(medium|normal|low)\b/i, priority)
  }
})

test('a status is shown only when it differs from the column', { skip }, async () => {
  assert.ok((await tileText({ status: 'needs-triage' }, 'backlog')).includes('needs-triage'))
  assert.doesNotMatch(await tileText({}, 'in-progress'), /in-progress/)
})

test('two reasons show both words', { skip }, async () => {
  const text = await tileText({ blocked: 'no access', priority: 'urgent' }, 'review')
  for (const word of ['Blocked', 'Urgent', 'Waitingforreview']) assert.ok(squash(text).includes(word), `${word}: ${text}`)
})

test('a done card is not highlighted as urgent or blocked', { skip }, async () => {
  // it looks like any other done card: same elements, classes, styles and data attributes
  const look = async extra => {
    const p = await openPage({ boards: boards([card('Alpha', 'done', extra)]) })
    const tile = p.tile('Alpha')
    assert.doesNotMatch(p.textOf(tile), /Urgent|Blocked/)
    return within(tile).map(n => [
      n.type,
      Object.entries(n.props).filter(([k]) => k === 'className' || k === 'style' || k === 'variant' || k.startsWith('data-'))
    ])
  }
  assert.deepEqual(await look({ priority: 'urgent', blocked: 'old reason' }), await look({}))
})

test('each column: blocked, urgent, waiting for review, the rest, otherwise as sent', { skip }, async () => {
  const cards = ['todo', 'review'].flatMap(column => [
    card(`${column} high`, column, { priority: 'high' }),
    card(`${column} urgent one`, column, { priority: 'urgent' }),
    card(`${column} blocked one`, column, { blocked: 'x' }),
    card(`${column} plain`, column),
    card(`${column} urgent two`, column, { priority: 'critical' }),
    card(`${column} blocked two`, column, { blocked: 'y', priority: 'urgent' })
  ])
  const p = await openPage({ boards: boards(cards) })
  for (const [column, name] of [['todo', 'Todo'], ['review', 'Review']]) {
    const want = ['blocked one', 'blocked two', 'urgent one', 'urgent two', 'high', 'plain'].map(t => `${column} ${t}`)
    assert.deepEqual(titlesIn(p, name, cards.map(c => c.title)), want)
  }
})

// --- Show more ---

const many = (column, n, extra = {}) =>
  Array.from({ length: n }, (_, i) => card(`${column} no ${String(i).padStart(2, '0')}`, column, extra))

const shownIn = (p, name, cards) => titlesIn(p, name, cards.map(c => c.title)).length

for (const [column, name] of [['backlog', 'Backlog'], ['done', 'Done']]) {
  test(`${name} starts with 8 tiles and grows by 20`, { skip }, async () => {
    const cards = many(column, 40)
    const p = await openPage({ boards: boards(cards) })
    const more = () => p.button(/^Show more/, p.column(name))
    assert.equal(shownIn(p, name, cards), 8)
    assert.equal(squash(p.nameOf(more())), 'Showmore(32)')
    await p.click(more())
    assert.equal(shownIn(p, name, cards), 28)
    assert.equal(squash(p.nameOf(more())), 'Showmore(12)')
    await p.click(more())
    assert.equal(shownIn(p, name, cards), 40)
    assert.equal(more(), undefined)
  })
}

test('Show more never hides a highlighted card and says how many are hidden', { skip }, async () => {
  const plain = many('backlog', 12)
  const blocked = many('backlog', 10, { blocked: 'x' }).map(c => ({ ...c, title: `stuck ${c.title}` }))
  const cards = [...plain, ...blocked]
  const p = await openPage({ boards: boards(cards) })
  for (const c of blocked) assert.ok(p.shows(c.title), c.title)
  const hidden = cards.length - shownIn(p, 'Backlog', cards)
  assert.ok(hidden > 0)
  assert.equal(squash(p.nameOf(p.button(/^Show more/))), `Showmore(${hidden})`)
})

test('the other columns show all cards', { skip }, async () => {
  const cards = ['todo', 'in-progress', 'review'].flatMap(column => many(column, 30))
  const p = await openPage({ boards: boards(cards) })
  for (const c of cards) assert.ok(p.shows(c.title), c.title)
  assert.equal(p.button(/^Show more/), undefined)
})

// --- errors ---

const RAW = 'fatal: bad object 0123abc'
const sentenceWith = (p, needle) => sentencesWith(p, needle).find(n => !p.textOf(n).includes('Alpha'))
const details = p => p.button(/details/i)

for (const [what, failed, find] of [
  ['a source that fails', source('ops', { ok: false, error: RAW }), p => sentenceWith(p, 'ops')],
  ['a source that fails partly', source('ops', { error: RAW }), p => sentenceWith(p, 'ops')],
  ['the configuration', source('config', { kind: 'config', ok: false, error: RAW }), p => p.exact('The configuration has a problem.')]
]) {
  test(`${what}: a sentence, the raw text only after Details`, { skip }, async () => {
    const p = await openPage({ boards: boards([card('Alpha')], { sources: [source('hub'), failed] }) })
    assert.ok(find(p), p.all())
    assert.ok(p.shows('Alpha'))
    assert.ok(!p.all().includes(RAW))
    assert.equal(details(p).props['aria-expanded'], false)
    await p.click(details(p))
    assert.equal(details(p).props['aria-expanded'], true)
    assert.ok(p.all().includes(RAW))
  })
}

test('the backend fails without data: a sentence, the raw text reachable, a retry that reads again', { skip }, async () => {
  let fail = true
  const p = await openPage({
    boards: async () => {
      if (fail) throw new Error(RAW)
      return boards([card('Alpha')])
    }
  })
  const working = sentences(await openPage({ boards: boards([card('Alpha')]) }))
  assert.ok([...sentences(p)].some(t => !working.has(t) && !t.includes(RAW)), `no sentence of its own: ${p.all()}`)
  if (!p.all().includes(RAW)) await p.click(details(p))
  assert.ok(p.all().includes(RAW))
  const retry = p.button(/retry|try again|read again|reload|refresh/i)
  assert.ok(retry, p.all())
  fail = false
  await p.click(retry)
  assert.equal(p.h.restCalls.length, 2)
  assert.ok(p.shows('Alpha'))
  assert.ok(!p.all().includes(RAW))
})

test('a failure after data keeps the cards', { skip }, async () => {
  let fail = false
  const p = await openPage({
    boards: async () => {
      if (fail) throw new Error(RAW)
      return boards([card('Alpha')])
    }
  })
  fail = true
  p.h.clock.advance(120000)
  await p.settle()
  p.page.check()
  assert.equal(p.h.restCalls.length, 2)
  assert.ok(p.shows('Alpha'))
})

// --- empty ---

test('no cards at all and none in this tab or source are said in different sentences', { skip }, async () => {
  const tabs = [{ name: 'One', color: null }, { name: 'Two', color: null }]
  const sources = [source('hub'), source('ops')]
  const full = boards([card('Alpha', 'todo', { tabs: ['One'] })], { tabs, sources })
  const p = await openPage({ boards: full })
  const normal = sentences(p)
  const fresh = set => [...set].filter(t => !normal.has(t))

  const nothing = fresh(sentences(await openPage({ boards: { ...full, cards: [] } })))
  await p.click(p.tab('Two'))
  const noneInTab = fresh(sentences(p))
  await p.click(p.tab('All'))
  await p.pickSource('ops')
  const noneInSource = fresh(sentences(p))

  for (const [what, found] of [['no cards', nothing], ['tab', noneInTab], ['source', noneInSource]]) {
    assert.ok(found.length, `no sentence for ${what}`)
  }
  assert.ok(nothing.some(t => !noneInTab.includes(t)), `tab: ${nothing} / ${noneInTab}`)
  assert.ok(noneInTab.some(t => !nothing.includes(t)), `tab: ${nothing} / ${noneInTab}`)
  assert.ok(noneInSource.some(t => !nothing.includes(t)), `source: ${nothing} / ${noneInSource}`)
})

// --- ::task ---

test('the task card is the same tile with the description open', { skip }, async () => {
  const wanted = card('Alpha', 'todo', { body: 'The long story', blocked: 'no access' })
  const p = await openTask({ id: wanted.id }, { boards: boards([wanted]) })
  const tile = p.tile('Alpha')
  assert.equal(p.buttons(tile).length, 1)
  assert.equal(p.buttons(tile)[0].props['aria-expanded'], true)
  assert.ok(p.textOf(tile).includes('The long story'))
  assert.match(p.textOf(tile), /Blocked/)
})

test('a task card that is not there says so', { skip }, async () => {
  const p = await openTask({ id: 'k9', source: 'ops' })
  assert.ok(p.exact('No card k9 in ops.'), p.all())
})

test('a task card that cannot be read keeps the failure text reachable', { skip }, async () => {
  const p = await openTask(
    { id: 'k1' },
    {
      boards: async () => {
        throw new Error(RAW)
      }
    }
  )
  if (!p.all().includes(RAW)) await p.click(details(p))
  assert.ok(p.all().includes(RAW))
})

// --- twins, partly read, empty, busy, focus ---

/** A page whose reads the test answers: `next` is what the following read gets (a value, an Error or a promise). */
async function scripted(first) {
  const feed = { next: first }
  const p = await openPage({
    boards: async () => {
      if (feed.next instanceof Error) throw feed.next
      return feed.next
    }
  })
  const refresh = async answer => {
    feed.next = answer
    await p.click(p.button(/refresh/i))
  }
  return { ...p, refresh }
}

const openTiles = p => p.elements().filter(n => n.props['aria-expanded'] === true && p.textOf(n).length > 0)
const toggle = (p, title) => p.buttons(p.tile(title))[0]

test('two cards with the same source and id are both shown, one opens, and one can go', { skip }, async () => {
  const first = card('Twin one', 'todo', { id: 'k7', body: 'first body' })
  const second = card('Twin two', 'todo', { id: 'k7', body: 'second body' })
  const other = card('Single', 'todo', { body: 'single body' })
  const p = await scripted(boards([first, second, other]))
  assert.ok(p.shows('Twin one') && p.shows('Twin two'))
  assert.deepEqual(p.page.keyClashes(), [], 'sibling keys are not unique')
  await p.click(toggle(p, 'Twin two'))
  assert.equal(openTiles(p).length, 1)
  assert.equal(toggle(p, 'Twin two').props['aria-expanded'], true)
  assert.ok(p.all().includes('second body') && !p.all().includes('first body'))
  await p.refresh(boards([first, other]))
  assert.ok(p.shows('Twin one') && p.shows('Single'))
  assert.ok(!p.shows('Twin two'))
  assert.deepEqual(p.page.keyClashes(), [])
})

test('an unrepeated card stays open across a refresh that changes the order', { skip }, async () => {
  const wanted = card('Single', 'todo', { body: 'single body' })
  const p = await scripted(boards([card('Alpha'), wanted]))
  await p.click(toggle(p, 'Single'))
  await p.refresh(boards([wanted, card('Bravo')]))
  assert.equal(p.h.restCalls.length, 2)
  assert.equal(toggle(p, 'Single').props['aria-expanded'], true)
  assert.ok(p.all().includes('single body'))
})

test('a failed source that shares its name with one that has cards could not be read, not in part', { skip }, async () => {
  const p = await openPage({
    boards: boards([card('Alpha')], {
      sources: [source('hub', { total: 1 }), source('hub', { kind: 'kanban', ok: false, error: RAW })]
    })
  })
  assert.ok(sentenceWith(p, 'could not be read'), p.all())
  assert.doesNotMatch(p.all(), /in part/)
})

test('an empty page does not claim that sources with cards have none', { skip }, async () => {
  const empty = total => boards([], { sources: [source('hub', { total, counts: total ? { archived: total } : {} })] })
  const none = sentences(await openPage({ boards: empty(0) }))
  const p = await openPage({ boards: empty(3) })
  assert.ok([...sentences(p)].some(t => !none.has(t)), `the same words as for no cards at all: ${p.all()}`)
  assert.doesNotMatch(p.all(), /(sources?|boards?) (have|has) no cards|no cards yet|no board was found/i)
})

const busy = p => p.elements().filter(n => ['Loader', 'GlyphSpinner'].includes(n.type))
/** The accessible name the real component gets (GlyphSpinner takes `ariaLabel` only). */
const spinnerName = n => (n.type === 'GlyphSpinner' ? n.props.ariaLabel : (n.props['aria-label'] ?? n.props.label))

test('a running refresh shows a busy sign and leaves the button enabled', { skip }, async () => {
  const data = boards([card('Alpha')])
  const p = await scripted(data)
  assert.equal(busy(p).length, 0)
  let answer
  await p.refresh(new Promise(resolve => (answer = resolve)))
  assert.equal(p.h.restCalls.length, 2)
  assert.equal(busy(p).length, 1, 'no Loader or GlyphSpinner while reading')
  assert.ok(!p.button(/refresh|reading|loading/i).props.disabled)
  assert.ok(p.shows('Alpha'))
  answer(data)
  await p.settle()
  assert.equal(busy(p).length, 0)
})

for (const [what, total] of [['the button stays', 40], ['the button is gone', 12]]) {
  test(`after Show more the first new tile has the focus, when ${what}`, { skip }, async () => {
    const cards = many('backlog', total)
    const titles = cards.map(c => c.title)
    const p = await openPage({ boards: boards(cards) })
    const before = titlesIn(p, 'Backlog', titles)
    await p.click(p.button(/^Show more/))
    assert.equal(!!p.button(/^Show more/), total > 28)
    const first = titlesIn(p, 'Backlog', titles).find(t => !before.includes(t))
    assert.equal(p.page.focused(), toggle(p, first).dom, `focus is not on ${first}`)
  })
}

test('the notice of a failed read is gone after a good one', { skip }, async () => {
  const data = boards([card('Alpha')])
  const p = await scripted(data)
  await p.refresh(new Error(RAW))
  assert.ok(p.shows('Alpha'))
  assert.match(p.all(), /last state/i)
  await p.refresh(data)
  assert.equal(p.h.restCalls.length, 3)
  assert.ok(p.shows('Alpha'))
  assert.doesNotMatch(p.all(), /last state/i)
  assert.equal(details(p), undefined)
})

test('a task card being read shows a named spinner, not the word Reading', { skip }, async () => {
  const p = await openTask({ id: 'k9' }, { boards: () => new Promise(() => {}) })
  assert.equal(busy(p).length, 1, `no Loader or GlyphSpinner: ${p.all()}`)
  assert.match(spinnerName(busy(p)[0]) ?? '', /\bk9\b/)
  assert.doesNotMatch(p.all(), /reading/i)
})

test('the Todo column is not coloured with --ui-blue', { skip }, async () => {
  const p = await openPage({ boards: boards([card('Alpha', 'todo')]) })
  const styles = within(p.column('Todo')).map(n => JSON.stringify(n.props.style ?? {}))
  assert.deepEqual(styles.filter(s => s.includes('--ui-blue')), [])
  const sheets = p.elements().filter(n => n.type === 'style').flatMap(n => n.children).join('\n')
  assert.deepEqual(sheets.split('}').filter(rule => rule.includes('--ui-blue') && /todo|column|h2/i.test(rule)), [])
})
