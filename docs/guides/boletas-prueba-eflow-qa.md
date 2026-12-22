# Boletas de expedición de prueba para eFlow QA

Cómo generar pedidos de prueba de Cofersa (0109) y EPA (0029) para cargarlos en eFlow QA y probar el flujo
Bandeja → Planificación → Cola de Priorización del TMS/OMS.

El script es [`scripts/generar_boletas_eflow_qa.py`](../../scripts/generar_boletas_eflow_qa.py). Rellena la plantilla
"BOLETA DE EXPEDICIONES" de eFlow: un libro con una hoja por pedido (`--salida`) o una carpeta con un Excel por
pedido (`--carpeta`). Todos los datos son reales de QA: no inventa clientes ni artículos.

## Antes de correrlo

| Qué | Para qué | Cómo |
|---|---|---|
| VPN hacia `10.17.224.224` | SQL y API de eFlow QA | — |
| `.env` con `EFLOW_QA_HOST`, `EFLOW_QA_USER` y `EFLOW_QA_PASSWORD` | API de ePRAC QA | Ya están en el `.env` de Eduardo |
| `.env` con `EFLOW_QA_SQL_USER` y `EFLOW_QA_SQL_PASSWORD` | SQL de `EFLOW_OLO_QA_SAP` | El servidor es el mismo del API; se cambia con `EFLOW_QA_SQL_HOST` |
| `.env` con `TMS_DB_*` y túnel a Aurora abierto | Usar solo clientes que el TMS puede ingerir y planificar | `$env:AWS_PROFILE='olo-tms'; scripts/tunel-aurora.ps1` (ver [tunel-ssm-a-rds.md](tunel-ssm-a-rds.md)) |
| Dependencias | python-tds, pg8000, openpyxl | `backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt` |
| La plantilla **limpia** | Base de las boletas | Debe tener solo las hojas `S.O.` y `SERIES`. No está en el repo (ver abajo) |

## Correrlo

Desde la raíz del repo:

```powershell
backend/.venv/Scripts/python scripts/generar_boletas_eflow_qa.py `
  --plantilla C:/ruta/boleta-expediciones.xlsx `
  --fecha-carga 2026-12-14 `
  --salida C:/ruta/boletas-2026-12-14.xlsx `
  --resumen C:/ruta/boletas-2026-12-14.tsv
```

Para un Excel por pedido, se cambia `--salida` por `--carpeta`. La carpeta se crea si no existe y cada archivo se llama
como el pedido (`TMS0000151-N.xlsx`, `9900000051.xlsx`), con su hoja del pedido y la hoja `SERIES`, como la plantilla.
Ejemplo usado el 2026-12-21 (220 pedidos del 23-dic al 4-ene, 5 en cada feriado):

```powershell
backend/.venv/Scripts/python scripts/generar_boletas_eflow_qa.py `
  --plantilla C:/ruta/boleta-expediciones.xlsx --fecha-carga 2026-12-21 --cofersa 165 --epa 55 `
  --carpeta C:/Users/<usuario>/Desktop/boletas-eflow-qa-2026-12-21 `
  --fechas-entrega 2026-12-23,2026-12-24,2026-12-25:5,2026-12-26,2026-12-28,2026-12-29,2026-12-30,2026-12-31,2027-01-01:5,2027-01-02,2027-01-04 `
  --resumen C:/Users/<usuario>/Desktop/boletas-eflow-qa-2026-12-21/resumen.tsv
```

`--fecha-carga` es el día en que se van a cargar las boletas en QA (D). Si se cargan otro día, hay que volver a
generarlas, porque las entregas se calculan desde D.

Al final imprime cuántos pedidos van a cada fecha y `VERIFICACIÓN: sin errores`. Si la verificación encuentra un
error, lo lista y sale con código 1.

### Opciones

