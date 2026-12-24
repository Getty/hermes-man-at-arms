// man-at-arms: one page in Hermes Desktop and the Webapp with the cards of the configured board sources
// (providers: karr, Hermes' own kanban, JSON files, ...), in the columns backlog / todo / in-progress / review / done. Read only.
//
// Loaded uncompiled by Desktop's plugin loader: imports only '@hermes/plugin-sdk', 'react' and
// 'react/jsx-runtime', no JSX syntax. The app's Tailwind build does not see this file, so a utility class only
// it uses would have no rule: the page brings one small stylesheet (`CSS`, every class starts with `maa-`) with
// the app's theme variables and no colour of its own. A `--portal-` variable exists only in Hermes' redesign, so
// each has a fallback for the classic look. The one foreign colour is a tab's, from the config (checked by the
// backend), shown as a dot. A colour never says anything the text does not.
// The backend is `dashboard/plugin_api.py` (`GET /boards`), reached with `ctx.rest`; it needs the plugin
// in `plugins.enabled`, the page needs the toggle in Capabilities -> Plugins.
//
// `register` reads nothing: it only adds the page, its sidebar entry and the transcript directive, and a
// `::task` card shown in a chat reads once, page open or not. Nothing polls but the open page, and not while
// the document is hidden. The mounted page asks `/boards` at once, on the Refresh button and then at the
// backend's `pollSeconds` (60 s), counted from the last answer. With tabs configured there is a tab bar;
// the chosen tab is kept in `ctx.storage`.
//
// The page's name (sidebar and heading) comes from the config with each answer. The last one is kept in
// `ctx.storage`, so the sidebar has it at the next start without a read; a new one replaces the sidebar entry.
//
// What needs a person (blocked, urgent, waiting for review) comes first in its column and is raised. A source or
// configuration error is a sentence with the raw text behind `Details`; after a failed read the last state stays.
//
// The directive `::task{id="k14" source="ops"}` (source optional) draws one card inline in a
// chat message; the model has to be told that it exists, it will not find the name by itself.
//
// Everything a card carries (title, tags, assignee, body, errors) is content, not markup: it is rendered as
// React text children or plain string props only, never as HTML, Markdown, a link or an image.
import {
  Badge,
  Button,
  DisclosureCaret,
  EmptyState,
  ErrorState,
  GlyphSpinner,
  Loader,
  LogView,
  ROUTES_AREA,
  RowButton,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  SIDEBAR_NAV_AREA,
  StatusDot,
  TRANSCRIPT_DIRECTIVE_AREA
} from '@hermes/plugin-sdk'
import { useEffect, useId, useRef, useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'man-at-arms'
const PATH = '/man-at-arms'
const DEFAULT_TITLE = 'Man At Arms'
const POLL_SECONDS = 60
const MIN_POLL_SECONDS = 15
const AGE_TICK_MS = 30000
const DIRECTIVE_MAX_AGE_MS = 15000
const ALL = 'All' // no configured tab may have this name
const ALL_SOURCES = 'All sources' // also the Select value: Radix refuses an empty one
const FIRST_TILES = 8 // in the columns that grow without end
const MORE_TILES = 20
const LONG_COLUMNS = ['backlog', 'done']

const COLUMN_NAMES = { backlog: 'Backlog', todo: 'Todo', 'in-progress': 'In progress', review: 'Review', done: 'Done' }
const COLUMN_COLORS = {
  backlog: '--ui-text-quaternary',
  todo: '--ui-cyan', // blue is the app's colour for actions and selection
  'in-progress': '--ui-yellow',
  review: '--ui-purple',
  done: '--ui-green'
}

// The page's own width decides, not the window's: columns side by side once each is readable, else sections.
const COLUMN_REM = 12
const sideBySide = [5, 6, 7, 8]
  .map(
    n => `@container maa (min-width: ${n * COLUMN_REM + n - 1 + 3}rem) {
  .maa-board[data-columns="${n}"] { grid-template-columns: repeat(${n}, minmax(0, 1fr)); gap: 1rem; align-items: start; }
  .maa-board[data-columns="${n}"] .maa-list { grid-template-columns: minmax(0, 1fr); gap: 0.5rem; }
  .maa-board[data-columns="${n}"] .maa-column[data-empty] { display: grid; }
}`
  )
  .join('\n')

const CSS = `
.maa-page, .maa-inline {
  --maa-card: var(--ui-bg-card);
  --maa-raised: var(--ui-bg-secondary);
  --maa-selected: var(--ui-bg-primary);
  --maa-edge: transparent;
  --maa-bad: var(--portal-text-danger, var(--dt-destructive));
  --maa-warn: var(--portal-status-attention, var(--ui-status-warning));
  --maa-ring: var(--portal-focus-ring-color, var(--ui-accent));
  color: var(--ui-text-primary);
  font-size: var(--portal-type-body-size, 0.875rem);
  line-height: 1.45;
}
:root:not(.dark) :is(.maa-page, .maa-inline) {
  --maa-raised: var(--portal-surface-elevated, var(--ui-bg-elevated));
  --maa-selected: var(--portal-surface-elevated, var(--ui-bg-elevated));
  --maa-edge: var(--ui-stroke-secondary);
}
.maa-page { height: 100%; overflow-x: hidden; overflow-y: auto; container: maa / inline-size; }
.maa-body { display: flex; flex-direction: column; gap: 1.5rem; box-sizing: border-box; min-height: 100%; padding: var(--portal-page-top, 2.5rem) 1.5rem 2rem; }
.maa-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem 1rem; }
.maa-head h1 { margin: 0; }
:root:not([data-shell="portal"]) .maa-head h1 { font-size: 1.5rem; font-weight: 600; line-height: 1.2; letter-spacing: -0.02em; }
.maa-quiet { color: var(--ui-text-tertiary); font-size: var(--portal-type-compact-size, 0.8125rem); }
.maa-busy { display: inline-flex; justify-content: center; width: 1rem; color: var(--ui-text-tertiary); }
.maa-actions, .maa-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; min-width: 0; }
.maa-bar { justify-content: space-between; }
.maa-bar > :last-child:not(:first-child) { margin-left: auto; }
.maa-tabs { display: flex; flex-wrap: wrap; align-self: flex-start; gap: 0.25rem; padding: 0.25rem; border-radius: var(--portal-radius-surface, 6px); background: var(--ui-bg-tertiary); }
.maa-tab { display: inline-flex; align-items: center; gap: 0.5rem; min-height: 2.25rem; padding: 0 0.875rem; border-radius: var(--portal-radius-control, 4px); color: var(--ui-text-secondary); font-size: 0.9375rem; font-weight: 600; cursor: pointer; }
.maa-tab:hover { background: var(--ui-bg-tertiary); color: var(--ui-text-primary); }
.maa-tab[aria-selected="true"] { background: var(--maa-selected); box-shadow: inset 0 0 0 1px var(--maa-edge); color: var(--ui-text-primary); }
.maa-count { color: var(--ui-text-tertiary); font-weight: 500; }
.maa-panel { display: flex; flex-direction: column; gap: 1.5rem; min-width: 0; }
.maa-board { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2rem; }
.maa-column { display: grid; align-content: start; gap: 0.75rem; min-width: 0; }
.maa-column[data-empty] { display: flex; align-items: baseline; }
.maa-column h2 { display: flex; align-items: center; gap: 0.5rem; margin: 0; font-size: 1rem; font-weight: 600; line-height: 1.5; }
.maa-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 17rem), 1fr)); gap: 0.75rem; margin: 0; padding: 0; list-style: none; }
.maa-list:has([aria-expanded="true"]) { align-items: start; }
.maa-list > li { display: grid; min-width: 0; }
.maa-tile { display: flex; flex-direction: column; min-width: 0; --maa-lift: transparent; --maa-over: transparent; border-radius: var(--portal-radius-card, 4px); background: linear-gradient(var(--maa-over), var(--maa-over)), linear-gradient(var(--maa-lift), var(--maa-lift)), var(--maa-card); overflow-wrap: anywhere; }
.maa-tile[data-raised] { --maa-lift: var(--maa-raised); box-shadow: inset 0 0 0 1px var(--maa-edge); }
.maa-tile:has(> .maa-face:hover) { --maa-over: var(--ui-bg-tertiary); }
.maa-face { display: flex; flex: 1; flex-direction: column; gap: 0.5rem; width: 100%; padding: 0.875rem 1rem; text-align: left; cursor: pointer; }
.maa-title { font-size: 0.9375rem; font-weight: 600; line-height: 1.35; }
.maa-tile[data-done] .maa-title { color: var(--ui-text-secondary); font-weight: 500; }
.maa-line { display: flex; flex-wrap: wrap; gap: 0.125rem 0.75rem; color: var(--ui-text-tertiary); font-size: var(--portal-type-compact-size, 0.8125rem); }
.maa-id { font-family: var(--portal-font-mono, var(--dt-font-mono)); font-size: var(--portal-type-meta-size, 0.75rem); line-height: 1.6; }
.maa-who { color: var(--ui-text-secondary); }
.maa-foot { margin-top: auto; }
.maa-states { display: flex; flex-wrap: wrap; gap: 0.25rem 0.875rem; font-size: var(--portal-type-compact-size, 0.8125rem); }
.maa-state { display: flex; align-items: baseline; gap: 0.5rem; min-width: 0; }
.maa-tab > [aria-hidden], .maa-column h2 > :first-child { flex: none; }
.maa-state > :first-child { flex: none; transform: translateY(-1px); }
.maa-word { font-weight: 600; }
.maa-why { color: var(--ui-text-secondary); }
.maa-tile .maa-why { display: block; }
.maa-more { display: grid; gap: 0.625rem; padding: 0 1rem 0.875rem; }
.maa-text { white-space: pre-wrap; color: var(--ui-text-secondary); font-size: var(--portal-type-compact-size, 0.8125rem); line-height: 1.55; }
.maa-tags { display: flex; flex-wrap: wrap; gap: 0.25rem; }
.maa-notices { display: grid; gap: 0.5rem; }
.maa-notice { display: grid; gap: 0.625rem; padding: 0.75rem 1rem; border-radius: var(--portal-radius-card, 4px); background: var(--maa-card); overflow-wrap: anywhere; }
.maa-notice-line { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.25rem 1rem; }
.maa-center { display: grid; flex: 1; place-items: center; min-height: 14rem; }
.maa-fail { display: grid; gap: 1rem; justify-items: center; max-width: 36rem; }
.maa-fail .maa-notice-line { justify-content: center; }
.maa-inline { max-width: 28rem; margin: 0.5rem 0; }
.maa-tab:focus-visible, .maa-tile:has(> .maa-face:focus-visible) { outline: var(--portal-focus-ring-width, 2px) solid var(--maa-ring); outline-offset: var(--portal-focus-ring-outset, 1px); }
.maa-face:focus-visible { outline: none; }
@media (prefers-reduced-motion: no-preference) {
  .maa-tab { transition: background-color 120ms, color 120ms; }
  .maa-tab:hover { transition: none; }
}
@media (hover: none), (pointer: coarse) {
  .maa-tab { min-height: 2.75rem; }
}
@container maa (max-width: 40rem) {
  .maa-body { padding: 1.5rem 1rem 2rem; }
  .maa-bar > :last-child:not(:first-child) { margin-left: 0; }
}
${sideBySide}
`

function text(value) {
  return value === null || value === undefined ? '' : String(value)
}

function errorText(err) {
  return text(err && typeof err === 'object' && 'message' in err ? err.message : err) || 'request failed'
}

function isBoards(data) {
  return (
    data !== null &&
    typeof data === 'object' &&
    Array.isArray(data.columns) &&
    Array.isArray(data.sources) &&
    Array.isArray(data.cards)
  )
}

/** One reader for the page and every card in the transcripts: a read in flight is shared, and an answer
 *  younger than `maxAge` ms is taken again. Failures are not kept. */
function boardsReader(ctx, onTitle) {
  let last = null
  let running = null
  return (maxAge = 0) => {
    if (last && Date.now() - last.at < maxAge) return Promise.resolve(last.data)
    running ??= ctx.rest('/boards').then(
      data => {
        running = null
        if (!isBoards(data)) throw new Error('unexpected answer from the backend')
        last = { data, at: Date.now() }
        onTitle(text(data.title).trim() || DEFAULT_TITLE)
        return data
      },
      err => {
        running = null
        throw err
      }
    )
    return running
  }
}

/** Seconds as a number with the unit of their largest part: "45 s", "2 min", "1 h", "3 d". */
function age(seconds) {
  const s = Math.max(0, Math.floor(seconds))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min`
  if (s < 86400) return `${Math.floor(s / 3600)} h`
  return `${Math.floor(s / 86400)} d`
}

function ago(iso) {
  const t = iso ? Date.parse(iso) : NaN
  return Number.isNaN(t) ? '' : `${age((Date.now() - t) / 1000)} ago`
}

// names the stylesheet by its content: an updated plugin in a running app brings its own
const CSS_NAME = `${ID}-${[...CSS].reduce((hash, c) => (hash * 31 + c.charCodeAt(0)) >>> 0, 0).toString(36)}`

/** The stylesheet; React puts one copy in the document head however many cards ask for it. */
function Styles() {
  return jsx('style', { href: CSS_NAME, precedence: 'default', children: CSS })
}

function Dot({ color }) {
  return jsx(StatusDot, { tone: 'muted', style: { background: color } })
}

const isDone = card => text(card.column) === 'done'
const isBlocked = card => !!card.blocked && !isDone(card)
const isUrgent = card => ['critical', 'urgent'].includes(text(card.priority).toLowerCase()) && !isDone(card)
const isWaiting = card => text(card.column) === 'review'
const isRaised = card => isBlocked(card) || isUrgent(card) || isWaiting(card)

/** A key per card object. Two boards can share a source name and an id (checkouts in folders of the same name), so
 *  repeats are numbered, in the backend's order over all cards: a key does not depend on the tab or the source. */
function cardKeys(cards) {
  const seen = new Map()
  return new Map(
    cards.map(card => {
      const name = JSON.stringify([text(card.source), text(card.id)])
      const nth = (seen.get(name) || 0) + 1
      seen.set(name, nth)
      return [card, nth > 1 ? `${name}#${nth}` : name]
    })
  )
}

