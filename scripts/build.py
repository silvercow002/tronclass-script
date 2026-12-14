
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys


EXCLUDED_MODULES = (
    'tkinter', 'unittest', 'doctest', 'pydoc_data', 'pydoc', 'test', 'lib2to3',
    'sqlite3', 'xmlrpc', 'pdb', 'bdb', 'curses', 'venv', 'ensurepip',
    'idlelib', 'turtle', 'multiprocessing',
)


def strip_linux_binaries(dist_folder: Path, executable: Path) -> None:
    """Strip debug symbols from ELF binaries on Linux to reduce archive size."""
    strip_bin = shutil.which('strip')
    if not strip_bin:
        return
    subprocess.run([strip_bin, '--strip-all', str(executable)], check=False)
    for path in dist_folder.rglob('*.so*'):
        if path.is_file() and not path.is_symlink():
            subprocess.run([strip_bin, '--strip-unneeded', str(path)], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=[
        'linux-x86_64', 'windows-x86_64', 'macos-arm64',
        'macos-x86_64', 'fedoraLinux-43-x86_64',
    ])
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    build_dir = root / 'build'
    dist_dir = root / 'dist'
    release_dir = root / 'release'
    build_dir.mkdir(exist_ok=True)
    dist_dir.mkdir(exist_ok=True)
    release_dir.mkdir(exist_ok=True)

    exe_name = 'troNTOU.exe' if sys.platform == 'win32' else 'troNTOU'
    nuitka_dist = dist_dir / 'main.dist'
    if nuitka_dist.exists():
        shutil.rmtree(nuitka_dist)

    env = os.environ.copy()
    existing_pp = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = (
        f"{root / 'troNTOU'}{os.pathsep}{existing_pp}"
        if existing_pp else str(root / 'troNTOU')
    )

    cmd = [
        sys.executable, '-m', 'nuitka',
        '--standalone',
        '--assume-yes-for-downloads',
        '--remove-output',
        '--python-flag=no_docstrings',
        '--python-flag=no_asserts',
        '--include-package-data=certifi',
        f'--output-dir={dist_dir}',
        f'--output-filename={exe_name}',
        *[f'--nofollow-import-to={mod}' for mod in EXCLUDED_MODULES],
        str(root / 'troNTOU' / 'main.py'),
    ]
    subprocess.run(cmd, cwd=root, env=env, check=True)

    executable = nuitka_dist / exe_name
    if sys.platform.startswith('linux'):
        strip_linux_binaries(nuitka_dist, executable)

    # Smoke-test the standalone binary without signing in.
    subprocess.run([str(executable), '--help'], cwd=nuitka_dist, check=True, timeout=120)

    name = f'troNTOU-{args.target}'
    package_dir = build_dir / 'packages' / name
    if package_dir.exists():
        shutil.rmtree(package_dir)
    shutil.copytree(nuitka_dist, package_dir, symlinks=True)
    # Never copy the user's config.yaml into a downloadable artifact.
    shutil.copy2(root / 'config.example.yaml', package_dir / 'config.yaml')
    shutil.copy2(root / 'README.md', package_dir / 'README.md')

    archive = Path(shutil.make_archive(
        str(release_dir / name),
        'zip' if sys.platform == 'win32' else 'xztar',
        root_dir=package_dir.parent, base_dir=package_dir.name,
    ))
    with archive.open('rb') as file:
        digest = hashlib.file_digest(file, 'sha256').hexdigest()
    archive.with_name(archive.name + '.sha256').write_text(
        f'{digest}  {archive.name}\n', encoding='utf-8',
    )
    print(f'Created {archive} ({archive.stat().st_size / (1024 * 1024):.2f} MB)')


if __name__ == '__main__':
    main()
