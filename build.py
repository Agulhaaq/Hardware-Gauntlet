"""Build script to compile standalone native executables using PyInstaller."""

import importlib.util
import os
import platform
import shutil
import subprocess
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Hardware Gauntlet requires Python 3.11 or newer to build (detected {sys.version.split()[0]}).\n"
    )
    sys.exit(1)


def build():
    print("=" * 60)
    print(" [*] HARDWARE GAUNTLET - STANDALONE BINARY COMPILER")
    print("=" * 60)

    current_os = platform.system().lower()
    machine = platform.machine().lower()

    if current_os == "windows":
        bin_name = "HardwareGauntlet.exe"
    else:
        bin_name = f"hwscan-linux-{machine}"

    print(f"[*] Target OS: {current_os} ({machine})")
    print(f"[*] Output Executable Name: {bin_name}")

    # Verify PyInstaller is installed
    if importlib.util.find_spec("PyInstaller") is None:
        print("[!] PyInstaller is not installed. Installing via pip...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    sep = ";" if current_os == "windows" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--clean",
        "--onefile",
        "--name", os.path.splitext(bin_name)[0],
        "--collect-submodules", "hwscan",
        "--hidden-import", "rich",
        "--hidden-import", "psutil",
        "--hidden-import", "hwscan",
        "--hidden-import", "PIL",
        "--hidden-import", "PIL.Image",
        "--hidden-import", "PIL.ImageDraw",
        "--hidden-import", "PIL.ImageTk",
        "--hidden-import", "tkinter",
        "--hidden-import", "tkinter.ttk",
    ]

    if os.path.exists("assets"):
        cmd.extend(["--add-data", f"assets{sep}assets"])

    locales_dir = os.path.join("hwscan", "locales")
    if os.path.exists(locales_dir):
        cmd.extend(["--add-data", f"{locales_dir}{sep}{locales_dir}"])

    if current_os == "windows" and os.path.exists("assets/app.ico"):
        cmd.extend(["--icon", "assets/app.ico"])

    cmd.append("hwscan/__main__.py")

    print(f"[*] Running command: {' '.join(cmd)}")
    subprocess.check_call(cmd)

    dist_dir = os.path.join(os.getcwd(), "dist")
    built_file = os.path.join(dist_dir, os.path.splitext(bin_name)[0] + (".exe" if current_os == "windows" else ""))
    target_file = os.path.join(dist_dir, bin_name)

    if os.path.exists(built_file) and built_file != target_file:
        if os.path.exists(target_file):
            os.remove(target_file)
        os.rename(built_file, target_file)

    if current_os == "windows":
        root_exe = os.path.join(os.getcwd(), "HardwareGauntlet.exe")
        alias_exe = os.path.join(dist_dir, "hwscan-windows-x64.exe")
        for dest in (root_exe, alias_exe):
            try:
                shutil.copy2(target_file, dest)
            except PermissionError:
                import time
                time.sleep(1.5)
                try:
                    shutil.copy2(target_file, dest)
                except Exception:
                    pass
    elif current_os.startswith("linux"):
        root_linux = os.path.join(os.getcwd(), bin_name)
        dests = [root_linux]
        if machine in ("x86_64", "amd64", "x64"):
            dests.extend([
                os.path.join(os.getcwd(), "hwscan-linux-x64"),
                os.path.join(dist_dir, "hwscan-linux-x64"),
            ])
        for dest in dests:
            if target_file != dest:
                try:
                    shutil.copy2(target_file, dest)
                except Exception:
                    pass

    print("=" * 60)
    print("[✓] BUILD SUCCESSFUL! Compiled binary saved at:")
    print(f"    {target_file}")
    print("=" * 60)


if __name__ == "__main__":
    build()