/** Blocked, urgent, waiting for review, the rest; the backend's order stays within each. */
function inOrder(cards) {
  const rank = card => (isBlocked(card) ? 0 : isUrgent(card) ? 1 : isWaiting(card) ? 2 : 3)
  return [...cards].sort((a, b) => rank(a) - rank(b))
}

function State({ word, why, ink, dot }) {
  return jsxs('span', {
    className: 'maa-state',
    children: [
      jsx(Dot, { color: dot }),
      jsxs('span', {
        children: [
          jsx('span', { className: 'maa-word', style: { color: ink }, children: word }),
          why ? ' ' : null,
          why ? jsx('span', { className: 'maa-why', children: why }) : null
        ]
      })
    ]
  })
}

function Tile({ card, open, onToggle }) {
  const more = useId()
  const status = text(card.status)
  const blocked = isBlocked(card)
  const why = text(card.blocked)
  // Hermes' kanban has a status "blocked": the word is already there
  const raw = status !== text(card.column) && !(blocked && status.toLowerCase() === 'blocked') ? status : ''
  const claimed = ago(card.claimedAt)
  const updated = ago(card.updated)
  const created = ago(card.created)
  const when = updated ? `updated ${updated}` : created ? `created ${created}` : ''
  const tags = Array.isArray(card.tags) ? card.tags : []
  return jsxs('article', {
    className: 'maa-tile',
    'data-raised': isRaised(card) ? '' : undefined,
    'data-done': isDone(card) ? '' : undefined,
    children: [
      jsxs(RowButton, {
        className: 'maa-face',
        'aria-expanded': open,
        'aria-controls': open ? more : undefined,
        onClick: onToggle,
        children: [
          jsx('span', { className: 'maa-title', children: text(card.title) }),
          jsxs('span', {
            className: 'maa-line',
            children: [
              jsx('span', { className: 'maa-id', children: text(card.id) }),
              jsx('span', { children: text(card.source) }),
              text(card.priority).toLowerCase() === 'high' ? jsx('span', { children: 'High priority' }) : null,
              raw ? jsx('span', { children: raw }) : null
            ]
          }),
          isRaised(card)
            ? jsxs('span', {
                className: 'maa-states',
                children: [
                  blocked
                    ? jsx(State, { word: 'Blocked', why: why.toLowerCase() === 'blocked' ? '' : why, ink: 'var(--maa-bad)', dot: 'var(--maa-bad)' })
                    : null,
                  isUrgent(card) ? jsx(State, { word: 'Urgent', ink: 'var(--maa-warn)', dot: 'var(--maa-warn)' }) : null,
                  isWaiting(card) ? jsx(State, { word: 'Waiting for review', dot: `var(${COLUMN_COLORS.review})` }) : null
                ]
              })
            : null,
          card.assignee || when
            ? jsxs('span', {
                className: 'maa-line maa-foot',
                children: [
                  card.assignee
                    ? jsx('span', { className: 'maa-who', children: `${text(card.assignee)}${claimed ? `, claimed ${claimed}` : ''}` })
                    : null,
                  when ? jsx('span', { children: when }) : null
                ]
              })
            : null
        ]
      }),
      open
        ? jsxs('div', {
            className: 'maa-more',
            id: more,
            children: [
              jsx('div', { className: 'maa-text', children: text(card.body) || 'No description.' }),
              tags.length
                ? jsx('div', {
                    className: 'maa-tags',
                    children: tags.map((tag, i) => jsx(Badge, { variant: 'muted', children: text(tag) }, `${text(tag)}:${i}`))
                  })
                : null
            ]
          })
        : null
    ]
  })
}

