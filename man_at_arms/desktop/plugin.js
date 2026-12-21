// man-at-arms: one page in Hermes Desktop and the Webapp with the cards of the configured board sources
// (providers: karr, Hermes' own kanban, JSON files, ...), in the columns backlog / todo / in-progress / review / done. Read only.
//
// Loaded uncompiled by Desktop's plugin loader: imports only '@hermes/plugin-sdk', 'react' and
// 'react/jsx-runtime', no JSX syntax, no colours of its own (the UI kit's tones and theme classes).
// The backend is `dashboard/plugin_api.py` (`GET /boards`), reached with `ctx.rest`; it needs the plugin
// in `plugins.enabled`, the page needs the toggle in Settings -> Plugins.
//
// Nothing runs until the page is open: `register` only adds the page, its sidebar entry and the
// transcript directive. The mounted page asks `/boards` at once, on the Refresh button and every 60 s.
//
// The directive `::task{id="k14" source="ops"}` (source optional) draws one card inline in a
// chat message; the model has to be told that it exists, it will not find the name by itself.
//
// Everything a card carries (title, tags, assignee, body, errors) is content, not markup: it is rendered as
// React text children or plain string props only, never as HTML, Markdown, a link or an image.
import { Badge, Button, ROUTES_AREA, SIDEBAR_NAV_AREA, StatusDot, TRANSCRIPT_DIRECTIVE_AREA } from '@hermes/plugin-sdk'
import { useEffect, useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'man-at-arms'
const PATH = '/man-at-arms'
const POLL_MS = 60000
const AGE_TICK_MS = 30000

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

function priorityVariant(priority) {
  switch (text(priority).toLowerCase()) {
    case 'critical':
    case 'urgent':
      return 'destructive'
    case 'high':
      return 'warn'
    default:
      return 'muted'
  }
}

function Card({ card, open, onToggle }) {
  const tags = Array.isArray(card.tags) ? card.tags : []
  const claim = card.assignee
    ? `${text(card.assignee)}${card.claimedAt ? ` · ${ago(card.claimedAt)}` : ''}`
    : null
  const raw = text(card.status) && text(card.status) !== text(card.column) ? text(card.status) : ''
  return jsxs('li', {
    className: 'flex min-w-0 cursor-pointer flex-col gap-1 rounded-md border border-border/60 p-2',
    role: 'button',
    tabIndex: 0,
    title: 'Show or hide the description',
    onClick: onToggle,
    onKeyDown: event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        onToggle()
      }
    },
    children: [
      jsxs('div', {
        className: 'flex min-w-0 flex-wrap items-center gap-1.5',
        children: [
          jsx('span', { className: 'font-mono text-xs font-semibold', children: text(card.id) }),
          jsx(Badge, { variant: 'outline', children: text(card.source) }),
          card.priority ? jsx(Badge, { variant: priorityVariant(card.priority), children: text(card.priority) }) : null,
          raw ? jsx(Badge, { variant: 'muted', children: raw }) : null
        ]
      }),
      jsx('div', { className: 'min-w-0 break-words text-sm', children: text(card.title) }),
      claim
        ? jsxs('div', {
            className: 'flex items-center gap-1.5 text-xs text-muted-foreground',
            children: [jsx(StatusDot, { tone: card.column === 'in-progress' ? 'good' : 'muted' }), jsx('span', { children: claim })]
          })
        : null,
      card.blocked ? jsx('div', { className: 'break-words text-xs text-destructive', children: `blocked: ${text(card.blocked)}` }) : null,
      tags.length
        ? jsx('div', {
            className: 'flex flex-wrap gap-1',
            children: tags.map((tag, i) => jsx(Badge, { variant: 'muted', children: text(tag) }, `${text(tag)}:${i}`))
          })
        : null,
      card.updated ? jsx('div', { className: 'text-xs text-muted-foreground', children: `updated ${ago(card.updated)}` }) : null,
      open && card.body
        ? jsx('div', {
            className: 'whitespace-pre-wrap break-words border-t border-border/50 pt-1 text-xs text-muted-foreground',
            children: text(card.body)
          })
        : null
    ]
  })
}

function Column({ name, cards, openKey, setOpenKey }) {
  return jsxs('section', {
    className: 'flex w-72 min-w-72 shrink-0 flex-col gap-2',
    children: [
      jsxs('div', {
        className: 'flex items-center gap-2',
        children: [
          jsx('h2', { className: 'text-sm font-semibold', children: name }),
          jsx('span', { className: 'text-xs text-muted-foreground', children: String(cards.length) })
        ]
      }),
      cards.length
        ? jsx('ul', {
            className: 'flex flex-col gap-2',
            children: cards.map(card => {
              const key = `${text(card.source)}/${text(card.id)}`
              return jsx(Card, { card, open: openKey === key, onToggle: () => setOpenKey(openKey === key ? null : key) }, key)
            })
          })
        : jsx('div', { className: 'text-xs text-muted-foreground', children: 'No cards.' })
    ]
  })
}

function SourceLine({ source }) {
  const counts = Object.entries(source.counts || {})
    .map(([column, n]) => `${column} ${n}`)
    .join(' · ')
  return jsxs('div', {
    className: 'flex min-w-0 flex-wrap items-center gap-x-2 text-xs',
    children: [
      jsx(StatusDot, { tone: source.ok ? 'good' : 'bad' }),
      jsx('span', { className: 'font-medium', children: text(source.name) }),
      source.ok ? jsx('span', { className: 'text-muted-foreground', children: counts || 'no cards' }) : null,
      source.error ? jsx('span', { className: 'min-w-0 break-words text-destructive', children: text(source.error) }) : null
    ]
  })
}

