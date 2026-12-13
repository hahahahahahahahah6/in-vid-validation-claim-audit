import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from in_vid_validation_claim_audit.audit import audit, claims, evidence, prose
from in_vid_validation_claim_audit.phrases import VIDVALIDATION, NOVIDVALIDATION, GENERIC_NAMES


class AuditTests(unittest.TestCase):
    def test_phrases(self):
        for items, count in ((VIDVALIDATION, 50), (NOVIDVALIDATION, 24), (GENERIC_NAMES, 24)):
            self.assertEqual(len(items), count)
            self.assertEqual(len(set(items)), count)
        for phrase in NOVIDVALIDATION:
            self.assertTrue(any(p in phrase for p in VIDVALIDATION), phrase)
            self.assertEqual(claims(phrase), (False, True))
        for phrase in VIDVALIDATION:
            self.assertEqual(claims(phrase), (True, False), phrase)
        self.assertEqual(claims('Does not validate VID; verify VID number.'), (True, True))
        self.assertEqual(claims(prose('```\nvalidate vid\n```')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.in_.vid\nstdnum.in_.vid.validate(x)', 'from stdnum.in_ import vid as card\ncard.is_valid(x)', 'from stdnum.in_.vid import validate as check\ncheck(x)', 'from custom import is_valid_vid\nis_valid_vid(x)', 'obj.check_indian_virtual_id(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.in_.vid import validate\nvalidate = other\nvalidate(x)', 'from stdnum.in_ import vid\nvid = other\nvid.validate(x)', 'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate VID.\n')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.in_.vid import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'in_vid_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-in-vid-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.in_.vid import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate VID.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-in-vid-validation-claim-false')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(run(str(root / 'missing')).returncode, 1)

    def test_self_audit_and_text(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        for path in ROOT.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                text = path.read_text().lower()
                for banned in ('ep' + 'ic', 'elect' + 'oral', 'vot' + 'er'):
                    self.assertIsNone(re.search(r'(?<![a-z])' + banned + r'(?![a-z])', text), str(path))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'in_vid_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_vid(self):
        from stdnum.in_ import vid
        from stdnum.exceptions import InvalidLength, InvalidFormat, InvalidChecksum
        for name in ('validate', 'is_valid', 'compact', 'clean', 'format', 'mask'):
            self.assertTrue(callable(getattr(vid, name)))
        for name in ('calc_check_digit', 'checksum'):
            self.assertFalse(hasattr(vid, name), name)
        for value in ('2341234123412341', '2341 2341 2341 2341', '2341-2341-2341-2341', ' 2341234123412341 '):
            self.assertTrue(vid.is_valid(value), value)
        cases = ((InvalidLength, ('', '234123412341234', '23412341234123411', '2341.2341.2341.2341')), (InvalidFormat, ('0341234123412341', '1341234123412341', '2222222222222222', '234123412341234A')), (InvalidChecksum, ('2341234123412342',)))
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    vid.validate(value)
        self.assertEqual(vid.compact('2341-2341 2341-2341'), '2341234123412341')
        self.assertEqual(vid.format('2341234123412341'), '2341 2341 2341 2341')
        self.assertEqual(vid.format('2341234123412342'), '2341 2341 2341 2342')
        self.assertEqual(vid.mask('2341234123412341'), 'XXXX XXXX XXXX 2341')


if __name__ == '__main__':
    unittest.main()