function Column({ name, cards, keys, openKey, setOpenKey }) {
  const [extra, setExtra] = useState(0)
  const list = useRef(null)
  const focusAt = useRef(null)
  useEffect(() => {
    // the button may be gone after its click: the first new card takes the focus
    if (focusAt.current !== null) list.current?.children?.[focusAt.current]?.querySelector?.('button')?.focus()
    focusAt.current = null
  }, [extra])

  const ordered = inOrder(cards)
  const limit = LONG_COLUMNS.includes(name)
    ? Math.max(FIRST_TILES, ordered.filter(isRaised).length) + extra
    : ordered.length
  const hidden = Math.max(0, ordered.length - limit)
  return jsxs('section', {
    className: 'maa-column',
    'data-empty': ordered.length ? undefined : '',
    children: [
      jsxs('h2', {
        children: [
          jsx(Dot, { color: `var(${COLUMN_COLORS[name] || '--ui-text-quaternary'})` }),
          jsx('span', { children: COLUMN_NAMES[name] || text(name) }),
          jsx('span', { className: 'maa-count', children: String(ordered.length) })
        ]
      }),
      ordered.length
        ? jsx('ul', {
            className: 'maa-list',
            ref: list,
            children: ordered.slice(0, limit).map(card => {
              const key = keys.get(card)
              return jsx(
                'li',
                { children: jsx(Tile, { card, open: openKey === key, onToggle: () => setOpenKey(openKey === key ? null : key) }) },
                key
              )
            })
          })
        : jsx('span', { className: 'maa-quiet', children: 'No cards' }),
      hidden
        ? jsx('div', {
            children: jsx(Button, {
              size: 'sm',
              variant: 'ghost',
              onClick: () => {
                focusAt.current = limit
                setExtra(n => n + MORE_TILES)
              },
              children: `Show more (${hidden})`
            })
          })
        : null
    ]
  })
}

