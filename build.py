"""Build Feaky Downloader and its Windows installer.

    python build.py            # app folder + installers -> dist\FeakyDownloader-Setup-<version>.exe
                               #   and the small dist\FeakyDownloader-Update-<version>-tools<n>.exe
    python build.py --no-installer   # only the app folder -> dist\FeakyDownloader\

Steps: download yt-dlp/ffmpeg/deno into bin\ if missing, install build dependencies,
bundle the app with PyInstaller, then compile installer.iss with Inno Setup.
"""

import glob
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = ["yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe", "deno.exe"]


def run(*cmd):
    print(">", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def constant(name):
    with open(os.path.join(ROOT, "feaky", "__init__.py"), encoding="utf-8") as f:
        return re.search(rf'^{name} = "?([\w.]+)', f.read(), re.M).group(1)


def find_iscc():
    candidates = [shutil.which("iscc")]
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("ProgramFiles", "")):
        candidates += glob.glob(os.path.join(base, "Programs", "Inno Setup*", "ISCC.exe"))
        candidates += glob.glob(os.path.join(base, "Inno Setup*", "ISCC.exe"))
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def main():
    if not all(os.path.isfile(os.path.join(ROOT, "bin", t)) for t in TOOLS):
        run(sys.executable, "fetch_tools.py")
    run(sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "pyinstaller", "customtkinter", "pillow")
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--name", "FeakyDownloader", "--icon", "assets/icon.ico",
        "--collect-data", "customtkinter",
        "--add-data", "assets/icon.ico;assets", "--add-data", "assets/icon.png;assets",
        *[a for t in TOOLS for a in ("--add-data", f"bin/{t};bin")],
        "feaky_downloader.py")
    print(f"\nApp folder: {os.path.join(ROOT, 'dist', 'FeakyDownloader')}")

    if "--no-installer" in sys.argv:
        return
    iscc = find_iscc()
    if not iscc:
        sys.exit("\nInno Setup not found. Install it with:\n"
                 "  winget install --id JRSoftware.InnoSetup -e --scope user\n"
                 "or run with --no-installer to build only the app folder.")
    ver, tools = constant("__version__"), constant("TOOLS_VERSION")
    run(iscc, "/Q", f"/DMyAppVersion={ver}", "installer.iss")
    run(iscc, "/Q", f"/DMyAppVersion={ver}", f"/DUpdateTools={tools}", "installer.iss")
    print("\nUpload both files to the GitHub release:")
    for name in (f"FeakyDownloader-Setup-{ver}.exe", f"FeakyDownloader-Update-{ver}-tools{tools}.exe"):
        print(" ", os.path.join(ROOT, "dist", name))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"\nBuild failed: {e}")