| Opción | Por defecto | Qué hace |
|---|---|---|
| `--cofersa` / `--epa` | 150 / 50 | Pedidos por compañía |
| `--reparto` | `20,70,70,40` | Pedidos con entrega a D+1, D+2, D+3 y a más de 3 días. Tiene que sumar Cofersa + EPA. Cada compañía se reparte en proporción |
| `--dias-bandeja` | 3 | En cuántos días (sin domingos, desde D+4) se reparte el grupo de más de 3 días, que se queda en Bandeja porque Planificación mira hasta D+3 |
| `--fechas-entrega` | — | Fechas exactas separadas por comas (`2026-12-16,2026-12-17,...`). Reparte los pedidos parejo entre ellas e ignora `--reparto` y `--dias-bandeja`. `AAAA-MM-DD:N` fija N pedidos en esa fecha; el resto se reparte entre las demás |
| `--carpeta` | — | En lugar de `--salida`: un Excel por pedido en esa carpeta |
| `--historia-dias` | 400 | Cuántos días de pedidos reales se leen del API |
| `--semilla` | La fecha de carga | Con la misma semilla y los mismos datos de QA sale el mismo archivo |
| `--resumen` | — | TSV con un renglón por pedido (compañía, pedido, cliente, entrega, líneas, unidades, total) |
| `--sin-aurora` | — | No filtra por Aurora. Algunos pedidos pueden saltarse en la ingesta o quedar sin zona |
| `--almacen-destino` | `0001` | Valor de "Id Almacén Destino". `''` lo deja vacío |
| `--sobrescribir` | — | Permite reemplazar un `--salida` que ya existe, o borrar los `.xlsx` de una `--carpeta` que ya tiene archivos |

## Qué genera

- **Cabecera:**
  - Compañía y sucursal `0001`, con tipo `EXPERP` (sin Cross Docking).
  - "Fecha" es D, "Fecha programada" es la entrega y "Fecha despacho" es igual a la programada.
  - Las tres fechas van como **texto** `2026-12-14 00:00:00`, no como fecha de Excel. Ver "Errores comunes".
  - En Cofersa, la Referencia 1 y 2 salen de los pedidos anteriores del cliente, y la Referencia 3 es el total.
  - "Id Almacén Destino" lleva `0001`, el único almacén de QA (se cambia con `--almacen-destino`). La importación no
    lo valida, solo lo guarda en `EXPEDICIONESCABECERA.IDALMACENDESTINO`; los pedidos reales de QA lo tienen vacío.
  - Dua, Contenedor y Factura van vacíos, como en QA.
- **Número de pedido:**
  - Cofersa `TMS0000001-N` y EPA `9900000001`.
  - Siguen después del último que ya existe en QA con ese formato, así que dos cargas no chocan.
- **Clientes:**
  - Cofersa: clientes `DISP` en QA que existen en Aurora con punto de entrega con coordenadas. Primero los que ya tienen pedidos en QA.
  - EPA: sus tiendas que ya tienen pedidos en QA, con el mismo peso. Hoy quedan fuera la 008 Cartago, que está `BLOQ`, y la 001 CD, que no tiene coordenadas en Aurora.
- **Artículos:**
  - Todos con stock en el almacén `0001` y sin series, lote ni peso variable. Por eso la hoja `SERIES` queda solo con el encabezado.
  - Cofersa: solo artículos con precio en pedidos de QA; el precio es la mediana de esos pedidos.
  - EPA: van sin precio, como en QA.
- **Cantidades y líneas:** imitan los pedidos reales de cada compañía, con máximo 20 líneas en Cofersa y 30 en EPA. Ningún artículo pasa del 30 % de su stock disponible.

## Cómo lo importa eFlow

La pantalla de carga de expediciones arma un XML con el Excel y llama `SPR_EXPEDICION_IMPORT_EXCEL` con el almacén
elegido en pantalla. El procedimiento valida, en orden, que la compañía exista para ese almacén (`ALMACENCOMPANIA`),
que la sucursal exista para la compañía (`SUCURSAL`) y que el cliente exista para la compañía (`CLIENTES`). Por eso el
archivo debe guardar los textos como cadenas compartidas y las fechas como texto (ver "Errores comunes").

