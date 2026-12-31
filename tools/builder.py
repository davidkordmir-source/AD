"""Deterministic public Build.exe. Developer tool only, not required by owners."""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMPILER = 'microsoft.net.compilers.toolset.4.8.0.nupkg'
FRAMEWORK = 'microsoft.netframework.referenceassemblies.net472.1.0.3.nupkg'
PACKAGES = {
    COMPILER: ('microsoft.net.compilers.toolset', '4.8.0', 21868065,
               '37333f4f1e2ce55e621355d6da651dc23d4cb5f94a8f76b9478816e87f110ad9'),
    FRAMEWORK: ('microsoft.netframework.referenceassemblies.net472', '1.0.3', 20790130,
                'ffa0a5570a39f911399164d0581ffddef99b5e3dfbaa5f220e5ce22969bcf57c'),
}
ASSEMBLIES = ('mscorlib', 'System', 'System.Core', 'System.Drawing', 'System.Windows.Forms',
              'System.IO.Compression', 'System.Web.Extensions', 'System.Xml', 'System.Security')
BACKGROUND = 'e0d5bfe40be5b4cd33cc56e5864e275a52658c3e01caa8029090514656b564dd'


def digest(p):
    with p.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pinned(cache, name):
    file = cache / name
    _, _, length, expected = PACKAGES[name]
    require(file.is_file() and file.resolve() == file and file.stat().st_size == length
            and digest(file) == expected, 'Compiler cache missing or changed: ' + name)
    return file


def download(cache):
    require(not cache.is_relative_to(ROOT), 'Use an external compiler cache.')
    cache.mkdir(parents=True, exist_ok=True)
    for name, (package, version, length, expected) in PACKAGES.items():
        if not (cache / name).exists():
            url = f'https://api.nuget.org/v3-flatcontainer/{package}/{version}/{name}'
            with urllib.request.urlopen(url, timeout=180) as src:
                require(src.geturl().startswith('https://'), 'An HTTPS endpoint is required.')
                data = src.read(length + 1)
                require(len(data) == length and hashlib.sha256(data).hexdigest() == expected,
                        'NuGet package failed verification: ' + name)
                with (cache / name).open('xb') as f:
                    f.write(data)
        pinned(cache, name)
    print('PASS official build tool hashes (compiler and reference assemblies only)')


def compile_builder(cache, output):
    cache, output = cache.resolve(), output.resolve()
    require(not cache.is_relative_to(ROOT) and not output.is_relative_to(ROOT)
            and not output.exists(), 'Build outside the source directory, to a new file.')
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix='fvs-compiler-', dir=output.parent) as name:
        folder = Path(name)
        with zipfile.ZipFile(pinned(cache, COMPILER)) as z:
            for item in z.infolist():
                if item.filename.startswith('tasks/net472/') and not item.is_dir():
                    require((folder / item.filename).resolve().is_relative_to(folder), 'Invalid compiler path')
                    z.extract(item, folder)
        with zipfile.ZipFile(pinned(cache, FRAMEWORK)) as z:
            for lib in ASSEMBLIES:
                (folder / (lib + '.dll')).write_bytes(z.read('build/.NETFramework/v4.7.2/' + lib + '.dll'))
        files = ['windows/Common.cs', 'windows/Branding.cs', 'offline/Offline.cs', 'offline/OwnerWindow.cs',
                 'offline/IssuerVault.cs', 'offline/IssuerView.cs']
        for f in files:
            shutil.copyfile(ROOT / 'packaging' / f, folder / Path(f).name)
        pins = digest(ROOT / 'MANIFEST.json')
        (folder / 'KitPins.cs').write_bytes((
            'namespace Studio { internal static class KitPins { internal const string Manifest = "'
            + pins + '"; } }\n').encode('ascii'))
        data = base64.b64decode(b''.join((ROOT / 'packaging/offline/Startup.png.b64').read_bytes().split()),
                                validate=True)
        require(hashlib.sha256(data).hexdigest() == BACKGROUND and data.startswith(b'\x89PNG\r\n\x1a\n'),
                'Unexpected neutral preview background')
        (folder / 'Opening.png').write_bytes(data)
        english = base64.b64decode(b''.join((ROOT / 'packaging/offline/Opening.en.b64').read_bytes().split()), validate=True)
        require(hashlib.sha256(english).hexdigest() == '3f4a3eaf8a8ae7c7d9d7b60ef67afc83dc59a2e73e1f055bc4c2506dde927770',
                'Unexpected English preview background')
        (folder / 'English.png').write_bytes(english)
        art = runpy.run_path(str(ROOT / 'tools/topography.py'))
        (folder / 'Terrain.ico').write_bytes(art['icon']())
        (folder / 'Mark.png').write_bytes(art['png'](256, 256, art['pixels'](256)))
        compiler = folder / 'tasks/net472/csc.exe'
        cmd = ([] if os.name == 'nt' else ['mono']) + [str(compiler),
            '/nologo', '/noconfig', '/nostdlib+', '/deterministic+', '/langversion:5', '/warnaserror+',
            '/debug-', '/optimize+', '/target:winexe', '/platform:x64', '/codepage:65001', '/out:Build.exe',
            '/win32icon:Terrain.ico', '/resource:Opening.png,Opening', '/resource:English.png,English', '/resource:Mark.png,ProductMark']
        cmd.extend('/reference:' + lib + '.dll' for lib in ASSEMBLIES)
        cmd.extend(Path(f).name for f in files)
        subprocess.run([*cmd, 'KitPins.cs'], cwd=folder, check=True)
        with (folder / 'Build.exe').open('rb') as src, output.open('xb') as dst:
            shutil.copyfileobj(src, dst)
    print('PASS deterministic owner entry', digest(output))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--cache', required=True, type=Path)
    cli.add_argument('--download', action='store_true')
    cli.add_argument('--out', type=Path)
    args = cli.parse_args()
    if args.download:
        download(args.cache.resolve())
    if args.out:
        compile_builder(args.cache, args.out)
    elif not args.download:
        cli.error('Choose --download or --out.')
