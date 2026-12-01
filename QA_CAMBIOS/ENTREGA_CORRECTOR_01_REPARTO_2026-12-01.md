# Entrega 01 — TMS-QA-006 / EXT-LIQ-03

Fecha UTC: 2026-12-01T12:14:27.662Z. Propietario: corrector TMS. Prioridad P3. Estado: LISTO PARA RETEST independiente; sin aprobación UI ni humana AI-DLC.

Base local 2f47c06775bfef382bf6a32b2c3b55c58b6f9525, árbol previamente sucio conservado. Causa confirmada: AllocationBlock interpretaba todo allocation=null como viaje vacío; calculateTrip conserva pedidos cuando faltan zona/base y también devuelve null si falla la lectura de mercancía.

Se añade ordersReadError al resultado de lectura; CalculationSidebar diferencia carga, error, vacío acreditado y requisitos faltantes. AllocationBlock usa una explicación neutral cuando el consumidor desconoce la causa. No cambian consultas, asociaciones, importes, bloqueos ni fixture histórico. La caracterización del vacío ahora aporta la evidencia explícita del consumidor; su snapshot no cambia.

Prueba previa: CalculationSidebar.allocation.test.tsx, salida 1, 4 fallos esperados/1 aprobado (zona, base, error, carga). Tras corrección: 4 archivos, 34 pruebas aprobadas, salida 0. Informe JSON: corrector-r02-20261201/liquidaciones-tests.json. Comando desde TMS: node node_modules/vitest/vitest.mjs run src/pages/liquidaciones/components/CalculationSidebar.allocation.test.tsx src/components/tarifas/CalcBreakdownPanel.test.tsx src/lib/tarifas/__tests__/tripSettlement.base.test.ts src/lib/tarifas/__tests__/tripOrders.test.ts --reporter=json --outputFile=QA_CAMBIOS/corrector-r02-20261201/liquidaciones-tests.json. esbuild requiere ejecución con el usuario propietario; primer intento sandbox terminó 1 antes de correr pruebas.

Regresiones: pedidos conservados sin zona/forma de cobro, bloqueos visibles, error de lectura en simple, pago sin cambios ante fallo de mercancía, vacío real, carga inicial/recalcular/reapertura y reparto válido. Son pruebas en memoria/DOM, no persistencia PostgreSQL ni navegador.

## PREPARACION_UI de consulta

URL prevista del servicio existente: http://localhost:3000/liquidaciones; listener PID17508 comprobado, versión del bundle aún NO acreditada. CLI debe contrastar los módulos servidos con los archivos del paquete antes de habilitar retest. No se reinició el servicio.

Fixture histórico de solo lectura: QAFL-20261127-HTTP-590570, ruta 2e345292-5315-4e2b-a37d-d156dc4bf288; guía dc64a19b-4a0f-4184-9330-45b11bd8ce74; pedido c0a25168-0fb4-4c52-b5c9-b942bbd25957. No es exclusivo de esta sesión ni habilita emisión.

Estado inicial esperado: un pedido tras cargar, sin zona/forma de cobro, emisión bloqueada. Abrir/cerrar/reabrir y desplegar pedidos; esperar carga completa. Esperado: requisitos faltantes explicados, sin afirmar ausencia de pedidos. Prohibido emitir, editar, anular, diferir o corregir el fixture. CLI: consultas de solo lectura por IDs; comparar pedidos/marcas y ausencia de liquidación nueva; conservar el residuo según Jean. La transición 0→1 de tabla no motivó cambios de asociaciones.

Para vacío/error/carga lenta usar el arnés de regresión o un fixture nuevo aislado, nunca alterar el histórico. Emisión integrada USD/VES/CRC se entrega por separado; este informe no la habilita. Diff íntegro/archivos finales se anexarán al paquete reproducible de esta ronda.

## Ampliación final

2026-12-01T14:13:51.504Z: seis suites, 38 pruebas aprobadas, salida 0; tres recorridos CLI de emisión HTTP separados, salida 0. El frontend candidato completo se sirve ahora en http://localhost:3005, con tres módulos relevantes HTTP 200 y hashes registrados en corrector-r02-20261201/manifests/hash-manifest.json. El puerto 3000 no tenía listener en el inventario final; no se le atribuye un reinicio o detención al corrector. Usar la preparación nueva, sin escribir el fixture histórico.
