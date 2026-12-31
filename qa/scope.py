"""Check the presentation boundary against the published 3.7.3 release."""
import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = '70b2386ca043db73744f8acbba72dde94e623308f093b6ee92c616961ffcb5bf'
OLD_BASE = b'e3933675717c10eddd5cd44abd060b2b64026cae'
BASE = b'8820f15df5355231181696bde7d5482d67c0d2f9'
# Each count is fixed against the reviewed 3.7.3 release bytes. No exclusions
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
# full, plus all unmodified functions in the main window and license dialog.
PRESENTATION = {
    'app/FastViewshed_GUI.py': {'FastWindow.build_ui', 'fast_main'},
    'app/license_dialog.py': {'ActivationDialog.__init__'},
}
REVIEWED = {
    'app/FastViewshed_GUI.py': '18f78cba3904f584b4b759096ac567242a3574afba13e8f2841c253da8041edb',
    'app/license_dialog.py': '9df7a9a22a8b24822415ca548028ea8faf753cdbb13b8a59d873224f67ec1186',
    'app/studio_language.py': '87b980786ae33d404eb4967b911175d1a1095dbe6f22df6a0fba42d169323a67',
    'app/studio_splash.py': 'bbfc018754d93b8a7d56535ab9cc884862a051e0bafb7845e755b6085b39b44b',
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
    require(hashlib.sha256(raw).hexdigest() == REFERENCE, 'Expected public 3.7.3 baseline')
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
            require(old.count(b'3.7.3') == VERSIONS[name], 'Unexpected version metadata: ' + name)
            old = old.replace(b'3.7.3', b'3.7.4')
        if name in {'app/BUILD.json', 'app/RUNTIME_MANIFEST.json'}:
            require(old.count(OLD_BASE) == 1, 'Expected one application base revision')
            old = old.replace(OLD_BASE, BASE)
        new = (ROOT / name).read_bytes()
        if name == 'dependencies/windows-x64.json':
            items = json.loads(old)
            items['source'] = {'asset_id': 976183872, 'bytes': 577444502, 'prefix': 'FVS-Studio/Dependencies/', 'release_tag': 'v3.7.3', 'sha256': '29cdb0a64ae4322dbfd233262e94903d32d243cc6d3959754d57146a40838628', 'url': 'https://github.com/davidkordmir-source/AD/releases/download/v3.7.3/FastViewshed-Studio-Ultra-3.7.3-Windows-x64.zip'}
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
