// Shared by the desktop tests: mounts the page (or a `::task` card) and finds things by role, text and
// behaviour, so that the page's choice of components does not matter.
import { existsSync } from 'node:fs'

const havePin = existsSync(new URL('.dev/hermes-agent/apps/desktop/src/', new URL('../../', import.meta.url))) || !!process.env.MAN_AT_ARMS_PIN
export const skip = havePin ? false : 'no Hermes checkout (make dev-env or MAN_AT_ARMS_PIN)'

export const BOARDS = {
  generatedAt: '2026-12-21T10:00:00Z',
  columns: ['backlog', 'todo', 'in-progress', 'review', 'done'],
  sources: [{ name: 'hub', kind: 'karr', ok: true, error: null, counts: { 'in-progress': 1 }, total: 1 },
            { name: 'gh', kind: 'github', ok: false, error: 'unknown source kind', counts: {}, total: 0 }],
  cards: [{ source: 'hub', kind: 'karr', id: 'k1', title: 'First card', column: 'in-progress', status: 'in-progress',
            priority: 'high', tags: ['a'], assignee: 'agent-x', blocked: null, created: null, updated: null, claimedAt: null, body: 'B' }]
}

let ids = 0
/** A card as the backend answers it; `column` doubles as the status unless one is given. */
export function card(title, column = 'todo', extra = {}) {
  return {
    source: 'hub', kind: 'karr', id: `k${++ids}`, title, column, status: column, priority: '', tags: [],
    assignee: null, blocked: null, created: null, updated: null, claimedAt: null, body: '', ...extra
  }
}

export function source(name, extra = {}) {
  return { name, kind: 'karr', ok: true, error: null, counts: {}, total: 0, ...extra }
}

export function boards(cards, extra = {}) {
  return { ...BOARDS, sources: [source('hub')], cards, ...extra }
}

export const flat = s => s.replace(/\s+/g, ' ').trim()
/** Without any white space: how a sentence is split over elements does not matter. */
export const squash = s => s.replace(/\s+/g, '')

export const isButton = n => ['button', 'Button', 'RowButton'].includes(n.type) || n.props.role === 'tab'

export function within(node) {
  return [node, ...node.children.filter(c => typeof c !== 'string').flatMap(within)]
}

/** The elements that say `needle` in three words or more, outside the source filter. */
export function sentencesWith(v, needle) {
  const inFilter = n => {
    for (let p = n; p; p = p.parent) if (p.type === 'Select') return true
    return within(n).some(c => c.type === 'Select')
  }
  return v.elements().filter(n => n.type !== 'style' && !inFilter(n) && v.textOf(n).includes(needle) && v.textOf(n).split(' ').length >= 3)
}

/** The texts of two words or more. */
export const sentences = v => new Set(v.page.textNodes().map(t => flat(t.text)).filter(t => t.includes(' ')))

/** Queries over one mounted tree. */
export function view(page, settle) {
  const elements = () => page.elements()
  const textOf = node => flat(page.text(node))
  const all = () => textOf()
  const nameOf = n => flat(n.props['aria-label'] ?? page.text(n))
  const has = (node, needle) => squash(page.text(node)).includes(squash(needle))
  const exact = needle => elements().find(n => squash(page.text(n)) === squash(needle))
  const buttons = (scope) => (scope ? within(scope) : elements()).filter(isButton)
  const button = (name, scope) =>
    buttons(scope).find(n => (name instanceof RegExp ? name.test(nameOf(n)) : squash(nameOf(n)) === squash(name)))
  const click = async node => {
    if (!node) throw new Error('nothing to click')
    if (node.props.disabled) throw new Error(`disabled: ${nameOf(node)}`)
    page.fire(node, 'onClick')
    await settle()
    page.check()
  }
  const titleNode = title => page.textNodes().find(t => flat(t.text) === title)?.parent
  const shows = title => !!titleNode(title)
  /** The tile of a card: the list item (or article) around its title, else the button around it. */
  const tile = title => {
    let n = titleNode(title)
    if (!n) throw new Error(`no card with the title ${title}`)
    let fallback = null
    for (; n; n = n.parent) {
      if (['li', 'article'].includes(n.type) || ['listitem', 'article'].includes(n.props.role)) return n
      if (isButton(n)) fallback ??= n
    }
    if (!fallback) throw new Error(`no tile (li, article or button) around ${title}`)
    return fallback
  }
  const isHeading = n => ['h2', 'h3', 'h4'].includes(n.type) || n.props.role === 'heading'
  /** The whole column under the heading that starts with `name`: the largest node with no other column. */
  const column = (name, names = ['Backlog', 'Todo', 'In progress', 'Review', 'Done']) => {
    const columnHeadings = scope =>
      within(scope).filter(n => isHeading(n) && names.some(x => squash(page.text(n)).startsWith(squash(x))))
    let n = elements().find(e => isHeading(e) && squash(page.text(e)).startsWith(squash(name)))
    if (!n) throw new Error(`no column heading ${name}`)
    while (n.parent && columnHeadings(n.parent).length === 1) n = n.parent
    return n
  }
  const tablist = () => elements().find(n => n.props.role === 'tablist')
  const tabs = () => (tablist() ? within(tablist()).filter(n => n.props.role === 'tab') : [])
  const tab = name => tabs().find(n => squash(page.text(n)).startsWith(squash(name)))
  const select = () => elements().find(n => n.type === 'Select')
  const items = () => (select() ? within(select()).filter(n => n.type === 'SelectItem') : [])
  const pickSource = async name => {
    const item = name === 'All sources' ? items()[0] : items().find(n => textOf(n).includes(name))
    if (!item) throw new Error(`the source filter has no item ${name}`)
    select().props.onValueChange(item.props.value)
    await settle()
    page.check()
  }
  return {
    page, settle, elements, textOf, all, nameOf, has, exact, buttons, button, click, titleNode, shows, tile,
    column, tablist, tabs, tab, select, items, pickSource
  }
}

/** A registered plugin with a fake context that answers `/boards` with `answer` (a value or a function). */
export async function setup({ answer = BOARDS, stored = {} } = {}) {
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
  h.restHandler = typeof answer === 'function' ? answer : async () => answer
  plugin.register(h.ctx)
  const data = area => h.contributions.find(c => c.area === pinConstant(area))
  return { h, stored, settle, mount, data }
}

export async function openPage({ boards: answer = BOARDS, stored = {} } = {}) {
  const s = await setup({ answer, stored })
  const page = s.mount(s.data('ROUTES_AREA').render())
  await s.settle()
  page.check()
  return { h: s.h, stored, ...view(page, s.settle) }
}

export async function openTask(attrs, { boards: answer = BOARDS } = {}) {
  const s = await setup({ answer })
  const page = s.mount(s.data('TRANSCRIPT_DIRECTIVE_AREA').data.render({ attrs, streaming: false }))
  await s.settle()
  page.check()
  return { h: s.h, ...view(page, s.settle) }
}
