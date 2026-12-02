"""Entorno QA exclusivo. Nunca lee .env ni acepta un destino remoto."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TMS = HERE.parents[1]
SOURCE = TMS / '.test/cierre-20261202'
NAME = 'qa-cierre-20261202'
DATABASE = 'qa_cierre'
PORT = 15437
OWNER = 'cierre-20261202'
MANIFEST = HERE / 'environment.json'


def docker(*args, input=None):
    result = subprocess.run(['docker', *args], input=input, capture_output=True, text=True, timeout=55)
    if result.returncode:
        raise RuntimeError(result.stderr[:1800])
    return result.stdout.strip()


def identity():
    expected = json.loads(MANIFEST.read_text('utf-8'))
    actual = json.loads(docker('inspect', NAME))[0]
    assert actual['Id'] == expected['container_id'], 'Contenedor distinto al manifiesto'
    assert actual['Config']['Labels']['qa.owner'] == OWNER
    assert actual['HostConfig']['PortBindings']['5432/tcp'] == [{'HostIp': '127.0.0.1', 'HostPort': str(PORT)}]
    return actual


def connect():
    actual = identity()
    values = dict(item.split('=', 1) for item in actual['Config']['Env'] if '=' in item)
    for key in list(os.environ):
        if key.startswith(('TMS_DB_', 'DB_', 'JWT_', 'AWS_')) or key in ('EVIDENCE_BUCKET', 'MOBILE_EVIDENCE_BUCKET', 'TRACKING_BUCKET'):
            os.environ.pop(key, None)
    os.environ.update(JWT_SECRET=values['POSTGRES_PASSWORD'], TMS_RETURNS_GATE='on',
                      EVIDENCE_BUCKET='', MOBILE_EVIDENCE_BUCKET='', TRACKING_BUCKET='local-qa')
    for prefix in ('TMS_DB_', 'DB_'):
        for key, value in dict(HOST='127.0.0.1', PORT=str(PORT), USER='qa', PASSWORD=values['POSTGRES_PASSWORD'], NAME=DATABASE).items():
            os.environ[prefix + key] = value
    sys.path[:0] = [str(TMS / 'backend/.venv/Lib/site-packages'),
                   str(SOURCE / 'backend/common-services/layers/tms_common'),
                   *[str(SOURCE / 'backend' / stack / 'src') for stack in ('admin', 'planning', 'tarifas', 'mobile')]]
    import pg8000.dbapi
    from tms_common import pg
    from mobile_api import db

    def local_connect(*_args, **_kwargs):
        connection = pg8000.dbapi.connect(host='127.0.0.1', port=PORT, user='qa',
                                        password=values['POSTGRES_PASSWORD'], database=DATABASE, ssl_context=False, timeout=15)
        connection.autocommit = True
        return connection

    connection = local_connect()
    pg._connection = db._connection = connection
    pg.connect = db.connect = local_connect
    found = pg.query('SELECT current_database() AS db, inet_server_port() AS port')[0]
    assert found == {'db': DATABASE, 'port': 5432}, found
    return pg

PRIVATE_ACCESS = TMS.parent / '.test/cierre-20261202/qa-access.local.json'
