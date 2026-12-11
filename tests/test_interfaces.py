import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from keystill import dispatch
from keystill.http import listener
from keystill.vault import Vault
from support import sample


class TestInterfaces(unittest.TestCase):
    def test_cli_export_and_new_process_load_through_stdin(self):
        project = Path(__file__).resolve().parents[1]
        env = {**os.environ, 'PYTHONPATH': str(project / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'}
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'original'
            target = Path(directory) / 'reader'
            sample(vault=Vault(source), mode='portable')

            def run(vault, *args, payload=None):
                command = [sys.executable, '-m', 'keystill', '--vault', str(vault), *args]
                return subprocess.run(command, input=payload, cwd=project, env=env, text=True,
                                      capture_output=True, check=True).stdout

            package = run(source, 'export', 'objects')
            receipt = json.loads(run(target, 'load-package', 'objects', '-', payload=package))
            self.assertEqual(receipt['seal'], json.loads(package)['seal'])
            score = json.loads(run(target, 'score', 'objects', '[1]'))
            self.assertEqual(score['score'], '1/1')
            self.assertFalse((target / 'pools').exists())

    def test_http_installs_scores_and_handles_scoped_notices(self):
        with TemporaryDirectory() as directory:
            publisher, recipient = Vault(Path(directory) / 'producer'), Vault(Path(directory) / 'reader')
            sample(vault=publisher, mode='portable')
            packet = dispatch.export(publisher, 'objects')
            with listener(recipient, '127.0.0.1', 0) as server:
                thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
                thread.start()
                base = f'http://127.0.0.1:{server.server_port}'

                def request(path, body=None):
                    data = None if body is None else json.dumps(body).encode()
                    with urlopen(Request(base + path, data=data), timeout=3) as reply:
                        return json.load(reply)

                try:
                    self.assertTrue(request('/healthz')['ready'])
                    loaded = request('/load/objects', {'package': packet})
                    self.assertEqual(loaded['seal'], packet['seal'])
                    init = request('/score/objects', {'direction': [1]})
                    self.assertEqual(init['score'], '1/1')
                    with self.assertRaises(HTTPError) as denied:
                        request('/notice/objects', {'notice': dict(seal='wrong', owner='red', operation='no')})
                    self.assertEqual(denied.exception.code, 400)
                    denied.exception.close()
                    note = dict(seal=loaded['seal'], owner='red', operation='retire')
                    seen = request('/notice/objects', {'notice': note})
                    self.assertEqual(seen['after'], ['b'])
                    self.assertEqual(request('/read/objects')['vector'], ['0/1'])
                    self.assertEqual(request('/export/objects'), packet)
                finally:
                    server.shutdown()
                    thread.join()
