import { defineConfig } from 'vitest/config';

// Runner de tests unitarios (lógica pura de Planificación). Los e2e siguen en
// Playwright (test:e2e). Entorno por defecto: node; los tests que necesitan
// DOM declaran `// @vitest-environment jsdom` en su cabecera.
export default defineConfig({
  test: {
    environment: 'node',
    setupFiles: ['src/test/setupI18n.ts', 'src/test/setupTarifas.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.test.{ts,tsx}', 'src/test/**'],
      reporter: ['text-summary', 'json-summary'],
      reportOnFailure: true,
    },
  },
});
