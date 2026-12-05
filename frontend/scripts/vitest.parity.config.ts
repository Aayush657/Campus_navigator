import { defineConfig } from 'vitest/config'

// Separate config so the exporter never runs as part of `npm test`.
export default defineConfig({ test: { include: ['scripts/export-parity.ts'], testTimeout: 120000 } })
