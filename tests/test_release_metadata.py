"""lub-self-update.json must stay valid for every consumer: the Swift app,
lub-source-update.sh (Python) and build-macos.sh."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SWIFT = ROOT / 'LocalUpdateBridge.swift'
META = json.loads((ROOT / 'lub-self-update.json').read_text(encoding='utf-8'))


class ReleaseMetadataTests(unittest.TestCase):
    def test_json_shape(self):
        self.assertEqual(META['bundleID'], 'org.lub.LocalUpdateBridge')
        self.assertEqual(META['kind'], 'lub-source-release')
        self.assertRegex(META['version'], r'^[0-9]+(\.[0-9]+){1,3}$')
        self.assertIsInstance(META['build'], int)
        self.assertGreater(META['build'], 0)

    def test_version_matches_xcode_project(self):
        pbx = ROOT / 'LocalUpdateBridge.xcodeproj' / 'project.pbxproj'
        if not pbx.exists():
            self.skipTest('no Xcode project file')
        versions = set(re.findall(r'MARKETING_VERSION\s*=\s*"?([0-9][0-9.]*)"?\s*;', pbx.read_text(encoding='utf-8')))
        if not versions:
            self.skipTest('no MARKETING_VERSION in project')
        self.assertIn(META['version'], versions,
                      'lub-self-update.json and the Xcode MARKETING_VERSION have drifted; bump both together')

    @unittest.skipUnless(shutil.which('swiftc'), 'Swift compiler unavailable')
    def test_swift_decoder_accepts_the_real_release_json(self):
        """Regression: the app decoded this file as [String: String]; numeric fields made it fail,
        so source ZIPs showed up as version "source"."""
        source = SWIFT.read_text(encoding='utf-8')
        start = source.index('// BEGIN TESTABLE RELEASE META')
        end = source.index('// END TESTABLE RELEASE META') + len('// END TESTABLE RELEASE META')
        program = 'import Foundation\n' + source[start:end] + '''
let data = try! Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
print(LUBReleaseMeta.parseVersion(data) ?? "NIL")
let wrongBundle = #"{"bundleID":"com.evil.app","version":"9.9","build":1}"#.data(using: .utf8)!
print(LUBReleaseMeta.parseVersion(wrongBundle) ?? "NIL")
'''
        with tempfile.TemporaryDirectory(prefix='lub-meta-') as folder:
            main = pathlib.Path(folder) / 'main.swift'
            exe = pathlib.Path(folder) / 'check'
            main.write_text(program)
            subprocess.run(['swiftc', str(main), '-o', str(exe)], check=True, capture_output=True, text=True)
            out = subprocess.run([str(exe), str(ROOT / 'lub-self-update.json')], check=True,
                                 capture_output=True, text=True).stdout.split()
        self.assertEqual(out, [META['version'], 'NIL'])


if __name__ == '__main__':
    unittest.main()
