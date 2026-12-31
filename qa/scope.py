"""Check the presentation boundary against the published 3.7.4 release."""
import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = '1ce299a25916ce31499da8a3bdec47c4fd8d7a9d2175cc87ce39c2a77d5644ac'
OLD_BASE = b'8820f15df5355231181696bde7d5482d67c0d2f9'
BASE = b'd01479874f4c8ca808c94995fb994ec50763286a'
# Each count is fixed against the reviewed 3.7.4 release bytes. No exclusions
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


# Pin only the four reviewed interface files. Compare every other file in
# full, plus all unmodified functions in the main window and customization dialog.
PRESENTATION = {
    'app/FastViewshed_GUI.py': {'FastWindow.build_ui', 'FastWindow.slide_drawer', 'fast_main'},
    'app/desktop_customization.py': {'PersonalizationDialog.__init__'},
}
REVIEWED = {
    'app/FastViewshed_GUI.py': '9fb3b5342c52da0abb21e5b1521796925062e81b22f1eb8c8856c6b1d92818fd',
    'app/desktop_customization.py': 'f870c4e7aba5ca852898f7e73892dd8de8304a5b4ce2ea9e64dd42d8e33df5f2',
    'app/studio_language.py': '0644f9845821fd00617b76049da1fbb703b253067c732557da164a618a13f359',
    'app/studio_splash.py': '7c66b844891547b70816651221bade9124cce06cc690c8dfaa83ce007c00e26c',
}


def stable_functions(data, allowed):
    class Capture(ast.NodeVisitor):
        def __init__(self):
            self.scope = ''
            self.records = []

        def visit_ClassDef(self, node):
            before = self.scope
            self.scope += node.name + '.'
            self.generic_visit(node)
            self.scope = before

        def visit_FunctionDef(self, node):
            key = self.scope + node.name
            if key not in allowed:
                self.records.append((key, ast.dump(node, include_attributes=False)))

        visit_AsyncFunctionDef = visit_FunctionDef

    capture = Capture()
    capture.visit(ast.parse(data))
    return capture.records


def check(previous):
    raw = (previous / 'MANIFEST.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REFERENCE, 'Expected public 3.7.4 baseline')
    index = json.loads(raw)['files']
    expected = {name for name in index if name.startswith('app/')}
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'app').rglob('*') if p.is_file()}
    require(len(expected) == 29 and actual == expected and set(REVIEWED) <= expected, 'Client inventory changed')
    for name, pin in REVIEWED.items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == pin, 'Unreviewed UI revision: ' + name)
    checked = 0
    for name in sorted(expected | {'dependencies/windows-x64.json'}):
        old = (previous / name).read_bytes()
        require(hashlib.sha256(old).hexdigest() == index[name]['sha256'], 'Reference mismatch: ' + name)
        if name in VERSIONS:
            require(old.count(b'3.7.4') == VERSIONS[name], 'Unexpected version metadata: ' + name)
            old = old.replace(b'3.7.4', b'3.7.5')
        if name in {'app/BUILD.json', 'app/RUNTIME_MANIFEST.json'}:
            require(old.count(OLD_BASE) == 1, 'Expected one application base revision')
            old = old.replace(OLD_BASE, BASE)
        new = (ROOT / name).read_bytes()
        if name == 'dependencies/windows-x64.json':
            items = json.loads(old)
            items['source'] = {'asset_id': 976462779, 'bytes': 578406037, 'prefix': 'FVS-Studio/Dependencies/', 'release_tag': 'v3.7.4', 'sha256': '1eb3fc56b82fb8af18f4a2103f7ebe8f8f270767601ab999edcc6413b1a9f6f5', 'url': 'https://github.com/davidkordmir-source/AD/releases/download/v3.7.4/FastViewshed-Studio-Ultra-3.7.4-Windows-x64.zip'}
            require(json.loads(new) == items, 'The public redistribution inventory changed')
        elif name in PRESENTATION:
            prior = stable_functions(old, PRESENTATION[name])
            current = stable_functions(new, PRESENTATION[name])
            require(prior == current, 'Non-UI function changed in ' + name + ' ' +
                    str(sorted({k for k, _ in set(prior) ^ set(current)})))
            checked += len(prior)
        elif name not in REVIEWED:
            require(new == old, 'Unexpected source or dependency change: ' + name)
    require(checked >= 170, 'Incomplete baseline coverage')
    print('PASS presentation pins,', checked, 'unchanged functions, unchanged licensing core, device checks and dependencies')


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve())
