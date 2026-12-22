// Stand-in for 'react' and 'react/jsx-runtime' in the desktop tests (from hermes-claude-code-sessions): elements as plain
// objects and a small renderer with hooks, enough to mount the plugin's page and read what it shows.
//
// A key used twice among siblings (React warns, and may then drop or double a child) is recorded and listed
// by `page.keyClashes()`; the second one renders under a name of its own.
//
// What it is NOT: React. No keys-based reordering, no batching beyond one microtask, no Suspense, no
// context providers (a context gives its default). A hook the page needs and this file lacks fails the
// link with "does not provide an export named": ask the test writer (tests/ is not the worker's).
//
// Refs (from hermes-claude-code-sessions): a host node with a `ref` prop (a ref object or a function) gets a stand-in for its DOM
// element (every host node has one, on `node.dom`, kept across renders): `{ scrollTop, scrollHeight,
// clientHeight }` and the few DOM members a page needs to move focus (`focus`, `click`, `querySelector(All)`,
// `children`, `parentElement`, siblings, `closest`, `contains`, `getAttribute`). `page.fire(node, 'onKeyDown',
// { key })` runs an event through the node and its ancestors, `page.focused()` is the last focused
// stand-in, `page.document` a stand-in for `document` (a test puts it on globalThis itself). At every
// render, before the effects run, `scrollHeight` is set to PX_PER_TEXT for each text in the node's subtree
// (what the real DOM does when the content grows) and `clientHeight` stays what the test set (300 at
// first). `scrollTop` is a plain property the page and the test both write (no clamping, no scroll event:
// a test that plays a user scrolling sets it and calls the node's `onScroll` itself). `page.dom(node)`
// returns the stand-in of a node that has a ref.
//
// `mount(element)` returns the handle the tests use; SDK components (see fake-sdk-base.mjs) render as
// host nodes whose `type` is the component's name, so a test can see which one the page used.

export const Fragment = Symbol.for('react.fragment')

export function jsx(type, props, key) {
  return { $el: true, type, props: props ?? {}, key: key ?? props?.key ?? null }
}
export const jsxs = jsx
export const jsxDEV = jsx

export function createElement(type, props, ...children) {
  const p = { ...(props ?? {}) }
  if (children.length) {
    p.children = children.length === 1 ? children[0] : children
  }
  return jsx(type, p, props?.key ?? null)
}

let currentFiber = null

function hook(init) {
  const fiber = currentFiber
  if (!fiber) {
    throw new Error('a hook was called outside a component render')
  }
  const i = fiber.i++
  if (!(i in fiber.hooks)) {
    fiber.hooks[i] = init()
  }
  return fiber.hooks[i]
}

function depsChanged(prev, next) {
  if (prev === undefined || next === undefined) {
    return true
  }
  return prev.length !== next.length || next.some((d, i) => !Object.is(d, prev[i]))
}

export function useState(initial) {
  const fiber = currentFiber
  const h = hook(() => ({ value: typeof initial === 'function' ? initial() : initial }))
  h.set ??= v => {
    const next = typeof v === 'function' ? v(h.value) : v
    if (!Object.is(next, h.value)) {
      h.value = next
      fiber.root.schedule()
    }
  }
  return [h.value, h.set]
}

export function useReducer(reducer, initial, init) {
  const [state, setState] = useState(() => (init ? init(initial) : initial))
  const h = hook(() => ({}))
  h.dispatch ??= action => setState(s => reducer(s, action))
  return [state, h.dispatch]
}

export function useRef(initial) {
  return hook(() => ({ current: initial }))
}

export function useMemo(fn, deps) {
  const h = hook(() => ({ has: false, deps: undefined, value: undefined }))
  if (!h.has || depsChanged(h.deps, deps)) {
    h.value = fn()
    h.deps = deps
    h.has = true
  }
  return h.value
}

export function useCallback(fn, deps) {
  return useMemo(() => fn, deps)
}

export function useEffect(fn, deps) {
  const fiber = currentFiber
  const h = hook(() => ({ deps: undefined, cleanup: null, ran: false }))
  if (!h.ran || depsChanged(h.deps, deps)) {
    fiber.root.effects.push({ h, fn, deps })
  }
}
export const useLayoutEffect = useEffect

export function useId() {
  return hook(() => ({ id: `:r${Math.random().toString(36).slice(2, 6)}:` })).id
}

export function useContext(context) {
  return context._default
}

export function createContext(def) {
  return { _default: def, Provider: ({ children }) => children }
}

export function useSyncExternalStore(subscribe, getSnapshot) {
  const [, bump] = useState(0)
  useEffect(() => subscribe(() => bump(n => n + 1)), [subscribe])
  return getSnapshot()
}

export const memo = c => c

