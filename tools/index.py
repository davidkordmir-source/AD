"""Regenerate the explicit public source inventory and startup digests, in that order of trust."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'd01479874f4c8ca808c94995fb994ec50763286a'
VERSION = '3.7.5'
# Any addition, even a new test, is an explicit review decision. Never walk an owner's kit.
PUBLIC = """\
.gitattributes
.gitignore
CHANGELOG.md
CURRENT_VERSION.json
README.md
app/BUILD.json
app/Check_Package.bat
app/DEPENDENCIES.json
app/FastViewshed_GUI.py
app/Install_Fast_Viewshed.bat
app/RUNTIME_MANIFEST.json
app/Run_Fast_Viewshed.bat
app/VERSION.txt
app/_Activate_Offline.bat
app/_Finalize_Offline.bat
app/app_resources.py
app/desktop_customization.py
app/desktop_workflow.py
app/device_identity.py
app/fonts/Inter-OFL.txt
app/fonts/Inter.ttf
app/fonts/Vazirmatn-OFL.txt
app/fonts/Vazirmatn.ttf
app/license_clock.py
app/license_dialog.py
app/licensing.py
app/professional_ui.py
app/sample_spacing.py
app/scripts/install_offline.ps1
app/scripts/verify_runtime.py
app/studio_language.py
app/studio_profile.py
app/studio_splash.py
app/verify_package.py
dependencies/windows-x64.json
design/Summit.ico
design/Summit.svg
docs/BUILD_FA.md
docs/DEPENDENCIES_FA.md
docs/LICENSE_FA.md
docs/OFFLINE_FA.txt
docs/TESTS_FA.md
packaging/offline/Build_Offline.bat
packaging/offline/IssuerVault.cs
packaging/offline/IssuerView.cs
packaging/offline/Offline.cs
packaging/offline/Opening.en.b64
packaging/offline/OwnerWindow.cs
packaging/offline/Startup.png.b64
packaging/windows/Branding.cs
packaging/windows/Common.cs
packaging/windows/ExportResources.cs
packaging/windows/FastViewshedLauncher.cs
packaging/windows/Inventory.cs
packaging/windows/Maintenance.cs
packaging/windows/Manage.ps1
packaging/windows/Platform.cs
packaging/windows/Setup.cs
packaging/windows/ShellIdentity.cs
packaging/windows/Upgrade.cs
packaging/windows/Wizard.cs
qa/appearance.py
qa/check.py
qa/desktop.py
qa/icons.py
qa/owner.py
qa/scope.py
qa/windows/BrandViews.py
qa/windows/DesktopTests.cs
qa/windows/DisposableClaims.ps1
qa/windows/FileTests.cs
qa/windows/FullPayload.cs
qa/windows/IssuerClient.py
qa/windows/IssuerTests.cs
qa/windows/MotionViews.py
qa/windows/OwnerTests.cs
qa/windows/PanTests.py
qa/windows/Run-Hosted.ps1
qa/windows/SetupUiTests.cs
qa/windows/SplashTest.py
qa/windows/StudioTests.py
qa/windows/Test-Issuer.ps1
qa/windows/Test-Windows.ps1
qa/windows/ThemeViews.py
qa/windows/Upgrade372.ps1
qa/windows/WizardTests.cs
tools/build.py
tools/builder.py
tools/index.py
tools/preview.py
tools/release.py
tools/topography.py
""".splitlines()


def record(name):
    path = ROOT / name
    if not path.is_file() or path.resolve() != path or not path.is_relative_to(ROOT):
        raise ValueError('Missing or linked public source: ' + name)
    raw = path.read_bytes()
    fonts = {'app/fonts/Vazirmatn.ttf': '696249a2c74b39ffdef55de4df2809c5b639d3ff80d618d8160a095d2fd49dca', 'app/fonts/Inter.ttf': '29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031'}
    if name == 'design/Summit.ico':
        import runpy
        if raw != runpy.run_path(str(ROOT/'tools/topography.py'))['icon']():
            raise ValueError('Unexpected Windows icon')
    elif name in fonts:
        if hashlib.sha256(raw).hexdigest() != fonts[name]:
            raise ValueError('Unexpected distribution font')
    else:
        raw.decode('utf-8')
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'size': len(raw)}


def update(path, data, write):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError('Unsafe target path.')
    if path.read_bytes() != data:
        if not write:
            raise ValueError('Stale startup or source record: ' + path.name)
        path.write_bytes(data)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--write', action='store_true', help='Update public pins after review')
    write = args.parse_args().write
    if PUBLIC != sorted(set(PUBLIC)) or 'MANIFEST.json' in PUBLIC:
        raise ValueError('Invalid public allowlist')
    files = {name: record(name) for name in PUBLIC}
    launcher = 'packaging/windows/FastViewshedLauncher.cs'
    path = ROOT / launcher
    code = path.read_bytes().decode('utf-8')
    start = '        string[,] inputs=new string[,] {\n'
    end = '        };\n'
    i = code.index(start) + len(start)
    j = code.index(end, i)
    pins = ''.join('            {"' + name[4:] + '","' + ref['sha256'] + '"},\n'
                   for name, ref in files.items() if name.startswith('app/'))
    update(path, (code[:i] + pins + code[j:]).encode('utf-8'), write)
    files[launcher] = record(launcher)
    manifest = dict(algorithm='SHA-256', base_commit=BASE, excludes=['MANIFEST.json'],
                    files=files, schema=1, version=VERSION)
    update(ROOT / 'MANIFEST.json', (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode(), write)
    print('PASS explicit public inventory,', len(PUBLIC), 'sources and startup hashes')


if __name__ == '__main__':
    main()
