/** Customer view (UC-01). The form arrives in T-19. */
export function OnboardingPage() {
  return (
    <section aria-labelledby="onboarding-title" className="space-y-2">
      <h1 id="onboarding-title" className="text-2xl font-semibold text-slate-900">
        Verifica tu identidad
      </h1>
      <p className="text-slate-700">
        Ingresa tu correo y sube una foto de tu DNI para validar tus datos.
      </p>
    </section>
  )
}
