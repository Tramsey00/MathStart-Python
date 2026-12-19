"""Serve all published pages through one configured FastAPI origin; no startup seeding."""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from scripts.team_local import PRIVATE, STATE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, default=PRIVATE if STATE.is_file() else ROOT / 'var/local/lesson-preview/private-env.json')
    parser.add_argument('--port', type=int, help='Internal loopback port; public origin stays unchanged')
    parser.add_argument('--host-dev-profile-reset', metavar='INSTANCE', help=argparse.SUPPRESS)
    args = parser.parse_args()
    values = json.loads(args.env_file.read_text(encoding='utf-8'))
    if not isinstance(values, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in values.items()):
        parser.error('Expected private string environment mapping')
    origin = urlsplit(values.get('MATHSTART_PUBLIC_ORIGIN', ''))
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1' or not origin.port:
        parser.error('Explicit loopback HTTP origin and port required')
    port = args.port if args.port is not None else origin.port
    if not 1 <= port <= 65535:
        parser.error('Invalid loopback port')
    install = None
    if args.host_dev_profile_reset:
        from scripts.host_dev_profile_reset import ORIGIN, install
        from scripts.team_local import installation, local_database_url
        manifest_path = ROOT / 'var/local/dev/processes.json'
        supervisor = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
        if (args.env_file.resolve() != PRIVATE.resolve() or args.port is None or port == origin.port
                or values['MATHSTART_PUBLIC_ORIGIN'] != ORIGIN
                or supervisor.get('owner') != str(ROOT) or supervisor.get('origin') != ORIGIN
                or supervisor.get('instance') != args.host_dev_profile_reset
                or values.get('MATHSTART_DATABASE_URL') != local_database_url(installation(), 'runtime')):
            parser.error('Profile reset requires the checkout-owned host-dev runtime')
    os.environ.update(values)
    os.chdir(ROOT)
    if sys.platform == 'win32' and port == 8132 and args.env_file.resolve() == PRIVATE.resolve():
        from scripts.llm_debug import install_host
        install_host(values)
    import uvicorn
    from backend.content.public_runtime import application
    uvicorn.run(application(install_local_identity_routes=install), host='127.0.0.1', port=port, access_log=False, proxy_headers=False)


if __name__ == '__main__':
    main()
