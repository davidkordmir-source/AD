"""Exercise a freshly unpacked public kit using synthetic verification data only."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(ROOT / 'tools/build.py'))


def main():
    entry, public, image, views = map(lambda p: build['external'](Path(p)), sys.argv[1:])
    if entry.name != 'Build.exe' or public.name != 'public_key.json' or image.name != 'square.png':
        raise ValueError('Use the disposable test directory.')
    views.mkdir(parents=True, exist_ok=False)
    icon = views / 'Terrain.ico'
    icon.write_bytes(runpy.run_path(str(ROOT / 'tools/topography.py'))['icon']())
    exe = build['compile_cs'](views, 'OwnerTests.exe', [ROOT / 'qa/windows/OwnerTests.cs'],
                              ['/win32icon:' + str(icon)])
    build['run']([exe, entry, public, image, views], views)


if __name__ == '__main__':
    main()
