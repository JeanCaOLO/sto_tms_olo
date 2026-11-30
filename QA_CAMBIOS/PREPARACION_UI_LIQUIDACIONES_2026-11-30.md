# Preparación UI — diagnóstico de pedidos de Liquidaciones

Caso: **TMS-QA-006 / EXT-LIQ-02**, continuación de RETEST_EXTENSION_2026-11-30. Estado: **LISTO PARA CONSULTA**, no preparado para emisión integrada. La extensión debe confirmar conexión y capacidades de lectura de red; si no las tiene, registrar ese límite sin cambiar permisos o usar control nativo.

## URL, fuente y fixture

- URL: http://localhost:3000/liquidaciones.
- Sesión referida por la extensión: SuperAdministrador, Costa Rica/CRC. Revalidar antes de actuar.
- Backend local por proxy de Vite: destino por defecto 4000. El destino efectivo de BD y la identidad del backend servido no están acreditados para escrituras.
- Código local inspeccionado: TMS HEAD 2f47c06775bfef382bf6a32b2c3b55c58b6f9525 con cambios ajenos; hashes de las fuentes responsables en evidencias/coordinacion-20261130/resumen.json. Los módulos públicos de Vite respondieron 200. No confundir ese dato con un SHA de build ya cargado por la pestaña.
- Marcador único del fixture histórico: QAFL-20261127-HTTP-590570.
- Ruta: 2e345292-5315-4e2b-a37d-d156dc4bf288.
- Guía: QAFL-20261127-HTTP-590570-G.
- Pedido: QAFL-20261127-HTTP-590570-P.

Este fixture ya existía y tiene retiro compartido pendiente con Jean. Solo se autoriza observarlo. No se crea otro ni se modifica para hacerlo liquidable.

## Estado inicial referido

Listado expandido: una guía/pedido, Entregado/Incluido, 25 kg y ₡500. Modal: zona ausente, forma de cobro ausente, total ₡0, Emitir deshabilitado. El informe de extensión observó cero pedidos en el modal y una devolución. Revalidar sin asumir que esos valores continúan iguales.

## Secuencia permitida

1. Confirmar URL, identidad, país y marcador. Cerrar el modal si está abierto para observar el listado filtrado por el marcador exacto. No tocar fechas, país ni roles.
2. Expandir la fila QA y anotar cantidad de registros, guía/pedido y cualquier error visible. Si la extensión dispone de observación de red, iniciar un registro nuevo de esas lecturas.
3. Abrir Liquidar de esa fila, esperar contenido completo y desplegar «Ver más». Anotar pedidos, advertencias, causas de bloqueo y texto de reparto. No contar una carga transitoria como resultado vacío.
4. Capturar, si la herramienta lo permite, URL de consulta sanitizada, status, duración y respuesta mínima de las lecturas de `tarifas_v_viaje_pedidos` y `tarifas_trip_order_marks`. Corresponden a tripOrder y tripOrderMark: filtro route_id/trip_id de la ruta anterior. Pueden viajar dentro de un batch de lectura; identificar la subconsulta, no dar por inexistente una lectura porque no tenga petición GET independiente.
5. Comparar simple y extendida mediante los controles del modal, sin cambiar datos. El panel simple vuelve a consultar; el extendido recibe los pedidos del cálculo. Observar «No se pudo leer la mercancía…» u otros errores/avisos. Registrar la vista inicial y restaurarla al final.
6. Cerrar y reabrir una sola vez el mismo viaje si es necesario para contrastar la carga. Terminar cerrando el modal. No emitir ni reliquidar.

Conservar solo campos QA necesarios: route_id, guía/pedido, número de registros, order_id/guide_id cuando existan, status/error de consulta y marcas. No copiar Authorization, cookies, tokens, credenciales ni HAR/Copy-as-cURL crudos. No ejecutar SQL o JavaScript arbitrario para acceder a secretos. Si la capacidad de red no está disponible, entregar DOM y declarar la captura BLOQUEADA.

## Acciones prohibidas

No pulsar Anular, Incluir, Liquidar después, Emitir, Re-liquidar ni controles de devoluciones que escriban. Las marcas de pedido se guardan inmediatamente incluso si se cierra sin emitir. No cambiar variables, notas, estado, zona o forma de cobro del fixture. No aprobar pagos, fases o correos. No recargar ni intervenir localhost:8081. No cambiar permisos para habilitar DevTools.

## Esperado e interpretación

- La ruta/guía de listado y modal debe coincidir.
- Zona/base faltantes conservan el bloqueo de emisión.
- «Reparto no calculado» y «sin pedidos» son situaciones diferentes: allocation=null no basta para deducir ausencia de pedidos.
- Si las dos respuestas de pedidos contienen una fila pero el panel muestra cero, aportar la correspondencia y los filtros visibles para el corrector.
- Si alguna lectura falla, registrar el error por separado de vacío legítimo; no atribuir pérdida de datos.
- Si la respuesta cambia entre lecturas, documentar el orden sin concluir que una de ellas es incorrecta.

## Contraste técnico posterior y conservación

La CLI cotejará las consultas, status y campos sanitizados con listTripOrders/orderHandling y los paneles simple/extendido. Sin captura autenticada del caso no se da por comprobado el contenido de la BD compartida. Si se necesita un nuevo probe, el corrector deberá entregar uno de solo lectura con alcance por IDs; la CLI no programará ese arnés.

No se generan filas con esta secuencia; no hay limpieza autorizada. El fixture se conserva conforme a TMS-QA-001/002. Si se observa una escritura inesperada, detenerse y reportar la acción/ID para revisión; no intentar revertirla automáticamente.

Entregar informe nuevo `RETEST_EXTENSION_LIQUIDACIONES_<fecha-hora-real>.md`, con esperado/observado, estado por subcaso, evidencia y límites. No sobrescribir ESTADO_AGENTE ni el informe anterior. El usuario trasladará el informe a la CLI.
