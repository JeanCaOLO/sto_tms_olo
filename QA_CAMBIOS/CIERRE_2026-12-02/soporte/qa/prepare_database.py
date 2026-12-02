"""Crea solo un contenedor NUEVO. Rechaza existentes; sin resume, DROP ni limpieza."""
import hashlib
import json
import secrets
import time

from qa_env import PRIVATE_ACCESS, DATABASE, HERE, MANIFEST, NAME, OWNER, PORT, docker

assert not MANIFEST.exists(), 'Existe manifiesto: conservar; no repetir preparación'
existing = docker('ps', '-a', '--filter', 'name=^/' + NAME + '$', '--format', '{{.ID}}')
assert not existing, 'Contenedor existente: no se modifica ni se retira'
schema = HERE / 'schema.sql'
source = schema.read_text('utf-8')
assert '\nCOPY ' not in source and '\nINSERT INTO ' not in source, 'Solo esquema sin datos'
container_id = docker('run', '-d', '--name', NAME, '--label', 'qa.owner=' + OWNER,
                      '--label', 'qa.scope=isolated-r02', '-p', f'127.0.0.1:{PORT}:5432',
                      '-e', 'POSTGRES_USER=qa', '-e', 'POSTGRES_PASSWORD=' + secrets.token_urlsafe(32),
                      'postgis/postgis:17-3.5')
report = dict(container_id=container_id, container=NAME, owner=OWNER, database=DATABASE,
              port=PORT, schema_sha256=hashlib.sha256(schema.read_bytes()).hexdigest(), status='created')
MANIFEST.write_text(json.dumps(report, indent=2), 'utf-8')
try:
    for _ in range(30):
        try:
            # initdb usa un servidor temporal solo por socket; esperar el TCP definitivo.
            docker('exec', NAME, 'pg_isready', '-h', '127.0.0.1', '-U', 'qa')
            break
        except RuntimeError:
            time.sleep(.5)
    else:
        raise RuntimeError('PostgreSQL no quedó listo')
    docker('exec', NAME, 'createdb', '-U', 'qa', '-T', 'template0', DATABASE)
    docker('cp', str(schema), NAME + ':/tmp/qa-schema.sql')
    docker('exec', NAME, 'psql', '-U', 'qa', '-d', DATABASE, '-v', 'ON_ERROR_STOP=1', '-f', '/tmp/qa-schema.sql')
    count = docker('exec', NAME, 'psql', '-U', 'qa', '-d', DATABASE, '-Atc',
                   "SELECT count(*) FROM tbl_organizations")
    assert count == '0', 'La BD nueva debe empezar vacía'
    report['status'] = 'schema_loaded'
except Exception as error:
    report['error'] = str(error)
    raise
finally:
    MANIFEST.write_text(json.dumps(report, indent=2), 'utf-8')
    print(json.dumps(report))