## Lo que lee y lo que no toca

Solo lee. Lo único que escribe es el Excel de salida (y el TSV si se pide).

- `EFLOW_OLO_QA_SAP`: `CLIENTES`, `ARTICULOSGESTION`, `VW_INV_ALMACEN_DISPONIBLE` y `EXPEDICIONESCABECERA`. Solo
  `SELECT`, con `READ UNCOMMITTED` para no bloquear a eFlow.
- API de ePRAC QA: solo `GET ObtenerExpediciones`, con `EFLOW_API_WRITE=off`.
- Aurora `tms_olo`: solo lectura de clientes y puntos de entrega.

Protecciones: se niega a conectar a una base cuyo nombre no tenga "QA" y al servidor de eFlow de producción
(`EFLOW_CR_HOST` del `.env`). Tampoco sobrescribe la plantilla ni acepta como plantilla un archivo ya generado.

## La plantilla

No se versiona. El archivo original trae un vínculo externo a otro libro de Excel, con 238 KB de datos en caché, y
nombres de personas en sus propiedades. Guárdala aparte y pásala con `--plantilla`. Si se perdió, sirve cualquier
boleta de expediciones de eFlow que tenga las hojas `S.O.` (cabecera en `P3:P18`, líneas en las filas 20 a 94) y
`SERIES`.

## Errores comunes

| Mensaje | Qué hacer |
|---|---|
| `faltan EFLOW_QA_SQL_USER / EFLOW_QA_SQL_PASSWORD` | Agregarlas al `.env` |
| `no se pudo conectar a …  ¿VPN activa?` | Conectar la VPN |
| `no se pudo leer Aurora … Abre el túnel` | Abrir el túnel o usar `--sin-aurora` |
| `la plantilla debe tener solo las hojas 'S.O.' y 'SERIES'` | Se pasó un archivo ya generado: usar la plantilla limpia |
| `--reparto necesita 4 números que sumen …` | Ajustar `--reparto` a Cofersa + EPA |
| eFlow: `No se puede almacenar <46370> en la columna FECHAEXPEDICION. El tipo esperado es DateTime` | El importador lee la celda como texto: una fecha de Excel le llega como su número de serie. El script ya escribe las fechas como texto ISO (`yyyy-MM-dd HH:mm:ss`). Si un archivo viejo da este error, hay que regenerarlo |
| eFlow: `La compañía no existe para el almacen seleccionado` | El importador no lee las cadenas "en línea" que escribe openpyxl: la compañía (y todo el texto) le llega vacía y `SPR_EXPEDICION_IMPORT_EXCEL` no la encuentra en `ALMACENCOMPANIA`. El script ya convierte los textos a cadenas compartidas, como la plantilla original. Si un archivo viejo da este error, hay que regenerarlo (o abrirlo y guardarlo en Excel) |
| eFlow: `No se puede insertar el valor NULL en la columna 'IDEXPEDICIONLINEA'` | El número de línea es la columna A. La plantilla lo calcula con fórmulas (`=+A20+1`) y openpyxl las guarda sin el resultado, que es lo que lee eFlow: desde la línea 2 llegaba vacío. El script ya escribe la columna A, el total (`Q95`) y la fecha del encabezado (`C18`) como valores fijos, y la verificación falla si queda alguna fórmula. Si un archivo viejo da este error, hay que regenerarlo (o abrirlo y guardarlo en Excel, que recalcula) |
| `AVISO: D+n cae domingo` | Cofersa casi no entrega en domingo: considerar otra fecha de carga |

## Datos de QA a tener en cuenta (2026-12-11)

- `ARTICULOSPROVEEDOR` está vacía para 0109 y 0029, y casi ningún artículo trae `IDPROVEEDOR`. La boleta tampoco tiene
  campo de proveedor, así que no se usa.
- EPA tiene 8.990 clientes `DISP`, pero sus pedidos `EXPERP` reales van a las tiendas (001–008). Por eso se usan solo
  las tiendas.
