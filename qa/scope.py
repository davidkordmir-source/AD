"""3.7.3 ships the 3.7.2 application byte-for-byte except for version metadata."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = '8cc6d160cd2d4c7eb9ec41307851456d3d40e305842d298ab5db37feb30010ce'
OLD_BASE = b'3cd9a4cfa0c18364414fd6d96167f63879d97e39'
BASE = b'e3933675717c10eddd5cd44abd060b2b64026cae'
# Each count is fixed against the reviewed 3.7.2 release bytes. No exclusions
# for whole functions, sections, whitespace or error handlers.
VERSIONS = {
    'app/BUILD.json': 2,
    'app/FastViewshed_GUI.py': 1,
    'app/RUNTIME_MANIFEST.json': 1,
    'app/VERSION.txt': 1,
    'app/desktop_customization.py': 1,
    'app/professional_ui.py': 1,
    'app/verify_package.py': 3,
    'dependencies/windows-x64.json': 1,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(previous):
    raw = (previous / 'MANIFEST.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REFERENCE, 'Expected public 3.7.2 baseline')
    index = json.loads(raw)['files']
    expected = {name for name in index if name.startswith('app/')}
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'app').rglob('*') if p.is_file()}
    require(len(expected) == 24 and actual == expected, 'Client inventory changed')
    for name in sorted(expected | {'dependencies/windows-x64.json'}):
        old = (previous / name).read_bytes()
        require(hashlib.sha256(old).hexdigest() == index[name]['sha256'], 'Reference mismatch: ' + name)
        if name in VERSIONS:
            require(old.count(b'3.7.2') == VERSIONS[name], 'Unexpected version metadata: ' + name)
            old = old.replace(b'3.7.2', b'3.7.3')
        if name in {'app/BUILD.json', 'app/RUNTIME_MANIFEST.json'}:
            require(old.count(OLD_BASE) == 1, 'Expected one application base revision')
            old = old.replace(OLD_BASE, BASE)
        require((ROOT / name).read_bytes() == old, 'Unexpected change outside owner kit: ' + name)
    print('PASS 24 client files and dependency lock match public 3.7.2 apart from version metadata')


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve())