function expand(node, path, root, parent) {
  if (node == null || typeof node === 'boolean') {
    return []
  }
  if (typeof node === 'string' || typeof node === 'number') {
    return [String(node)]
  }
  if (Array.isArray(node)) {
    const seen = new Set()
    return node.flatMap((c, i) => {
      let name = c && c.key != null ? String(c.key) : String(i)
      if (seen.has(name)) {
        root.clashes.push(name)
        name = `${name}#${i}`
      }
      seen.add(name)
      return expand(c, `${path}.${name}`, root, parent)
    })
  }
  if (!node.$el) {
    throw new Error(`not a renderable child: ${Object.prototype.toString.call(node)}`)
  }
  if (node.type === Fragment) {
    return expand(node.props.children, path, root, parent)
  }
  if (typeof node.type === 'function') {
    const id = `${path}<${node.type.name || 'anon'}>`
    let fiber = root.fibers.get(id)
    if (!fiber || fiber.type !== node.type) {
      fiber = { type: node.type, hooks: [], i: 0, root }
      root.fibers.set(id, fiber)
    }
    root.visited.add(id)
    fiber.i = 0
    currentFiber = fiber
    let out
    try {
      out = node.type(node.props)
    } finally {
      currentFiber = null
    }
    return expand(out, id + '/', root, parent)
  }
  const { children, ...props } = node.props
  const n = { type: node.type, props, children: [], parent, path: `${path}/${node.type}` }
  n.children = expand(children, n.path, root, n)
  return [n]
}

// the text of a <style> is not shown: it is in the tree, but not in `text()` and `textNodes()`
function textOf(node) {
  if (typeof node === 'string') return node
  return node.type === 'style' ? '' : node.children.map(textOf).join(' ')
}

function release(fiber) {
  for (const h of fiber.hooks) {
    if (h && typeof h.cleanup === 'function') {
      h.cleanup()
      h.cleanup = null
    }
  }
}

export const PX_PER_TEXT = 100

function textsIn(node) {
  return typeof node === 'string' ? 1 : node.children.reduce((n, c) => n + textsIn(c), 0)
}

function walk(nodes, out = []) {
  for (const n of nodes) {
    out.push(n)
    if (typeof n !== 'string') {
      walk(n.children, out)
    }
  }
  return out
}