/** The technical text of an error, whole, behind a button. */
function Details({ raw, line }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const button = jsxs(Button, {
    size: 'sm',
    variant: 'text',
    'aria-expanded': open,
    'aria-controls': open ? id : undefined,
    onClick: () => setOpen(v => !v),
    children: ['Details', jsx(DisclosureCaret, { open, instant: true })]
  })
  return [
    jsxs('div', { className: 'maa-notice-line', children: [line, button] }, 'line'),
    open ? jsx(LogView, { id, children: text(raw) }, 'raw') : null
  ]
}

/** `sentence` is what happened, `rest` what it means for the page. */
function Notice({ sentence, rest, raw, partly = false }) {
  return jsx('div', {
    className: 'maa-notice',
    children: jsx(Details, {
      raw,
      line: jsxs('span', {
        className: 'maa-state',
        children: [
          jsx(Dot, { color: partly ? 'var(--maa-warn)' : 'var(--maa-bad)' }),
          jsxs('span', {
            children: [
              jsx('span', { children: sentence }),
              rest ? ' ' : null,
              rest ? jsx('span', { className: 'maa-why', children: rest }) : null
            ]
          })
        ]
      })
    })
  })
}

function sourceProblem(source, sources) {
  if (source.kind === 'config') {
    return { partly: true, sentence: 'The configuration has a problem.', rest: 'What could be read from it is used.' }
  }
  const name = `"${text(source.name)}"`
  if (source.ok) {
    return { partly: true, sentence: `${name} could only be read in part.`, rest: 'Some of its cards may be missing.' }
  }
  const others = sources.some(s => s !== source && s.kind !== 'config' && s.ok)
  return { sentence: `${name} could not be read.`, rest: others ? 'The other sources are shown.' : '' }
}

