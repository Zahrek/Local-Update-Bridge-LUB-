"""Static and behavioural checks for the shell scripts."""
import os, pathlib, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = sorted(list(ROOT.glob('*.sh')) + list((ROOT / 'scripts').glob('*.sh')))


class ScriptTests(unittest.TestCase):
    def test_scripts_parse(self):
        self.assertTrue(SCRIPTS)
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                r = subprocess.run(['bash', '-n', str(script)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(shutil.which('shellcheck'), 'shellcheck not installed')
    def test_shellcheck_errors(self):
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                r = subprocess.run(['shellcheck', '-S', 'error', str(script)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout)

    def run_source_update(self, target_dir_name, permanent):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            app = tmp / target_dir_name / 'Local Update Bridge.app'
            app.mkdir(parents=True)
            archive = tmp / 'lub.zip'
            archive.write_bytes(b'not a real zip')
            perm = permanent(tmp, app)
            env = dict(os.environ, HOME=str(tmp))
            r = subprocess.run(['bash', str(ROOT / 'lub-source-update.sh'), str(app), str(archive),
                                '1', '/nonexistent/helper.sh', str(perm)],
                               capture_output=True, text=True, env=env, timeout=30)
            return r, (tmp / 'Library').exists()

    def test_source_update_rejects_unknown_install_location_before_doing_work(self):
        r, created_library = self.run_source_update('Downloads', lambda t, a: t / 'Elsewhere' / 'Local Update Bridge.app')
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertFalse(created_library, 'must fail before creating logs or staging')

    def test_source_update_rejects_in_place_update_outside_applications(self):
        r, _ = self.run_source_update('Downloads', lambda t, a: a)
        self.assertEqual(r.returncode, 65, r.stderr)


if __name__ == '__main__':
    unittest.main()
