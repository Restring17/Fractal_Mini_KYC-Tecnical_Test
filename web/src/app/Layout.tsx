import { NavLink, Outlet } from 'react-router'

import { ApiStatus } from '../shared/ui/ApiStatus'
import logo from './fractal-logo.png'

function navClass({ isActive }: { isActive: boolean }): string {
  return `rounded-lg p-3 text-sm focus-visible:outline-2 focus-visible:outline-brand ${
    isActive
      ? 'bg-brand-soft font-semibold text-brand'
      : 'font-medium text-slate-600 hover:bg-slate-100'
  }`
}

const container = 'mx-auto w-full max-w-360 px-4 md:px-8 xl:px-20'

export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col bg-slate-50 text-slate-900">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-20 focus:rounded focus:bg-white focus:px-3 focus:py-2"
      >
        Saltar al contenido
      </a>
      <header className="border-b border-slate-200 bg-white">
        <div
          className={`${container} flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3`}
        >
          <img src={logo} alt="Fractal" width={602} height={99} className="h-4.5 w-auto md:h-6" />
          {/* Under the logo and the navigation on a phone, between them from `md`. */}
          <span className="order-last w-full font-semibold md:order-none md:w-auto md:flex-1 md:border-l md:border-slate-200 md:pl-4">
            Onboarding Digital · KYC
          </span>
          <nav aria-label="Principal" className="flex gap-1">
            <NavLink to="/" end className={navClass}>
              Cliente
            </NavLink>
            <NavLink to="/operator" className={navClass}>
              Operador
            </NavLink>
          </nav>
        </div>
      </header>
      <main id="main" className={`${container} flex-1 pt-4 pb-6 md:py-8`}>
        <Outlet />
      </main>
      {/* On a phone, the status must not go under the assistant's button. */}
      <footer className={`${container} pr-40 pb-4`}>
        <ApiStatus />
      </footer>
    </div>
  )
}