const TAB_STEP = {
  ArrowRight: (i, n) => (i + 1) % n,
  ArrowLeft: (i, n) => (i - 1 + n) % n,
  Home: () => 0,
  End: (_i, n) => n - 1
}

function TabBar({ tabs, cards, current, onPick, id }) {
  const entries = [{ name: ALL, color: null }, ...tabs]
  const onKeyDown = event => {
    const step = TAB_STEP[event.key]
    if (!step || event.ctrlKey || event.metaKey || event.altKey) return
    event.preventDefault()
    const next = step(entries.findIndex(tab => tab.name === current), entries.length)
    onPick(text(entries[next].name))
    event.currentTarget?.querySelectorAll?.('[role="tab"]')?.[next]?.focus()
  }
  return jsx('div', {
    className: 'maa-tabs',
    role: 'tablist',
    'aria-label': 'Tabs',
    onKeyDown,
    children: entries.map((tab, i) => {
      const name = text(tab.name)
      const count = name === ALL ? cards.length : cards.filter(card => inTab(card, name)).length
      return jsxs(
        'button',
        {
          type: 'button',
          className: 'maa-tab',
          role: 'tab',
          id: `${id}-tab-${i}`,
          'aria-selected': current === name,
          'aria-controls': `${id}-panel`,
          tabIndex: current === name ? 0 : -1,
          onClick: () => onPick(name),
          children: [
            tab.color ? jsx(Dot, { color: text(tab.color) }) : null,
            jsx('span', { children: name }),
            jsx('span', { className: 'maa-count', children: String(count) })
          ]
        },
        name
      )
    })
  })
}

