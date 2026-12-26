import {
  createContext,
  useContext,
  useEffect,
  useState,
  type AnchorHTMLAttributes,
  type ReactNode,
} from 'react'

const Router = createContext<{ location: URL; go: (url: string, replace?: boolean) => void } | null>(
  null,
)
const read = () => new URL(window.location.href)

export function Navigation({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState(read)
  useEffect(() => {
    const onPop = () => setLocation(read())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  function go(value: string, replace = false) {
    const next = new URL(value, window.location.href)
    if (next.href === window.location.href) return
    if (replace) window.history.replaceState(null, '', next)
    else window.history.pushState(null, '', next)
    setLocation(next)
  }
  useEffect(() => {
    if (location.hash) {
      let retries = 0,
        timer = 0
      const scroll = () => {
        const section = document.getElementById(location.hash.slice(1))
        if (section) section.scrollIntoView()
        else if (retries++ < 40) timer = window.setTimeout(scroll, 75)
      }
      scroll()
      return () => window.clearTimeout(timer)
    }
    scrollTo(0, 0)
  }, [location.pathname, location.hash])
  return <Router.Provider value={{ location, go }}>{children}</Router.Provider>
}

export function useNavigation() {
  const router = useContext(Router)
  if (!router) throw Error('Navigation is unavailable')
  return router
}

export function Link(props: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  const { go } = useNavigation()
  return (
    <a
      {...props}
      onClick={(event) => {
        props.onClick?.(event)
        if (
          event.defaultPrevented ||
          event.button !== 0 ||
          event.metaKey ||
          event.ctrlKey ||
          event.altKey ||
          event.shiftKey ||
          props.target
        )
          return
        if (new URL(props.href, window.location.href).origin !== window.location.origin) return
        event.preventDefault()
        if (new URL(props.href, window.location.href).href === window.location.href) {
          if (window.location.hash)
            document.getElementById(window.location.hash.slice(1))?.scrollIntoView()
          else scrollTo(0, 0)
        } else go(props.href)
      }}
    />
  )
}
