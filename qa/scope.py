"""Check the presentation boundary against the published 3.7.2 release."""
import ast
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


# The UI modules are reviewed in the source diff. Pin their complete bytes below.
# For the two modules containing both UI and non-UI code, compare every function
# outside a small named presentation set directly against its 3.7.2 syntax tree.
PRESENTATION = {
    'app/FastViewshed_GUI.py': {
        'FastWindow.__init__','FastWindow.build_ui','FastWindow.apply_personalization',
        'FastWindow.refresh_display_style','fast_startup_error','FastWindow.slide_drawer','FastWindow.place_drawer','fast_main',
        'FastWindow.choose_background_map','FastWindow.choose_relief_map',
        'FastWindow.choose_output','FastWindow.choose_shape','FastWindow.save_log',
    },
    'app/desktop_customization.py': {'PersonalizationDialog.__init__','PersonalizationDialog.choose_logo'},
}
REVIEWED = {
    'app/FastViewshed_GUI.py': '2a0f332703261d0cc9bf4dd5bb3a50f2f537e34e2f18d890c3fb906f9c120c7d',
    'app/desktop_customization.py': '2c22df3bdd03a55830d2c5b06f75583a6caf89b774155491f6bdcb32d5beae2a',
    'app/fonts/Inter-OFL.txt': '5b9321a4298cfeb6b34354164a1c3afc3db114569984c502b9b35d988fd58c57',
    'app/fonts/Inter.ttf': '29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031',
    'app/fonts/Vazirmatn-OFL.txt': '17e355067c8284f47743a1ee3b1ef7ff684ff0601eda357f9353b10b3016ab31',
    'app/fonts/Vazirmatn.ttf': '696249a2c74b39ffdef55de4df2809c5b639d3ff80d618d8160a095d2fd49dca',
    'app/license_dialog.py': '595279298170e34e49fcd3fcaed51d6be0f290beb74bbe7444ec3600c664d23b',
    'app/studio_language.py': '6fe41231b6851cf414c7b7c2f322547882f58b4e90d48e1d457beae4039be662',
    'app/studio_splash.py': 'ca59b9aecb89c236b0f0b834650b442a5d5b9ffce7359d888da0860620e7a3e1',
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
    require(hashlib.sha256(raw).hexdigest() == REFERENCE, 'Expected public 3.7.2 baseline')
    index = json.loads(raw)['files']
    expected = {name for name in index if name.startswith('app/')}
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'app').rglob('*') if p.is_file()}
    require(len(expected) == 24 and actual == expected | set(REVIEWED), 'Client inventory changed')
    for name, pin in REVIEWED.items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == pin, 'Unreviewed UI revision: ' + name)
    checked = 0
    for name in sorted(expected | {'dependencies/windows-x64.json'}):
        old = (previous / name).read_bytes()
        require(hashlib.sha256(old).hexdigest() == index[name]['sha256'], 'Reference mismatch: ' + name)
        if name in VERSIONS:
            require(old.count(b'3.7.2') == VERSIONS[name], 'Unexpected version metadata: ' + name)
            old = old.replace(b'3.7.2', b'3.7.3')
        if name in {'app/BUILD.json', 'app/RUNTIME_MANIFEST.json'}:
            require(old.count(OLD_BASE) == 1, 'Expected one application base revision')
            old = old.replace(OLD_BASE, BASE)
        new = (ROOT / name).read_bytes()
        if name in PRESENTATION:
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
