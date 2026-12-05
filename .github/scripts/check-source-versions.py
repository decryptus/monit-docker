"""Reject partial release metadata or shared Alpine base updates without a build."""
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+(?:rc[1-9][0-9]*)?')


def check(root=ROOT):
    root = Path(root)
    version = (root / 'VERSION').read_text().strip()
    if not VERSION.fullmatch(version) or (root / 'RELEASE').read_text().strip() != version:
        raise ValueError('VERSION and RELEASE must agree')
    tree = ast.parse((root / 'monit_docker/__init__.py').read_text())
    package_versions = [ast.literal_eval(node.value) for node in tree.body
                        if isinstance(node, ast.Assign) and any(
                            isinstance(target, ast.Name) and target.id == '__version__'
                            for target in node.targets)]
    if package_versions != [version]:
        raise ValueError('Package version differs from VERSION')
    # These two metadata fields deliberately use quoted scalar version strings.
    setup = (root / 'setup.yml').read_text()
    for key in ('version', 'release'):
        values = re.findall(r'^' + key + r':\s*[\'"]([^\'"\n]+)[\'"]\s*$', setup, re.MULTILINE)
        if values != [version]:
            raise ValueError(f'setup.yml {key} differs from VERSION')
    bases = []
    for name in ('Dockerfile', 'examples/socket-proxy/Dockerfile'):
        declarations = [line.split()[1] for line in (root / name).read_text().splitlines()
                        if line.startswith('FROM ')]
        if not declarations or not re.fullmatch(r'alpine@sha256:[0-9a-f]{64}', declarations[0]):
            raise ValueError(f'{name}: expected immutable Alpine base')
        bases.append(declarations[0])
    if bases[0] != bases[1]:
        raise ValueError('Agent and socket-proxy Alpine bases differ')


if __name__ == '__main__':
    check()
    print('Release metadata and shared Alpine base are coherent')
