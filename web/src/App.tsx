import { useEffect, useState } from 'react'
import Capital from './pages/Capital'
import Market from './pages/Market'
import Optimiser from './pages/Optimiser'
import Quality from './pages/Quality'
import { TipProvider } from './parts/Tip'

const PAGES = [
  { hash: '#/quality', name: 'Data quality', Page: Quality },
  { hash: '#/market', name: 'Market and book', Page: Market },
  { hash: '#/capital', name: 'Exposure and capital', Page: Capital },
  { hash: '#/optimiser', name: 'Optimiser', Page: Optimiser },
]
const HOME = PAGES.find(p => p.Page === Optimiser)!
const current = () => PAGES.find(p => p.hash === location.hash) ?? HOME

type Theme = 'light' | 'dark'
const system = (): Theme => (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')

function useTheme() {
  const [chosen, setChosen] = useState(document.documentElement.dataset.theme as Theme | undefined)
  const [os, setOs] = useState(system)
  useEffect(() => {
    const q = matchMedia('(prefers-color-scheme: dark)')
    const follow = () => setOs(system())
    q.addEventListener('change', follow)
    return () => q.removeEventListener('change', follow)
  }, [])
  const theme = chosen ?? os
  const flip = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private window: the choice lasts until reload */ }
    setChosen(next)
  }
  return { theme, flip }
}

export default function App() {
  const { theme, flip } = useTheme()
  const [open, setOpen] = useState(current)
  useEffect(() => {
    const go = () => { setOpen(current()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', go)
    return () => window.removeEventListener('hashchange', go)
  }, [])
  useEffect(() => { document.title = `${open.name} – Capital optimiser` }, [open])
  return (
    <TipProvider key={open.hash}>
      <header className="top">
        <span className="brand">Capital optimiser</span>
        <nav aria-label="Pages">
          {PAGES.map(p => <a key={p.hash} href={p.hash} aria-current={p === open ? 'page' : undefined}>{p.name}</a>)}
        </nav>
        <button type="button" onClick={flip}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button>
      </header>
      <main><open.Page /></main>
    </TipProvider>
  )
}
