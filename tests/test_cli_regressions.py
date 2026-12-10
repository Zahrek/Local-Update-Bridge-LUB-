"""Regression tests for bugs found in the December 2026 audit.
Run with: python3 -m unittest discover -s tests -v
"""
import hashlib, json, os, pathlib, subprocess, tempfile, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / 'cli' / 'lub'


class CLIRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = pathlib.Path(self.temp.name)
        self.project = self.base / 'SampleApp'
        self.project.mkdir()
        self.env = dict(os.environ, HOME=str(self.base))

    def package(self, name, payload, dst='new.txt', version='1.0.0'):
        pkg = self.base / name
        (pkg / 'payload').mkdir(parents=True)
        (pkg / 'payload' / 'data.txt').write_bytes(payload)
        manifest = {'formatVersion': 1, 'project': 'SampleApp', 'version': version,
                    'files': [{'source': 'payload/data.txt', 'destination': dst,
                               'sha256': hashlib.sha256(payload).hexdigest()}]}
        (pkg / 'bridge-manifest.json').write_text(json.dumps(manifest))
        return pkg

    def cli(self, *args, success=True):
        p = subprocess.run(['python3', str(CLI), '--json', *map(str, args)],
                           capture_output=True, text=True, env=self.env)
        if success:
            self.assertEqual(p.returncode, 0, p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0, p.stdout)
        return json.loads(p.stdout or p.stderr)

    def test_two_applies_then_two_rollbacks_reach_the_original(self):
        """Bug: restored-* snapshots stayed in history and sorted first, so the
        second rollback re-restored the same snapshot and never went further back."""
        target = self.project / 'new.txt'
        target.write_bytes(b'orig')
        v1 = self.package('v1', b'v1', version='1.0.0')
        v2 = self.package('v2', b'v2', version='2.0.0')
        self.cli('apply', v1, '--project', self.project, '--approve')
        self.cli('apply', v2, '--project', self.project, '--approve')  # same second on purpose
        self.assertEqual(target.read_bytes(), b'v2')
        self.cli('rollback', '--project', self.project, '--approve')
        self.assertEqual(target.read_bytes(), b'v1')
        self.assertEqual(len(self.cli('history', '--project', self.project)['backups']), 1)
        self.cli('rollback', '--project', self.project, '--approve')
        self.assertEqual(target.read_bytes(), b'orig')
        self.assertEqual(self.cli('history', '--project', self.project)['backups'], [])

    def test_rollback_with_nothing_left_fails_cleanly(self):
        self.cli('rollback', '--project', self.project, '--approve', success=False)

    def test_git_directory_destinations_are_rejected(self):
        for dst in ('.git/hooks/pre-commit', 'sub/.git/config', '.GIT/config'):
            pkg = self.package('p-' + hashlib.md5(dst.encode()).hexdigest()[:6], b'x', dst=dst)
            self.cli('validate', pkg, '--project', self.project, success=False)
        self.assertFalse((self.project / '.git').exists())

    def test_zip_symlink_entries_are_rejected(self):
        payload = b'x'
        archive = self.base / 'evil.zip'
        manifest = {'formatVersion': 1, 'project': 'SampleApp', 'version': '1.0.0',
                    'files': [{'source': 'payload/data.txt', 'destination': 'a.txt',
                               'sha256': hashlib.sha256(payload).hexdigest()}]}
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('bridge-manifest.json', json.dumps(manifest))
            z.writestr('payload/data.txt', payload)
            link = zipfile.ZipInfo('payload/link')
            link.external_attr = (0o120777 << 16)
            z.writestr(link, '/etc/passwd')
        self.cli('validate', archive, '--project', self.project, success=False)

    def test_output_is_json_with_and_without_flag(self):
        pkg = self.package('p', b'x')
        for flags in (['--json'], []):
            p = subprocess.run(['python3', str(CLI), *flags, 'validate', str(pkg), '--project', str(self.project)],
                               capture_output=True, text=True, env=self.env)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(json.loads(p.stdout)['ok'])


if __name__ == '__main__':
    unittest.main()
