"""App updates from GitHub releases.

A release holds the full installer and, usually, a small update installer without the bundled
tools (ffmpeg, deno, yt-dlp), which are most of the size. The small one is only used if this
copy already has the tools it was built with; otherwise the full installer is downloaded.
"""

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

from . import REPO_URL, TOOLS_VERSION, __version__
from . import core as C

API_URL = REPO_URL.replace("https://github.com/", "https://api.github.com/repos/") + "/releases/latest"
RELEASE_PAGE = REPO_URL + "/releases/latest"
UPDATE_DIR = os.path.join(C.CONFIG_DIR, "update")


def _number(version):
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "FeakyDownloader"}),
                                  timeout=20)


def can_install():
    """Only a copy made by the installer can update itself."""
    return bool(getattr(sys, "frozen", False)) and os.path.isfile(
        os.path.join(os.path.dirname(sys.executable), "unins000.exe"))


def check():
    """The newer release as {version, name, url, size, sha256}, or None if this is the latest."""
    with _open(API_URL) as r:
        release = json.load(r)
    version = release["tag_name"].lstrip("v")
    if _number(version) <= _number(__version__):
        return None
    assets = {a["name"]: a for a in release["assets"]}
    for name in (f"FeakyDownloader-Update-{version}-tools{TOOLS_VERSION}.exe",
                 f"FeakyDownloader-Setup-{version}.exe"):
        a = assets.get(name)
        digest = (a or {}).get("digest") or ""
        if digest.startswith("sha256:") and a["browser_download_url"].startswith(REPO_URL + "/"):
            return {"version": version, "name": name, "url": a["browser_download_url"],
                    "size": a["size"], "sha256": digest[7:].lower()}
    return None  # the release is still being uploaded


def download(release, progress):
    """Download and verify the installer; progress gets 0-100. Returns its path."""
    os.makedirs(UPDATE_DIR, exist_ok=True)
    path = os.path.join(UPDATE_DIR, release["name"])
    sha, done, shown = hashlib.sha256(), 0, -1
    with _open(release["url"]) as r, open(path + ".part", "wb") as f:
        while chunk := r.read(1 << 18):
            f.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            percent = min(100, done * 100 // max(1, release["size"]))
            if percent != shown:
                shown = percent
                progress(percent)
    if sha.hexdigest() != release["sha256"]:
        os.remove(path + ".part")
        raise OSError("The update was damaged while downloading. Try again.")
    os.replace(path + ".part", path)
    return path


def launch(path):
    """Start the installer. Call this as the app exits; the installer opens the new version."""
    # Don't pass PyInstaller's environment and DLL folder on to the installer and the new version.
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    subprocess.Popen([path, "/SILENT", "/NOCANCEL", "/NORESTART", "/RELAUNCH=1",
                      "/DIR=" + os.path.dirname(sys.executable)], env=env, cwd=UPDATE_DIR)


def cleanup():
    shutil.rmtree(UPDATE_DIR, ignore_errors=True)
