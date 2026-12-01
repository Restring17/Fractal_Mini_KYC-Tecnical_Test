# Mini KYC Web

React SPA: customer view (`/`) and operator view (`/operator`). Layout and decisions:
[`docs/technical-design.md`](../docs/technical-design.md), section 3.2.

## Run locally

Requires Node.js 24 or later. Start the API first (see [`api/README.md`](../api/README.md)).

```bash
cd web
npm ci
npm run dev
```

The app runs at http://localhost:5173. In development, Vite proxies `/api` and `/health` to
`http://localhost:8000` (override with `VITE_DEV_API_TARGET`), so the API needs no CORS entry.
For a build that calls another host, set `VITE_API_BASE_URL` (see `.env.example`).

## Quality checks

```bash
npm run lint
npm run typecheck
npm test               # or: npm run test:coverage
npm run build
```

Tests use Vitest, Testing Library and MSW. Unhandled requests fail the test.

## Docker

`Dockerfile` builds the bundle with Node 24 and serves it with unprivileged nginx on `PORT`
(default 8080). `VITE_API_BASE_URL` is a **build argument** (baked into the bundle) and
`API_ORIGIN` a **runtime variable** for the CSP `connect-src`; both must point to the same API.
Security headers live in `nginx/security-headers.inc.template`.

## Structure

```
src/
├── app/        # router, providers, layout, not-found page
├── features/   # onboarding (customer), operator, faq-chat (assistant in the customer view)
└── shared/     # typed HTTP client, zod setup, UI components, verification (schemas, labels and what both views show)
```

## Tooling notes

- TypeScript is pinned to 6.0: `typescript-eslint` does not support TypeScript 7 yet.
- ESLint is pinned to 9: `eslint-plugin-jsx-a11y` does not support ESLint 10 yet.
- Import zod from `src/shared/zod.ts`: it turns off `new Function`, which the CSP blocks.
- `error-messages.test.ts` reads the error codes from `../api/app`, so it needs the whole repository.
- In tests, MSW gets form submissions without their body: Node's `fetch` cannot send a jsdom
  `File` inside a form. `api.test.ts` checks the form.
- jsdom has no modal dialogs, so `src/test/setup.ts` replaces `showModal` and `close`. Check the
  focus and the Escape key in a browser.
- The assistant's history needs `position: relative`. Without it, its `sr-only` texts make the whole
  dialog scroll. jsdom has no layout, so check it in a browser, with several answers.
- Each page sets its own `<title>`. `index.html` has none: with two, the browser uses the first one.
- Headless Chromium does not match `@media (hover: hover)` by default, and Tailwind's `hover:` needs
  it. Check hover styles in a normal window.
- jsdom does not apply the CSS, so the operator's table and cards are both visible in the tests.
