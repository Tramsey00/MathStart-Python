"""Interactive first installation for a new Windows host-dev checkout."""
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / '.venv/Scripts/python.exe'


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def local(action, *args):
    run(PYTHON, 'scripts/team_local.py', action, *args)


def confirm(plan):
    return input(f'Review var/local/team/{plan}.json, then enter its full SHA256: ').strip()


def main():
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 12):
        sys.exit('Use Windows with Python 3.12.')
    if (ROOT / 'var/local/team/installation.json').exists():
        sys.exit('Existing installation. Use dev:host or resume per docs/local-development-host.md.')
    if not (ROOT / 'var/private/practice-5-10/full-skills.json').is_file():
        sys.exit('Extract the team bank archive into the checkout first.')
    run(sys.executable, '-m', 'venv', '.venv')
    run(PYTHON, '-m', 'pip', 'install', '--no-deps', '-r', 'requirements.lock')
    run(PYTHON, '-c', 'from scripts.team_local import team_bank; team_bank()')
    run('npm.cmd', '--prefix', 'frontend', 'ci', '--no-audit', '--no-fund')
    local('init')
    local('schema-preview')
    local('schema-apply', '--reviewed-plan-sha256', confirm('schema'))
    local('content')
    local('publish', '--reviewed-plan-sha256', confirm('publication'))
    local('practice')
    print('Ready. Run npm.cmd --prefix frontend run dev:host')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
