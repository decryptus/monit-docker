import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('source_versions', ROOT / '.github/scripts/check-source-versions.py')
source = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(source)


class SourceVersionTests(unittest.TestCase):
    def test_repository_versions_agree(self):
        source.check(ROOT)

    def test_partial_release_or_base_updates_are_rejected(self):
        names = ('VERSION', 'RELEASE', 'setup.yml', 'monit_docker/__init__.py',
                 'Dockerfile', 'examples/socket-proxy/Dockerfile')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, path)
            source.check(root)
            version = (root / 'VERSION').read_text().strip()
            for name in names:
                path = root / name
                original = path.read_text()
                changed = (original.replace('alpine@sha256:', 'alpine:latest@sha256:')
                           if name.endswith('Dockerfile') else original.replace(version, '999.0.0'))
                path.write_text(changed)
                with self.subTest(path=name), self.assertRaises(ValueError):
                    source.check(root)
                path.write_text(original)
