"""Recuperación puntual: conserva la BD parcial y crea otra vacía en el mismo destino verificado."""
import json
from qa_env import DATABASE, HERE, MANIFEST, NAME, docker, identity

actual = identity()
previous = json.loads(MANIFEST.read_text('utf-8'))
assert previous['status'] == 'created' and previous.get('error'), 'Solo fallo inicial documentado'
assert DATABASE == 'qa_r02_v2'
assert docker('exec', NAME, 'psql', '-U', 'qa', '-d', 'qa_r02', '-Atc',
              "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename='tbl_organizations'") in ('0', '1')
assert docker('exec', NAME, 'psql', '-U', 'qa', '-d', 'postgres', '-Atc',
              "SELECT count(*) FROM pg_database WHERE datname='qa_r02_v2'") == '0'
docker('exec', NAME, 'pg_isready', '-h', '127.0.0.1', '-U', 'qa')
(HERE / 'environment-initialization-failed.json').write_text(json.dumps(previous, indent=2), 'utf-8')
docker('exec', NAME, 'createdb', '-U', 'qa', '-T', 'template0', DATABASE)
docker('exec', NAME, 'psql', '-U', 'qa', '-d', DATABASE, '-v', 'ON_ERROR_STOP=1', '-f', '/tmp/qa-schema.sql')
assert docker('exec', NAME, 'psql', '-U', 'qa', '-d', DATABASE, '-Atc', 'SELECT count(*) FROM tbl_organizations') == '0'
previous.update(database=DATABASE, status='schema_loaded', preserved_partial_database='qa_r02')
previous.pop('error')
MANIFEST.write_text(json.dumps(previous, indent=2), 'utf-8')
print(json.dumps(previous))
