"""Linux user-service setup and ordered supervision; never initializes databases."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / '.linux-server'
CONFIG = STATE / 'config.json'
SERVICE = 'opentt.service'


def districts(path):
    names = [line.strip() for line in path.read_text(encoding='utf-8-sig').splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    if not names or len(names) > 599 or len(set(names)) != len(names):
        raise ValueError('districts.txt needs 1-599 unique district names.')
    if any(any(ord(c) < 32 for c in name) for name in names):
        raise ValueError('District names must not contain control characters.')
    return names


def unit_quote(value, exec_arg=False):
    value = str(value)
    if '\n' in value or '\r' in value:
        raise ValueError('Paths must not contain newlines.')
    if exec_arg:
        value = value.replace('$', '$$')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%') + '"'


def unit_workdir(value):
    # WorkingDirectory= is a single path, not an ExecStart argument. systemd
    # treats surrounding quotes here as part of the path and rejects it.
    value = str(value)
    if '\n' in value or '\r' in value:
        raise ValueError('Paths must not contain newlines.')
    return value.replace('%', '%%')


def service_text(python, root):
    return '''# Managed by OpenToontown setup: {root}
[Unit]
Description=OpenToontown server (Astron, UberDOG and districts)

[Service]
Type=notify
NotifyAccess=main
WorkingDirectory={cwd}
ExecStart={python} {controller} _serve
Environment=PYTHONUNBUFFERED=1
KillMode=mixed
TimeoutStartSec=15min
TimeoutStopSec=120
Restart=no
UMask=0077
StandardOutput=journal
StandardError=journal
'''.format(root=root, cwd=unit_workdir(root), python=unit_quote(python, exec_arg=True),
           controller=unit_quote(root / 'linux' / 'server_control.py', exec_arg=True))


def preflight(config):
    python = config['python']
    astron = Path(config['astron'])
    if not astron.is_file() or not os.access(str(astron), os.X_OK):
        raise ValueError('Astron is missing or not executable: %s' % astron)
    for relative in ('etc/otp.dc', 'etc/toon.dc', 'etc/Configrc.prc',
                     'astron/config/astrond.yml', 'resources',
                     'resources/phase_3/models/fonts/ImpressBT.ttf',
                     'astron/databases/astrondb', 'astron/databases/accounts.json'):
        if not (ROOT / relative).exists():
            raise ValueError('Missing %s. Copy the complete server and existing data first.' % relative)
    districts(ROOT / 'config' / 'districts.txt')
    subprocess.run([python, '-c',
        'import panda3d.core, panda3d.direct, panda3d.ode, panda3d.otp, panda3d.toontown, pytz; '
        'from panda3d.toontown import DNAStorage, loadDNAFile; '
        'from direct.distributed.AstronInternalRepository import AstronInternalRepository; '
        'from panda3d.direct import DCFile; '
        'from panda3d.core import Filename; '
        'dc = DCFile(); '
        'assert dc.read(Filename("etc/otp.dc")), "otp.dc failed to parse"; '
        'assert dc.read(Filename("etc/toon.dc")), "toon.dc failed to parse"; '
        'print("Custom Panda3D imports and DC parsing OK; DC hash:", dc.getHash())'],
        check=True, cwd=str(ROOT))


def install(python, astron):
    # Preserve the venv executable path; resolving its symlink would lose the venv.
    config = {'python': os.path.abspath(python), 'astron': os.path.abspath(astron)}
    preflight(config)
    unit_dir = Path.home() / '.config' / 'systemd' / 'user'
    unit = unit_dir / SERVICE
    marker = '# Managed by OpenToontown setup: %s\n' % ROOT
    if unit.exists() and not unit.read_text().startswith(marker):
        raise ValueError('An opentt.service for another installation already exists: %s' % unit)
    STATE.mkdir(exist_ok=True)
    # Atomic replacement makes a failed write leave the previous config intact.
    temporary = STATE / 'config.json.new'
    temporary.write_text(json.dumps(config, indent=2) + '\n')
    os.replace(str(temporary), str(CONFIG))
    unit_dir.mkdir(parents=True, exist_ok=True)
    temporary = unit_dir / (SERVICE + '.new')
    temporary.write_text(service_text(config['python'], ROOT))
    os.replace(str(temporary), str(unit))
    (ROOT / 'astron' / 'linux').mkdir(exist_ok=True)
    (ROOT / 'astron' / 'logs').mkdir(exist_ok=True)


def notify(message):
    address = os.environ.get('NOTIFY_SOCKET')
    if address:
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode('utf-8'), address)


class Child:
    def __init__(self, name, command, cwd, marker=None):
        self.name = name
        self.marker = marker
        self.ready = threading.Event()
        self.process = subprocess.Popen(command, cwd=str(cwd), stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True,
                                        encoding='utf-8', errors='replace', bufsize=1)
        self.reader = threading.Thread(target=self.read_output, daemon=True)
        self.reader.start()

    def read_output(self):
        for line in self.process.stdout:
            print('[%s] %s' % (self.name, line.rstrip()), flush=True)
            if self.marker and self.marker in line:
                self.ready.set()


class Supervisor:
    def __init__(self):
        self.children = []
        self.stopping = threading.Event()

    def check(self):
        if self.stopping.is_set():
            raise InterruptedError('Stop requested')
        for child in self.children:
            code = child.process.poll()
            if code is not None:
                raise RuntimeError('%s exited (%s). See ./run logs.' % (child.name, code))

    def wait_ready(self, predicate, description, timeout=300):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.check()
            if predicate():
                return
            self.stopping.wait(0.2)
        raise RuntimeError('Timed out waiting for %s. See ./run logs.' % description)

    def launch(self, name, command, cwd, marker=None):
        child = Child(name, command, cwd, marker)
        self.children.append(child)
        return child

    def shutdown(self):
        # Stop all AI districts first, then UD, then Astron. Keep persistence online
        # while the Python processes stop. systemd owns and reaps the entire cgroup.
        groups = [self.children[2:], self.children[1:2], self.children[:1]]
        for group in groups:
            for child in group:
                if child.process.poll() is None:
                    try:
                        child.process.send_signal(signal.SIGINT)
                    except ProcessLookupError:
                        pass
            deadline = time.monotonic() + 20
            for child in group:
                try:
                    child.process.wait(timeout=max(0.01, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    print('%s did not stop within 20s; terminating it.' % child.name, flush=True)
                    child.process.kill()
                    child.process.wait()


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.2):
            return True
    except OSError:
        return False


def serve(config):
    import fcntl
    with (STATE / 'server.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('This server is already running.')
        preflight(config)
        if port_open(7199) or port_open(7198):
            raise RuntimeError('Port 7199 or 7198 is already in use. Stop the other server first.')
        supervisor = Supervisor()
        signal.signal(signal.SIGTERM, lambda *args: supervisor.stopping.set())
        signal.signal(signal.SIGINT, lambda *args: supervisor.stopping.set())
        common = ['--max-channels', '999999', '--stateserver', '4002',
                  '--messagedirector-ip', '127.0.0.1:7199',
                  '--eventlogger-ip', '127.0.0.1:7197']
        try:
            supervisor.launch('Astron', [config['astron'], '--loglevel', 'info',
                              '../config/astrond.yml'], ROOT / 'astron' / 'linux')
            supervisor.wait_ready(lambda: port_open(7199) and port_open(7198), 'Astron', 60)
            ud = supervisor.launch('UberDOG', [config['python'], '-u', '-m',
                'toontown.uberdog.UDStart', '--base-channel', '1000000'] + common,
                ROOT, 'UberDOG server is ready.')
            supervisor.wait_ready(ud.ready.is_set, 'UberDOG')
            ais = []
            for index, name in enumerate(districts(ROOT / 'config' / 'districts.txt')):
                ais.append(supervisor.launch(name, [config['python'], '-u', '-m',
                    'toontown.ai.AIStart', '--base-channel', str(401000000 + index * 1000000),
                    '--district-name', name] + common, ROOT, 'ToontownAIRepository: Done.'))
            supervisor.wait_ready(lambda: all(ai.ready.is_set() for ai in ais), 'districts', 480)
            notify('READY=1\nSTATUS=Running %s districts' % len(ais))
            print('All server processes report ready.', flush=True)
            while not supervisor.stopping.wait(1):
                supervisor.check()
        except InterruptedError:
            pass
        finally:
            notify('STOPPING=1')
            supervisor.shutdown()


def main(args):
    if not sys.platform.startswith('linux'):
        raise ValueError('Run these commands on the Linux server.')
    if not args or args[0] not in ('install', '_serve', 'start', 'stop', 'status', 'logs'):
        raise ValueError('Use ./run, ./stop, ./run status or ./run logs.')
    action = args[0]
    if action == 'install':
        if len(args) != 3:
            raise ValueError('Use bash setup-linux.sh to install.')
        install(args[1], args[2])
        return 0
    if not CONFIG.exists():
        raise ValueError('First run: bash setup-linux.sh')
    if action == '_serve':
        serve(json.loads(CONFIG.read_text()))
        return 0
    if action == 'logs':
        return subprocess.call(['journalctl', '--user', '-u', SERVICE, '-n', '80', '-f'])
    if action == 'status':
        return subprocess.call(['systemctl', '--user', 'status', SERVICE, '--no-pager'])
    result = subprocess.call(['systemctl', '--user', action, SERVICE])
    if result:
        print('Command failed. Inspect ./run logs.', file=sys.stderr)
        return result
    if action == 'start':
        if subprocess.call(['systemctl', '--user', 'is-active', '--quiet', SERVICE]):
            print('Server exited during startup. Inspect ./run logs.', file=sys.stderr)
            return 1
        print('Server is running. It will continue after you log out. Stop with ./stop.')
    else:
        print('Server stopped.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print('ERROR: %s' % error, file=sys.stderr)
        sys.exit(1)
