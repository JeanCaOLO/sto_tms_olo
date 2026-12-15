// Opciones `ssl` de node-postgres para Aurora: valida el certificado contra el bundle CA de RDS
// (certs/rds-global-bundle.pem, o la ruta en TMS_DB_SSL_CA). Por el túnel SSM el host es localhost
// y no coincide con el certificado: ahí se valida la cadena pero no el nombre.
import fs from 'node:fs';

const BUNDLE = new URL('../../certs/rds-global-bundle.pem', import.meta.url);

export function auroraSsl(host) {
  const local = !host || host === 'localhost' || host === '127.0.0.1';
  return {
    ca: fs.readFileSync(process.env.TMS_DB_SSL_CA || BUNDLE, 'utf8'),
    rejectUnauthorized: true,
    ...(local ? { checkServerIdentity: () => undefined } : {}),
  };
}