/** `tag`, `#id`, `[attr]`, `[attr="value"]` and comma lists of these; anything else throws. */
function matches(node, selector) {
  return selector.split(',').some(part => {
    const found = part.trim().match(/^([\w-]*)(#[^\[]+)?((?:\[[\w-]+(?:=(?:"[^"]*"|'[^']*'|[^\]]*))?\])*)$/)
    if (!found) {
      throw new Error(`the fake DOM does not know the selector ${selector}`)
    }
    const [, tag, id, attrs] = found
    if (tag && tagOf(node) !== tag) return false
    if (id && node.props.id !== id.slice(1)) return false
    return [...(attrs ?? '').matchAll(/\[([\w-]+)(?:=(["']?)([^\]]*?)\2)?\]/g)].every(([, name, , value]) => {
      const have = attribute(node, name)
      return have !== null && (value === undefined || have === value)
    })
  })
}

const tagOf = node => (['Button', 'RowButton'].includes(node.type) ? 'button' : node.type)

function attribute(node, name) {
  const value = node.props[name === 'tabindex' ? 'tabIndex' : name]
  return value === undefined || value === null ? null : String(value)
}

/** An event through `node` and its ancestors, like a bubbling DOM event. */
function fire(node, handler, init = {}) {
  let stopped = false
  let prevented = false
  const event = {
    ...init,
    target: node.dom,
    currentTarget: node.dom,
    preventDefault: () => {
      prevented = true
    },
    stopPropagation: () => {
      stopped = true
    },
    get defaultPrevented() {
      return prevented
    }
  }
  for (let n = node; n && !stopped; n = n.parent) {
    event.currentTarget = n.dom
    n.props[handler]?.(event)
  }
  return event
}

function standIn(root) {
  const dom = { scrollTop: 0, scrollHeight: 0, clientHeight: 300, node: null }
  const elements = n => n.children.filter(c => typeof c !== 'string')
  const siblings = () => (dom.node.parent ? elements(dom.node.parent) : root.tree.filter(c => typeof c !== 'string'))
  const sibling = step => siblings()[siblings().indexOf(dom.node) + step]?.dom ?? null
  const inside = selector => walk(elements(dom.node)).filter(n => typeof n !== 'string' && matches(n, selector))
  Object.defineProperties(dom, {
    id: { get: () => dom.node.props.id ?? '' },
    children: { get: () => elements(dom.node).map(c => c.dom) },
    parentElement: { get: () => dom.node.parent?.dom ?? null },
    parentNode: { get: () => dom.node.parent?.dom ?? null },
    nextElementSibling: { get: () => sibling(1) },
    previousElementSibling: { get: () => sibling(-1) },
    firstElementChild: { get: () => elements(dom.node)[0]?.dom ?? null },
    lastElementChild: { get: () => elements(dom.node).at(-1)?.dom ?? null }
  })
  dom.querySelectorAll = selector => inside(selector).map(n => n.dom)
  dom.querySelector = selector => inside(selector)[0]?.dom ?? null
  dom.getAttribute = name => attribute(dom.node, name)
  dom.matches = selector => matches(dom.node, selector)
  dom.closest = selector => {
    for (let n = dom.node; n; n = n.parent) if (matches(n, selector)) return n.dom
    return null
  }
  dom.contains = other => {
    for (let n = other?.node; n; n = n.parent) if (n.dom === dom) return true
    return false
  }
  dom.focus = () => {
    if (root.focused === dom) return
    root.focused = dom
    fire(dom.node, 'onFocus')
  }
  dom.blur = () => {
    if (root.focused === dom) root.focused = null
  }
  dom.click = () => fire(dom.node, 'onClick')
  dom.scrollIntoView = () => {}
  return dom
}

export function mount(element) {
  const doms = new Map()
  const root = { fibers: new Map(), visited: new Set(), effects: [], scheduled: false, unmounted: false, error: null, tree: [], focused: null, clashes: [] }
  root.schedule = () => {
    if (root.scheduled || root.unmounted) {
      return
    }
    root.scheduled = true
    queueMicrotask(() => {
      root.scheduled = false
      if (!root.unmounted) {
        try {
          render()
        } catch (e) {
          root.error = e
        }
      }
    })
  }

  function render() {
    root.visited = new Set()
    root.effects = []
    root.tree = expand(element, 'r', root, null)
    for (const [id, fiber] of [...root.fibers]) {
      if (!root.visited.has(id)) {
        release(fiber)
        root.fibers.delete(id)
      }
    }
    const attach = nodes => {
      for (const n of nodes) {
        if (typeof n === 'string') {
          continue
        }
        let dom = doms.get(n.path)
        if (!dom) {
          dom = standIn(root)
          doms.set(n.path, dom)
        }
        dom.node = n
        dom.scrollHeight = PX_PER_TEXT * textsIn(n)
        n.dom = dom
        const ref = n.props.ref
        if (typeof ref === 'function') {
          ref(dom)
        } else if (ref && typeof ref === 'object') {
          ref.current = dom
        }
        attach(n.children)
      }
    }
    attach(root.tree)
    for (const { h, fn, deps } of root.effects) {
      if (typeof h.cleanup === 'function') {
        h.cleanup()
      }
      h.cleanup = fn() ?? null
      h.deps = deps
      h.ran = true
    }
  }

  render()

  const every = () => walk(root.tree).filter(n => typeof n !== 'string')
  const document = {
    hidden: false,
    getElementById: id => every().find(n => n.props.id === id)?.dom ?? null,
    querySelectorAll: selector => every().filter(n => matches(n, selector)).map(n => n.dom),
    querySelector: selector => every().find(n => matches(n, selector))?.dom ?? null,
    get activeElement() {
      return root.focused
    }
  }

  return {
    document,
    fire,
    focused: () => root.focused,
    keyClashes: () => [...root.clashes],
    /** The rendered host tree: `{ type, props, children, parent }`, text as strings. */
    get tree() {
      return root.tree
    },
    /** Every node and text, in document order. */
    all: () => walk(root.tree),
    /** Every element node. */
    elements: () => walk(root.tree).filter(n => typeof n !== 'string'),
    /** Every text, in document order, with its parent element. */
    texts: () => walk(root.tree).flatMap(n => (typeof n === 'string' ? [n] : [])),
    textNodes: () => {
      const out = []
      const visit = n => {
        if (typeof n === 'string' || n.type === 'style') {
          return
        }
        for (const c of n.children) {
          if (typeof c === 'string') {
            out.push({ text: c, parent: n })
          } else {
            visit(c)
          }
        }
      }
      root.tree.forEach(n => (typeof n === 'string' ? out.push({ text: n, parent: null }) : visit(n)))
      return out
    },
    /** The stand-in DOM element of a node that has a `ref` prop (see the top of this file). */
    dom: node => {
      if (!node.props.ref) {
        throw new Error('this node has no ref')
      }
      return node.dom
    },
    text: node => (node === undefined ? root.tree.map(textOf).join(' ') : textOf(node)),
    /** Throws what a re-render threw (state set from an effect or a socket callback). */
    check() {
      if (root.error) {
        throw root.error
      }
    },
    unmount() {
      root.unmounted = true
      for (const fiber of root.fibers.values()) {
        release(fiber)
      }
      root.fibers.clear()
    }
  }
}