function BoardsPage({ ctx }) {
  const [view, setView] = useState({ data: null, error: null, loading: true })
  const [pick, setPick] = useState('') // source name, '' = all
  const [openKey, setOpenKey] = useState(null)
  const [, setTick] = useState(0)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let gone = false
    let busy = false // a read that takes long must not be piled on by the next poll
    const load = () => {
      if (busy) return
      busy = true
      setView(v => ({ ...v, loading: true }))
      ctx.rest('/boards').then(
        data => {
          busy = false
          if (gone) return
          if (isBoards(data)) setView({ data, error: null, loading: false })
          else setView(v => ({ ...v, error: 'unexpected answer from the backend', loading: false }))
        },
        err => {
          busy = false
          if (!gone) setView(v => ({ ...v, error: errorText(err), loading: false }))
        }
      )
    }
    load()
    const stopPolling = ctx.setInterval(load, POLL_MS)
    const stopTick = ctx.setInterval(() => setTick(n => n + 1), AGE_TICK_MS)
    return () => {
      gone = true
      stopPolling()
      stopTick()
    }
  }, [ctx, reload])

  const { data, error, loading } = view
  const sources = data ? data.sources : []
  const shown = data ? data.cards.filter(c => !pick || c.source === pick) : []
  return jsxs('div', {
    className: 'flex h-full min-h-0 flex-col gap-3 overflow-hidden p-4',
    children: [
      jsxs('div', {
        className: 'flex flex-wrap items-center gap-2',
        children: [
          jsx('h1', { className: 'text-base font-semibold', children: 'man-at-arms' }),
          jsx(Button, {
            size: 'sm',
            variant: 'outline',
            disabled: loading,
            onClick: () => setReload(n => n + 1),
            children: loading ? 'Loading…' : 'Refresh'
          }),
          data ? jsx('span', { className: 'text-xs text-muted-foreground', children: `read ${ago(data.generatedAt)}` }) : null
        ]
      }),
      error ? jsx('div', { className: 'whitespace-pre-wrap break-words text-sm text-destructive', children: error }) : null,
      data
        ? jsxs('div', {
            className: 'flex flex-wrap gap-1.5',
            children: [
              jsx(Button, { size: 'sm', variant: pick ? 'outline' : 'default', onClick: () => setPick(''), children: 'All' }),
              ...sources
                .filter(s => s.ok || s.kind !== 'config')
                .map(s =>
                  jsx(
                    Button,
                    { size: 'sm', variant: pick === s.name ? 'default' : 'outline', onClick: () => setPick(s.name), children: text(s.name) },
                    text(s.name)
                  )
                )
            ]
          })
        : null,
      data ? jsx('div', { className: 'flex flex-col gap-0.5', children: sources.map(s => jsx(SourceLine, { source: s }, text(s.name))) }) : null,
      !data && !error ? jsx('div', { className: 'text-sm text-muted-foreground', children: 'Reading the boards…' }) : null,
      data
        ? jsx('div', {
            className: 'flex min-h-0 flex-1 gap-3 overflow-auto pb-2',
            children: data.columns.map(name =>
              jsx(Column, { name, cards: shown.filter(c => c.column === name), openKey, setOpenKey }, name)
            )
          })
        : null
    ]
  })
}

function TaskCard({ ctx, id, source, streaming }) {
  const [state, setState] = useState({ card: null, error: null, done: false })
  useEffect(() => {
    if (streaming || !id) return undefined
    let gone = false
    ctx.rest('/boards').then(
      data => {
        if (gone) return
        const want = id.toLowerCase()
        const card = isBoards(data)
          ? data.cards.find(c => text(c.id).toLowerCase() === want && (!source || c.source === source))
          : null
        setState({ card: card || null, error: null, done: true })
      },
      err => {
        if (!gone) setState({ card: null, error: errorText(err), done: true })
      }
    )
    return () => {
      gone = true
    }
  }, [ctx, id, source, streaming])

  if (!id) return jsx('div', { className: 'text-xs text-muted-foreground', children: 'task: no id' })
  if (state.card) return jsx('ul', { className: 'my-1 max-w-md', children: jsx(Card, { card: state.card, open: true, onToggle: () => {} }) })
  const note = state.error ? state.error : state.done ? `No card ${id}${source ? ` in ${source}` : ''}.` : `Reading ${id}…`
  return jsx('div', { className: 'my-1 text-xs text-muted-foreground', children: text(note) })
}

export default {
  id: ID,
  register(ctx) {
    ctx.registerMany([
      { id: 'page', area: ROUTES_AREA, data: { path: PATH }, render: () => jsx(BoardsPage, { ctx }) },
      { id: 'nav', area: SIDEBAR_NAV_AREA, data: { path: PATH, label: 'man-at-arms', codicon: 'checklist' } },
      {
        id: 'task-card',
        area: TRANSCRIPT_DIRECTIVE_AREA,
        data: {
          name: 'task',
          render: ({ attrs, streaming }) =>
            jsx(TaskCard, {
              ctx,
              id: text(attrs && attrs.id).slice(0, 64),
              source: text(attrs && attrs.source).slice(0, 64),
              streaming: !!streaming
            })
        }
      }
    ])
  }
}
