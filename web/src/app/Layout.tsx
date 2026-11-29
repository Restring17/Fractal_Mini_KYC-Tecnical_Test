import { NavLink, Outlet } from 'react-router'

import { ApiStatus } from '../shared/ui/ApiStatus'

function navClass({ isActive }: { isActive: boolean }): string {
  return `rounded px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-blue-700 ${
    isActive ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-200'
  }`
}

export function Layout() {
  return (
    <div className="min-h-dvh bg-slate-50">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded focus:bg-white focus:px-3 focus:py-2"
      >
        Saltar al contenido
      </a>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-lg font-semibold text-slate-900">Mini KYC</span>
          <nav aria-label="Principal" className="flex gap-1">
            <NavLink to="/" end className={navClass}>
              Cliente
            </NavLink>
            <NavLink to="/operator" className={navClass}>
              Operador
            </NavLink>
          </nav>
          <ApiStatus />
        </div>
      </header>
      <main id="main" className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
