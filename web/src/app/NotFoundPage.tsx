import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <section aria-labelledby="not-found-title" className="space-y-2">
      <h1 id="not-found-title" className="text-2xl font-semibold text-slate-900">
        Página no encontrada
      </h1>
      <Link to="/" className="text-blue-700 underline">
        Volver al inicio
      </Link>
    </section>
  )
}
