"""Windows build script.

Usage (Windows CMD/PowerShell):
  pip install numpy pygame-ce pyinstaller
  python build.py

Usage (Linux/macOS, produces native binary):
  pip install numpy pygame-ce pyinstaller
  python build.py
"""

import subprocess
import sys
import os
import platform

def main() -> None:
    sep = ";" if platform.system() == "Windows" else ":"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "fc-emu",
        "--add-data", f"rom{sep}rom",
        "--hidden-import", "pygame",
        "--hidden-import", "numpy",
        "--collect-submodules", "pygame",
        "main.py",
    ]

    print(" ".join(cmd))
    subprocess.run(cmd, check=True)
    print("\nDone! Output: dist/fc-emu" + (".exe" if platform.system() == "Windows" else ""))


if __name__ == "__main__":
    main()
