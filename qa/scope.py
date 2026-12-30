"""Regression boundary: compare immutable modules and non-UI method bytes to public 3.7.1."""
from pathlib import Path
import ast
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = '5e14711cb7a8ac80e3a440cefac698dd7f00fbb72e4aaa2482b50c3d26139196'
UI = {
    'FastViewshed_GUI.py': {'FastWindow.__init__', 'FastWindow.apply_personalization',
                            'FastWindow.build_ui', 'enable_fast_logging', 'fast_main', 'fast_startup_error'},
    'desktop_customization.py': {'PersonalizationDialog.__init__', 'Preferences.__init__', 'Preferences.save',
                                 'Preferences.set_password', 'Preferences.ui', 'create_splash',
                                 'PersonalizationDialog.choose_color', 'PersonalizationDialog.accept'},
    'professional_ui.py': {'UltraStudio.__init__'},
}
IMMUTABLE = ('desktop_workflow.py', 'sample_spacing.py', 'device_identity.py', 'license_clock.py',
             'app_resources.py', 'scripts/verify_runtime.py')


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def bodies(data):
    lines, result = data.splitlines(keepends=True), {}
    def visit(node, prefix):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + node.name
            require(name not in result, 'Ambiguous method')
            begin = min([node.lineno] + [d.lineno for d in node.decorator_list])
            result[name] = b''.join(lines[begin - 1:node.end_lineno])
            return
        for child in ast.iter_child_nodes(node):
            visit(child, prefix + (node.name + '.' if isinstance(node, ast.ClassDef) else ''))
    visit(ast.parse(data), '')
    return result


def main():
    previous = Path(sys.argv[1]).resolve()
    index = (previous / 'MANIFEST.json').read_bytes()
    require(hashlib.sha256(index).hexdigest() == MANIFEST, 'Expected public 3.7.1 baseline')
    files = json.loads(index)['files']
    count = 0
    for name in (*IMMUTABLE, *UI, 'licensing.py'):
        source = 'app/' + name
        before = (previous / source).read_bytes()
        require(hashlib.sha256(before).hexdigest() == files[source]['sha256'], source)
        after = (ROOT / source).read_bytes()
        if name in IMMUTABLE:
            require(before == after, 'Unexpected module change: ' + name)
        elif name == 'licensing.py':
            # Handling malformed data may catch additional parse exceptions only.
            original, current = before.splitlines(keepends=True), after.splitlines(keepends=True)
            require(len(original) == len(current), 'License algorithm length changed')
            for a, b in zip(original, current):
                if a != b:
                    require(a.strip().startswith(b'except (') and a.rstrip().endswith(b') as exc:') and
                            b.replace(b', RecursionError, AttributeError', b'').replace(
                                b', AttributeError, RecursionError', b'').replace(b', RecursionError', b'') == a,
                            'Unexpected license algorithm change')
        else:
            a, b = bodies(before), bodies(after)
            require(a.keys() == b.keys(), 'Unexpected method list: ' + name)
            for key in a.keys() - UI[name]:
                require(a[key] == b[key], 'Unexpected non-UI method change')
                count += 1
    print('PASS unchanged non-UI method bodies:', count, 'unchanged modules:', len(IMMUTABLE),
          'licensing changes limited to malformed input exceptions')


if __name__ == '__main__':
    main()
