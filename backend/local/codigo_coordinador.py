"""Pone (o cambia) el código de 4 dígitos de un coordinador de Planificación (sql/82).

    python backend/local/codigo_coordinador.py <correo> <codigo>

Con el código, ese usuario puede asignar camión a mano a un viaje (reunión 2026-12-17).
Requiere el túnel a Aurora. El código no se imprime ni se guarda en claro.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend/common-services/layers/tms_common"), str(ROOT / "backend/planning/src")]
sys.path.insert(0, str(ROOT / "scripts"))

import prueba_flujo_oms  # noqa: E402  (carga .env.local)

prueba_flujo_oms._cargar_env()
import asignar_camion  # noqa: E402
from tms_common import pg  # noqa: E402


def main() -> None:
    if len(sys.argv) != 3 or not asignar_camion.CODIGO.match(sys.argv[2]):
        sys.exit("uso: codigo_coordinador.py <correo> <codigo de 4 digitos>")
    correo, codigo = sys.argv[1], sys.argv[2]
    filas = pg.query("SELECT id FROM tbl_app_users WHERE lower(email) = lower(%s)", [correo])
    if not filas:
        sys.exit(f"No existe el usuario {correo}")
    pg.query("""INSERT INTO tbl_planif_coordinadores (app_user_id, codigo_hash) VALUES (%s, %s)
                ON CONFLICT (app_user_id) DO UPDATE SET codigo_hash = EXCLUDED.codigo_hash, fallos = 0,
                  bloqueado_hasta = NULL, updated_at = now()""", [filas[0]["id"], asignar_camion.hash_codigo(codigo)])
    print(f"Código de coordinador listo para {correo}")


if __name__ == "__main__":
    main()
