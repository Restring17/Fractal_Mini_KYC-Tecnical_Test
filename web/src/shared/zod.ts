import { z } from 'zod'

// Import zod from here only. By default it compiles object schemas with `new Function`, which
// our CSP blocks and reports. This must run before any schema is created.
z.config({ jitless: true })

export { z }
