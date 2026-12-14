"""Offline controller checks: no game server, databases, sudo or systemd writes."""
import importlib.util
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('server_control', ROOT / 'linux/server_control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class ControllerTests(unittest.TestCase):
    def test_windows_district_list(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'districts.txt'
            path.write_bytes(b'\xef\xbb\xbf# districts\r\n\r\nBlinky Bluffs\r\nNutty River\r\n')
            self.assertEqual(control.districts(path), ['Blinky Bluffs', 'Nutty River'])

    def test_invalid_district_lists(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'districts.txt'
            for text in ('# none', 'A\nA', 'A\tB', '\n'.join(map(str, range(600)))):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    control.districts(path)

    def test_service_paths_are_quoted_and_percent_escaped(self):
        root = PurePosixPath('/srv/Toontown 100%')
        text = control.service_text('/srv/my venv/bin/python', root)
        self.assertIn('WorkingDirectory=/srv/Toontown 100%%', text)
        self.assertNotIn('WorkingDirectory="', text)
        self.assertIn('ExecStart="/srv/my venv/bin/python"', text)
        self.assertIn('Type=notify', text)
        self.assertIn('KillMode=mixed', text)
        self.assertNotIn('WantedBy=', text)  # Manual start, not automatic at boot.
        self.assertEqual(control.unit_quote('/srv/$USER/bin/python', exec_arg=True),
                         '"/srv/$$USER/bin/python"')
        with self.assertRaises(ValueError):
            control.unit_quote('path\nExecStart=bad')

    def test_wait_reports_process_failure(self):
        supervisor = control.Supervisor()
        supervisor.children = [Mock(name='child')]
        supervisor.children[0].name = 'UberDOG'
        supervisor.children[0].process.poll.return_value = 7
        with self.assertRaisesRegex(RuntimeError, 'UberDOG exited'):
            supervisor.wait_ready(lambda: True, 'test', timeout=1)

    def test_wait_timeout(self):
        with self.assertRaisesRegex(RuntimeError, 'Timed out'):
            control.Supervisor().wait_ready(lambda: False, 'test', timeout=0)

    def test_stop_interrupts_startup(self):
        supervisor = control.Supervisor()
        supervisor.stopping.set()
        with self.assertRaises(InterruptedError):
            supervisor.wait_ready(lambda: False, 'test', timeout=1)

    def test_shutdown_order_and_timeout(self):
        supervisor = control.Supervisor()
        calls = []
        for name in ('Astron', 'UberDOG', 'AI1', 'AI2'):
            process = Mock()
            process.poll.return_value = None
            process.send_signal.side_effect = lambda sig, n=name: calls.append(n)
            child = Mock(process=process)
            child.name = name
            supervisor.children.append(child)
        supervisor.children[2].process.wait.side_effect = [subprocess.TimeoutExpired('AI1', 20), 0]
        supervisor.shutdown()
        self.assertEqual(calls, ['AI1', 'AI2', 'UberDOG', 'Astron'])
        supervisor.children[2].process.kill.assert_called_once()
        supervisor.children[0].process.kill.assert_not_called()

    def test_real_child_ready_output_and_exit_detection(self):
        supervisor = control.Supervisor()
        child = supervisor.launch('test', [sys.executable, '-u', '-c',
            'import time; print("READY"); time.sleep(1)'], ROOT, 'READY')
        try:
            supervisor.wait_ready(child.ready.is_set, 'test', timeout=5)
            child.process.wait(timeout=5)
            child.reader.join(timeout=5)
            with self.assertRaisesRegex(RuntimeError, 'exited'):
                supervisor.check()
        finally:
            if child.process.poll() is None:
                child.process.kill()
                child.process.wait()
            child.process.stdout.close()

    def test_start_failure_is_not_reported_as_success(self):
        with patch.object(control.sys, 'platform', 'linux'), \
                patch.object(control, 'CONFIG', Mock(exists=lambda: True)), \
                patch.object(control.subprocess, 'call', return_value=1):
            self.assertEqual(control.main(['start']), 1)

    def test_stop_uses_service_identity_not_process_name(self):
        with patch.object(control.sys, 'platform', 'linux'), \
                patch.object(control, 'CONFIG', Mock(exists=lambda: True)), \
                patch.object(control.subprocess, 'call', return_value=0) as call:
            self.assertEqual(control.main(['stop']), 0)
            call.assert_called_once_with(['systemctl', '--user', 'stop', 'opentt.service'])

    def test_install_refuses_another_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            unit = home / '.config/systemd/user/opentt.service'
            unit.parent.mkdir(parents=True)
            unit.write_text('An existing service\n')
            with patch.object(control, 'preflight'), patch.object(control.Path, 'home', return_value=home):
                with self.assertRaisesRegex(ValueError, 'another installation'):
                    control.install('/venv/bin/python', '/bin/astrond')
            self.assertEqual(unit.read_text(), 'An existing service\n')

    def test_install_preserves_venv_path_and_existing_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state = root / '.linux-server'
            (root / 'astron/databases').mkdir(parents=True)
            data = root / 'astron/databases/accounts.json'
            data.write_text('{"keep": 123}')
            python = str(root / 'venv/bin/python')
            with patch.object(control, 'preflight'), \
                    patch.object(control, 'ROOT', root), \
                    patch.object(control, 'STATE', state), \
                    patch.object(control, 'CONFIG', state / 'config.json'), \
                    patch.object(control.Path, 'home', return_value=root):
                control.install(python, str(root / 'astrond'))
                control.install(python, str(root / 'astrond'))
                config = control.json.loads((state / 'config.json').read_text())
                self.assertEqual(config['python'], python)
                self.assertEqual(data.read_text(), '{"keep": 123}')


if __name__ == '__main__':
    unittest.main(verbosity=2)