function inTab(card, name) {
  return Array.isArray(card.tabs) && card.tabs.includes(name)
}

function SourceFilter({ names, cards, pick, onPick }) {
  const item = (value, count) =>
    jsxs(
      SelectItem,
      { value, children: [jsx('span', { children: value }), ' ', jsx('span', { className: 'maa-count', children: String(count) })] },
      value
    )
  return jsxs(Select, {
    value: pick || ALL_SOURCES,
    onValueChange: value => onPick(value === ALL_SOURCES ? '' : value),
    children: [
      jsx(SelectTrigger, { 'aria-label': 'Source', style: { width: 'auto', maxWidth: '100%' }, children: jsx(SelectValue, {}) }),
      jsxs(SelectContent, {
        align: 'end',
        children: [item(ALL_SOURCES, cards.length), ...names.map(name => item(name, cards.filter(c => c.source === name).length))]
      })
    ]
  })
}

function summary(cards) {
  return [
    [cards.filter(isBlocked).length, 'blocked'],
    [cards.filter(isUrgent).length, 'urgent'],
    [cards.filter(isWaiting).length, 'waiting for review']
  ]
    .filter(([n]) => n)
    .map(([n, word]) => `${n} ${word}`)
    .join(' · ')
}

function Nothing({ data, tab, pick }) {
  if (data.cards.length) {
    const where = [tab === ALL ? '' : `in the tab "${tab}"`, pick ? `from the source "${pick}"` : ''].filter(Boolean).join(' ')
    return jsx(EmptyState, { title: 'No cards here', description: `There are no cards ${where}. Another tab or source may have some.` })
  }
  const real = data.sources.filter(s => s.kind !== 'config')
  if (real.length && real.every(s => !s.ok)) return null // the notices above say it
  return jsx(EmptyState, {
    title: real.some(s => s.total > 0) ? 'No cards to show' : 'No cards yet',
    description: real.some(s => s.total > 0)
      ? 'The sources have cards, but none to show here: they are archived, or done and beyond the limit.'
      : real.length
        ? 'The configured sources have no cards. New ones show up here.'
        : 'No board was found. Name your sources in man-at-arms.json in the Hermes home, and their cards show up here.'
  })
}

