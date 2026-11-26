import { defineConfig } from 'vitest/config';

// M1 development uses npm run build + backend static assets; no dev API proxy.
export default defineConfig({ test: { include: ['src/**/*.test.ts'] } });
