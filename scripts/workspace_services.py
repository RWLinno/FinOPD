"""Supervise only this checkout's API, daily refresh and optional outbound bridge."""
import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    runtime = Path(os.environ.get('FINOPD_STATE_DIR', 'runtime'))
    runtime.mkdir(parents=True, exist_ok=True)
    lock = (runtime / 'services.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lock.write(str(os.getpid())); lock.flush()
    commands = {
        'api': [sys.executable, '-m', 'uvicorn', 'finopd_studio.app:get_app',
                '--factory', '--host', '127.0.0.1', '--port', '8765', '--no-access-log'],
        'daily': [sys.executable, '-u', 'scripts/quant_daily_worker.py'],
    }
    if os.environ.get('FINOPD_SITE_URL') and os.environ.get('FINOPD_SITE_CREDENTIALS'):
        commands['site'] = [sys.executable, '-u', 'scripts/site_engine_worker.py']
        commands['market_site'] = [sys.executable, '-u', '-m', 'scripts.market_cloud_worker']
    if os.environ.get('FINOPD_POLICY_SSH_HOST'):
        commands['policy_forward'] = [
            'ssh', '-N', '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes',
            '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
            '-L', '127.0.0.1:18768:127.0.0.1:8768',
            os.environ['FINOPD_POLICY_SSH_HOST'],
        ]
    running = {}; stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    try:
        while not stopping:
            for name, command in commands.items():
                previous = running.get(name)
                if previous is None or previous.poll() is not None:
                    with (runtime / (name + '.log')).open('ab') as log:
                        running[name] = subprocess.Popen(command, stdout=log, stderr=log,
                                                         start_new_session=True)
                    print(json.dumps({'service': name, 'pid': running[name].pid}), flush=True)
            (runtime / 'services.json').write_text(json.dumps({
                'supervisor': os.getpid(), 'children': {k: v.pid for k, v in running.items()}
            }))
            time.sleep(5)
    finally:
        for child in running.values():
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in running.values():
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == '__main__':
    main()
