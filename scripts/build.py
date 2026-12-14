"""Build a portable standalone directory and archive with a credential-free config."""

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
    'idlelib', 'turtle',
)

WINDOWS_LAUNCHER_C = r"""
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>

int wmain(void) {
    wchar_t target[MAX_PATH + 32];
    DWORD len = GetModuleFileNameW(NULL, target, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) {
        return 1;
    }
    while (len > 0 && target[len - 1] != L'\\' && target[len - 1] != L'/') {
        len--;
    }
    target[len] = L'\0';
    lstrcatW(target, L"runtime\\troNTOU.exe");

    LPWSTR raw_cmd = GetCommandLineW();
    DWORD cmd_len = lstrlenW(raw_cmd) + 1;
    LPWSTR cmd_copy = (LPWSTR)HeapAlloc(GetProcessHeap(), 0, cmd_len * sizeof(wchar_t));
    if (!cmd_copy) {
        return 1;
    }
    lstrcpyW(cmd_copy, raw_cmd);

    SetConsoleCtrlHandler(NULL, TRUE);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));

    if (!CreateProcessW(target, cmd_copy, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) {
        DWORD err = GetLastError();
        HeapFree(GetProcessHeap(), 0, cmd_copy);
        return (int)err;
    }

    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD exit_code = 1;
    GetExitCodeProcess(pi.hProcess, &exit_code);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    HeapFree(GetProcessHeap(), 0, cmd_copy);
    return (int)exit_code;
}
"""


def find_windows_gcc() -> str:
    """Locate gcc on PATH or inside Nuitka's downloaded MinGW64 cache."""
    gcc = shutil.which('gcc')
    if gcc:
        return gcc
    local_app_data = os.environ.get('LOCALAPPDATA')
    if local_app_data:
        cache_dir = Path(local_app_data) / 'Nuitka' / 'Nuitka' / 'Cache' / 'downloads'
        if cache_dir.exists():
            for candidate in cache_dir.rglob('gcc.exe'):
                return str(candidate)
    raise FileNotFoundError('Could not locate gcc.exe to compile the Windows launcher')


def build_windows_launcher(build_dir: Path, output_path: Path) -> None:
    """Compile a minimal native launcher that delegates to runtime\\troNTOU.exe."""
    src_path = build_dir / 'launcher.c'
    src_path.write_text(WINDOWS_LAUNCHER_C, encoding='utf-8')
    gcc = find_windows_gcc()
    subprocess.run(
        [gcc, '-municode', '-Os', '-s', str(src_path), '-o', str(output_path)],
        check=True,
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

    runtime_binary = nuitka_dist / exe_name
    if sys.platform.startswith('linux'):
        strip_linux_binaries(nuitka_dist, runtime_binary)

    name = f'troNTOU-{args.target}'
    package_dir = build_dir / 'packages' / name
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True, exist_ok=True)

    runtime_dir = package_dir / 'runtime'
    shutil.copytree(nuitka_dist, runtime_dir, symlinks=True)

    launcher_path = package_dir / exe_name
    if sys.platform == 'win32':
        build_windows_launcher(build_dir, launcher_path)
    else:
        os.symlink(f'runtime/{exe_name}', launcher_path)

    # Never copy the user's config.yaml into a downloadable artifact.
    shutil.copy2(root / 'config.example.yaml', package_dir / 'config.yaml')
    shutil.copy2(root / 'README.md', package_dir / 'README.md')

    # Smoke-test via the outer launcher without signing in.
    subprocess.run([str(launcher_path), '--help'], cwd=package_dir, check=True, timeout=120)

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
