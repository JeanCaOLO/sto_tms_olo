"""Configuración de conexiones.

En AWS cada valor sale de Secrets Manager (la Lambda solo recibe el NOMBRE del
secreto por env var). Si la env var del secreto no está, se cae a las mismas
variables de `.env.local` que usaba `server/` — así se puede correr local.
"""

import os

from .secrets import secret_json

DEFAULT_PG_PORT = 5432

def db_config() -> dict:
    """Secreto con el formato estándar de RDS: host, port, username, password, dbname."""
    name = os.environ.get("TMS_DB_SECRET_NAME")
    if name:
        return secret_json(name)
    return {
        "host": os.environ.get("TMS_DB_HOST", "localhost"),
        "port": os.environ.get("TMS_DB_PORT", DEFAULT_PG_PORT),
        "username": os.environ.get("TMS_DB_USER"),
        "password": os.environ.get("TMS_DB_PASSWORD"),
        "dbname": os.environ.get("TMS_DB_NAME", "tms_olo"),
    }


def jwt_secret() -> str:
    name = os.environ.get("JWT_SECRET_NAME")
    value = secret_json(name)["jwt_secret"] if name else os.environ.get("JWT_SECRET")
    if not value:
        raise RuntimeError("Falta el secreto JWT (JWT_SECRET_NAME o JWT_SECRET)")
    return value
