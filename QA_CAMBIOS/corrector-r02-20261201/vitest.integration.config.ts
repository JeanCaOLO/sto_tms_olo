import { defineConfig } from 'vitest/config';
import { relative } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = fileURLToPath(new URL('../../', import.meta.url));
const test = relative(root, fileURLToPath(new URL('./tarifas-http.test.ts', import.meta.url))).replaceAll('\\', '/');
export default defineConfig({ root, test: { environment: 'node', include: [test], testTimeout: 30000 } });
