import express from "express";
import { tmsRouter } from "./tms-routes.mjs";
import { tmsContextRouter } from "./tms-context-routes.mjs";
import { loadSchema } from "./tms-schema.mjs";

const app = express();
const PORT = Number(process.env.EFLOW_API_PORT) || 4000;
// Solo loopback por defecto: el proxy de Vite (dev) llega por localhost y no hace falta exponer el
// API a la red. EFLOW_API_HOST=0.0.0.0 en .env.local si otro equipo debe alcanzarlo.
const HOST = process.env.EFLOW_API_HOST || "127.0.0.1";

app.use("/api", tmsRouter);
app.use("/api", express.json({ limit: "1mb" }), tmsContextRouter);

// eFlow ya no se lee por SQL (solo por el API de ePRAC). Viajes y catálogos de eFlow los sirve
// el stack eflow (backend/eflow, datos empaquetados); en local, backend/local/serve.py.
app.get("/api/health", (_req, res) => res.json({ ok: true }));

loadSchema()
  .then(() => {
    app.listen(PORT, HOST, () => {
      console.log(`TMS API on http://${HOST}:${PORT}`);
    });
  })
  .catch((err) => {
    console.error("No se pudo cargar el esquema de tms_olo:", err.message);
    process.exit(1);
  });