function BoardsPage({ ctx, read, title }) {
  const [view, setView] = useState({ data: null, error: null, loading: true, quiet: false })
  const [tab, setTab] = useState(() => text(ctx.storage.get('tab', ALL)))
  const [pick, setPick] = useState('') // source name, '' = all
  const [openKey, setOpenKey] = useState(null)
  const [, setTick] = useState(0)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let gone = false
    let stopPoll = null
    let seconds = POLL_SECONDS
    // the next read is timed from this one's answer, so reads never pile up
    const next = () => {
      if (!gone) stopPoll = ctx.setTimeout(poll, seconds * 1000)
    }
    const poll = () => {
      // a window that is hidden or minimised is not read for; the next tick asks again
      if (globalThis.document?.hidden) next()
      else load(true)
    }
    const load = quiet => {
      setView(v => ({ ...v, loading: true, quiet }))
      read().then(
        data => {
          if (gone) return
          const wanted = Number(data.pollSeconds)
          seconds = wanted > 0 ? Math.max(MIN_POLL_SECONDS, wanted) : POLL_SECONDS
          setView({ data, error: null, loading: false, quiet: false })
          next()
        },
        err => {
          if (gone) return
          setView(v => ({ ...v, error: errorText(err), loading: false }))
          next()
        }
      )
    }
    load(false)
    const stopTick = ctx.setInterval(() => setTick(n => n + 1), AGE_TICK_MS)
    return () => {
      gone = true
      stopPoll?.()
      stopTick()
    }
  }, [ctx, read, reload])

  const { data, error, loading, quiet } = view
  const id = useId()
  const sources = data ? data.sources : []
  const tabs = data && Array.isArray(data.tabs) ? data.tabs : []
  const current = tabs.some(t => t.name === tab) ? tab : ALL
  const tabCards = !data ? [] : current === ALL ? data.cards : data.cards.filter(c => inTab(c, current))
  const names = [...new Set(sources.filter(s => s.kind !== 'config').map(s => text(s.name)))].filter(Boolean)
  const source = names.length > 1 && names.includes(pick) ? pick : ''
  const shown = tabCards.filter(c => !source || c.source === source)
  const counts = summary(shown)
  const keys = cardKeys(data ? data.cards : [])
  const broken = sources.filter(s => s.error)
  const again = () => setReload(n => n + 1)
  const pickTab = name => {
    setTab(name)
    ctx.storage.set('tab', name)
  }
  return jsxs('div', {
    className: 'maa-page',
    'data-page-surface': '', // the app's own page scale for its heading, buttons, select and empty state
    children: [
      jsx(Styles, {}),
      jsxs('div', {
        className: 'maa-body',
        children: [
          jsxs('header', {
            className: 'maa-head',
            children: [
              jsx('h1', { children: title() }),
              jsxs('div', {
                className: 'maa-actions',
                children: [
                  // always there, so nothing moves; the first read has its own loader, a poll stays quiet
                  jsx('span', {
                    className: 'maa-busy',
                    children: loading && !quiet && (data || error) ? jsx(GlyphSpinner, { ariaLabel: 'Reading the boards' }) : null
                  }),
                  data ? jsx('span', { className: 'maa-quiet', children: `read ${ago(data.generatedAt)}` }) : null,
                  // never disabled: that would take the keyboard focus away; a read in flight is shared anyway
                  jsx(Button, { size: 'sm', variant: 'outline', 'aria-busy': loading, onClick: again, children: 'Refresh' })
                ]
              })
            ]
          }),
          tabs.length ? jsx(TabBar, { tabs, cards: data.cards, current, onPick: pickTab, id }) : null,
          !data && !error
            ? jsx('div', { className: 'maa-center', children: jsx(Loader, { 'aria-label': 'Reading the boards' }) })
            : null,
          !data && error
            ? jsx('div', {
                className: 'maa-center',
                children: jsxs(ErrorState, {
                  title: 'The boards could not be read',
                  description: 'The man-at-arms backend gave no usable answer. The page keeps trying by itself.',
                  children: [
                    jsxs('div', {
                      className: 'maa-fail',
                      children: [
                        jsx(Button, { size: 'sm', onClick: again, children: 'Try again' }),
                        jsx('div', { children: jsx(Details, { raw: error, line: null }) })
                      ]
                    }, 'actions')
                  ]
                })
              })
            : null,
          data
            ? jsxs('div', {
                className: 'maa-panel',
                role: tabs.length ? 'tabpanel' : undefined,
                id: tabs.length ? `${id}-panel` : undefined,
                'aria-labelledby': tabs.length ? `${id}-tab-${tabs.findIndex(t => t.name === current) + 1}` : undefined,
                children: [
                  counts || names.length > 1
                    ? jsxs('div', {
                        className: 'maa-bar',
                        children: [
                          counts ? jsx('span', { className: 'maa-quiet', children: counts }) : null,
                          names.length > 1 ? jsx(SourceFilter, { names, cards: tabCards, pick: source, onPick: setPick }) : null
                        ]
                      })
                    : null,
                  error || broken.length
                    ? jsxs('div', {
                        className: 'maa-notices',
                        children: [
                          error
                            ? jsx(Notice, { sentence: 'The boards could not be read again.', rest: 'This is the last state.', raw: error, partly: true }, 'backend')
                            : null,
                          ...broken.map((s, i) =>
                            jsx(Notice, { ...sourceProblem(s, sources), raw: s.error }, `${text(s.name)}:${i}`)
                          )
                        ]
                      })
                    : null,
                  shown.length
                    ? jsx('div', {
                        className: 'maa-board',
                        'data-columns': data.columns.length,
                        children: data.columns.map(name =>
                          // another tab or source starts its columns short again
                          jsx(
                            Column,
                            { name, cards: shown.filter(c => c.column === name), keys, openKey, setOpenKey },
                            `${current}|${source}|${name}`
                          )
                        )
                      })
                    : jsx(Nothing, { data, tab: current, pick: source })
                ]
              })
            : null
        ]
      })
    ]
  })
}

