"""Download the tools Feaky Downloader bundles into ./bin:
yt-dlp.exe (official release) and ffmpeg.exe + ffprobe.exe (yt-dlp's FFmpeg builds).

Usage:  python fetch_tools.py           # only fetch what is missing
        python fetch_tools.py --force   # re-download everything
"""

import io
import os
import sys
import urllib.request
import zipfile

YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG_URL = ("https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
              "ffmpeg-master-latest-win64-gpl.zip")
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin")


def download(url):
    print(f"Downloading {url}")
    with urllib.request.urlopen(url) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        buf, done = io.BytesIO(), 0
        while chunk := resp.read(1 << 20):
            buf.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done * 100 // total:3d}%  ({done >> 20} / {total >> 20} MiB)", end="")
        print()
        return buf.getvalue()


def main():
    force = "--force" in sys.argv
    os.makedirs(BIN, exist_ok=True)

    ytdlp = os.path.join(BIN, "yt-dlp.exe")
    if force or not os.path.isfile(ytdlp):
        data = download(YTDLP_URL)
        with open(ytdlp, "wb") as f:
            f.write(data)

    wanted = ["ffmpeg.exe", "ffprobe.exe"]
    if force or not all(os.path.isfile(os.path.join(BIN, n)) for n in wanted):
        with zipfile.ZipFile(io.BytesIO(download(FFMPEG_URL))) as z:
            for member in z.namelist():
                name = member.rsplit("/", 1)[-1]
                if name in wanted and "/bin/" in member:
                    with z.open(member) as src, open(os.path.join(BIN, name), "wb") as dst:
                        dst.write(src.read())
                    print(f"  extracted {name}")

    missing = [n for n in ["yt-dlp.exe", *wanted] if not os.path.isfile(os.path.join(BIN, n))]
    if missing:
        sys.exit(f"Missing after download: {', '.join(missing)}")
    print("All tools are in", BIN)


if __name__ == "__main__":
    main()