function TaskCard({ read, id, source, streaming }) {
  const [state, setState] = useState({ card: null, error: null, done: false })
  const [open, setOpen] = useState(true)
  useEffect(() => {
    if (streaming || !id) return undefined
    let gone = false
    read(DIRECTIVE_MAX_AGE_MS).then(
      data => {
        if (gone) return
        const want = id.toLowerCase()
        const card = data.cards.find(c => text(c.id).toLowerCase() === want && (!source || c.source === source))
        setState({ card: card || null, error: null, done: true })
      },
      err => {
        if (!gone) setState({ card: null, error: errorText(err), done: true })
      }
    )
    return () => {
      gone = true
    }
  }, [read, id, source, streaming])

  const quiet = children => jsx('div', { className: 'maa-quiet', children })
  return jsxs('div', {
    className: 'maa-inline',
    children: [
      jsx(Styles, {}),
      !id
        ? quiet('A task card without an id.')
        : state.card
          ? jsx(Tile, { card: state.card, open, onToggle: () => setOpen(v => !v) })
          : state.error
            ? jsx(Notice, { sentence: `The card ${id} could not be read.`, raw: state.error })
            : quiet(
                state.done ? `No card ${id}${source ? ` in ${source}` : ''}.` : jsx(GlyphSpinner, { ariaLabel: `Reading ${id}` })
              )
    ]
  })
}

export default {
  id: ID,
  register(ctx) {
    let name = text(ctx.storage.get('title', DEFAULT_TITLE)).trim() || DEFAULT_TITLE
    let gone = false
    ctx.onDispose(() => {
      gone = true
    })
    const nav = () => ({ id: 'nav', area: SIDEBAR_NAV_AREA, data: { path: PATH, label: name, codicon: 'checklist' } })
    const read = boardsReader(ctx, title => {
      // an answer that comes after the plugin was switched off must not bring the entry back
      if (gone || title === name) return
      name = title
      ctx.storage.set('title', name)
      ctx.register(nav()) // the same id: the registry replaces the entry
    })
    ctx.registerMany([
      { id: 'page', area: ROUTES_AREA, data: { path: PATH }, render: () => jsx(BoardsPage, { ctx, read, title: () => name }) },
      nav(),
      {
        id: 'task-card',
        area: TRANSCRIPT_DIRECTIVE_AREA,
        data: {
          name: 'task',
          render: ({ attrs, streaming }) =>
            jsx(TaskCard, {
              read,
              id: text(attrs && attrs.id).slice(0, 64),
              source: text(attrs && attrs.source).slice(0, 64),
              streaming: !!streaming
            })
        }
      }
    ])
  }
}
