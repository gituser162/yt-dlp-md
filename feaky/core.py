"""Non-UI logic: settings, tool lookup, yt-dlp command building, parsing, download queue."""

import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

from . import cookies

EXE = ".exe" if os.name == "nt" else ""
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
CONFIG_DIR = os.path.join(_APPDATA, "FeakyDownloader")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
OLD_CONFIG_PATH = os.path.join(_APPDATA, "YtDlpGui", "config.json")  # pre-rename location
HISTORY_PATH = os.path.join(CONFIG_DIR, "history.json")
ARCHIVE_PATH = os.path.join(CONFIG_DIR, "archive.txt")
THUMB_DIR = os.path.join(CONFIG_DIR, "thumbs")

QUALITIES = ["Best", "2160p", "1440p", "1080p", "720p", "480p", "360p"]
CONTAINERS = ["mp4", "mkv", "webm"]
AUDIO_FORMATS = ["mp3", "m4a", "opus", "wav", "flac"]
AUDIO_QUALITIES = [str(i) for i in range(10)]
BROWSERS = ["none", "chrome", "edge", "firefox", "brave", "opera", "vivaldi"]
CONCURRENCY = ["1", "2", "3", "4", "5"]
TEMPLATES = {
    "Title + ID": "%(title)s [%(id)s].%(ext)s",
    "Title": "%(title)s.%(ext)s",
    "Uploader - Title": "%(uploader)s - %(title)s.%(ext)s",
    "Date - Title": "%(upload_date>%Y-%m-%d)s - %(title)s.%(ext)s",
}

# Every saved option with its default (type of default = type of value).
OPTION_DEFAULTS = {
    "output_dir": os.path.join(os.path.expanduser("~"), "Downloads"),
    "mode": "video",
    "quality": "Best",
    "container": "mp4",
    "audio_format": "mp3",
    "audio_quality": "0",
    "playlist": False,
    "subs": False,
    "sub_langs": "en",
    "thumbnail": True,
    "metadata": True,
    "chapters": True,
    "sponsorblock": False,
    "archive": False,
    "restrict": False,
    "template": TEMPLATES["Title + ID"],
    "cookies": "none",
    "rate_limit": "",
    "extra_args": "",
    "concurrency": "2",
    "auto_paste": True,
    "check_updates": True,
    "glass": True,
    "link_mode": "solo",
}
PRESET_FIELDS = [k for k in OPTION_DEFAULTS
                 if k not in ("output_dir", "auto_paste", "check_updates", "glass", "link_mode", "concurrency")]
BUILTIN_PRESETS = {
    "Best video (mp4)": {"mode": "video", "quality": "Best", "container": "mp4"},
    "1080p mp4": {"mode": "video", "quality": "1080p", "container": "mp4"},
    "720p mp4": {"mode": "video", "quality": "720p", "container": "mp4"},
    "Audio - mp3": {"mode": "audio", "audio_format": "mp3", "audio_quality": "0"},
    "Audio - m4a": {"mode": "audio", "audio_format": "m4a", "audio_quality": "0"},
}
CUSTOM = "Custom"

PROGRESS_TEMPLATE = ("download:__FK__ %(progress.status)s|%(progress._percent_str)s|"
                     "%(progress._downloaded_bytes_str)s|%(progress._total_bytes_str)s|"
                     "%(progress._total_bytes_estimate_str)s|%(progress._speed_str)s|"
                     "%(progress._eta_str)s|%(info.format_id)s|%(info.height)s|%(info.fps)s|"
                     "%(info.vcodec)s|%(info.title)j|%(info.thumbnail)s")  # j = ASCII-escaped JSON, safe in any code page
POSTPROCESS_TEMPLATE = "postprocess:__FKPP__ %(progress.status)s|%(progress.postprocessor)s"
URL_RE = re.compile(r"https?://\S+")


# ---------------------------------------------------------------- paths & tools

def base_dir():
    if getattr(sys, "frozen", False):
        return sys._MEIPASS  # PyInstaller bundle (the _internal folder)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Tools:
    def __init__(self):
        bin_dir = os.path.join(base_dir(), "bin")

        def find(name, path_name=None):
            local = os.path.join(bin_dir, name + EXE)
            return local if os.path.isfile(local) else shutil.which(path_name or name)

        self.ytdlp = find("yt-dlp")
        ffmpeg = find("ffmpeg")
        self.ffmpeg_dir = os.path.dirname(ffmpeg) if ffmpeg else None
        self.deno = find("deno")

    def base_args(self):
        # Force UTF-8 output: otherwise yt-dlp writes in the Windows code page (e.g. cp1251)
        # and Cyrillic titles and file paths arrive garbled.
        args = [self.ytdlp, "--encoding", "utf-8"]
        if self.ffmpeg_dir:
            args += ["--ffmpeg-location", self.ffmpeg_dir]
        if self.deno:
            args += ["--js-runtimes", f"deno:{self.deno}"]
        return args


def run_hidden(cmd, **kw):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=NO_WINDOW, env=env, stdin=subprocess.DEVNULL, **kw)


def kill_tree(proc):
    if not proc or proc.poll() is not None:
        return
    if os.name == "nt":  # yt-dlp.exe spawns a child process plus ffmpeg
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, creationflags=NO_WINDOW)
    else:
        proc.terminate()


# ---------------------------------------------------------------- settings & history

def load_config():
    cfg = dict(OPTION_DEFAULTS)
    cfg.update(preset="Best video (mp4)", user_presets={}, geometry="")
    for path in (CONFIG_PATH, OLD_CONFIG_PATH):
        try:
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            continue
        for key, value in saved.items():
            if key in OPTION_DEFAULTS and type(value) is not type(OPTION_DEFAULTS[key]):
                continue  # ignore corrupted values
            cfg[key] = value
        break
    return cfg


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def save_config(cfg):
    _write_json(CONFIG_PATH, cfg)


def load_history():
    try:
        with open(HISTORY_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    history = [h for h in data if isinstance(h, dict)]
    if any([_repair_entry(h) for h in history]):  # a list, so every entry is repaired
        try:
            save_history(history)
        except OSError:
            pass
    return history


def _garble(text):
    """How older versions recorded `text`: yt-dlp wrote it in a Windows code page and it was
    decoded as UTF-8. Returns every possible result (one per likely code page)."""
    out = set()
    for cp in _codepages():
        try:
            out.add(text.encode(cp).decode("utf-8", "replace"))
        except (UnicodeError, LookupError):
            pass
    return out


def _codepages():
    cps = []
    if os.name == "nt":
        import ctypes
        cps += [f"cp{ctypes.windll.kernel32.GetACP()}", f"cp{ctypes.windll.kernel32.GetOEMCP()}"]
    return cps + ["cp1251", "cp1252", "cp866"]


def _repair_entry(h):
    """Fix titles/paths garbled by older versions by matching them against the real file
    on disk. Returns True if the entry changed."""
    path, title = h.get("filepath") or "", h.get("title") or ""
    if "\ufffd" not in path + title:
        return False
    changed = False
    if "\ufffd" in path:
        folder, name = os.path.split(path)
        try:
            found = [f for f in os.listdir(folder) if name in _garble(f)]
        except OSError:
            found = []
        if len(found) != 1:
            return False
        path = h["filepath"] = os.path.join(folder, found[0])
        changed = True
    if "\ufffd" in title and "\ufffd" not in path:
        # The title is usually the filename, or a part of it (templates add the id, uploader…).
        stem = os.path.splitext(os.path.basename(path))[0]
        for i in range(len(stem)):
            match = next((stem[i:j] for j in range(len(stem), i, -1) if title in _garble(stem[i:j])), None)
            if match:
                h["title"] = match
                changed = True
                break
    return changed


def save_history(history):
    _write_json(HISTORY_PATH, history[:200])


# ---------------------------------------------------------------- command building

def split_args(text):
    """Split the 'extra arguments' field Windows-friendly (backslashes kept)."""
    if os.name == "nt":
        return [a[1:-1] if len(a) > 1 and a[0] == a[-1] and a[0] in "\"'" else a
                for a in shlex.split(text, posix=False)]
    return shlex.split(text)


def quality_format(quality):
    if quality == "Best":
        return "bv*+ba/b"
    h = quality.rstrip("p")
    return f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"


def build_command(o, urls, tools):
    """o: option dict (OPTION_DEFAULTS keys) plus optional one-off keys:
    format (explicit -f), sections (--download-sections).
    mode: video | audio (convert) | video_only | audio_raw (no conversion)."""
    cmd = tools.base_args() + ["--newline", "--progress",
                               "--progress-template", PROGRESS_TEMPLATE,
                               "--progress-template", POSTPROCESS_TEMPLATE]
    mode, fmt = o["mode"], o.get("format")
    if mode == "audio":
        cmd += ["-f", fmt or "ba/b", "-x", "--audio-format", o["audio_format"],
                "--audio-quality", o["audio_quality"]]
    elif mode == "audio_raw":
        cmd += ["-f", fmt or "ba/b"]
    elif mode == "video_only":
        cmd += ["-f", fmt or "bv/b"]
    else:
        cmd += ["-f", fmt or quality_format(o["quality"]), "--merge-output-format", o["container"]]
        if o["container"] == "mp4" and not fmt:
            cmd += ["-S", "res,ext:mp4:m4a"]  # keep top resolution, prefer mp4-native streams
    if o["subs"] and mode in ("video", "video_only"):
        cmd += ["--embed-subs", "--sub-langs", o["sub_langs"].strip() or "en"]

    cmd.append("--yes-playlist" if o["playlist"] else "--no-playlist")
    if o["thumbnail"]:
        cmd.append("--embed-thumbnail")
    if o["metadata"]:
        cmd.append("--embed-metadata")
    if o["chapters"] and mode != "audio_raw":
        cmd.append("--embed-chapters")
    if o["sponsorblock"]:
        cmd += ["--sponsorblock-remove", "sponsor"]
    if o["archive"]:
        cmd += ["--download-archive", ARCHIVE_PATH]
    if o["restrict"]:
        cmd.append("--restrict-filenames")
    if o["cookies"] != "none":
        cmd += ["--cookies-from-browser", o["cookies"]]
    if o["rate_limit"].strip():
        cmd += ["-r", o["rate_limit"].strip()]
    if o.get("sections"):
        cmd += ["--download-sections", o["sections"], "--force-keyframes-at-cuts"]
    cmd += ["-P", o["output_dir"], "-o", o["template"].strip() or OPTION_DEFAULTS["template"]]
    if o["extra_args"].strip():
        cmd += split_args(o["extra_args"])
    cmd.append("--")
    cmd += urls
    return cmd


def quick_label(o):
    """Short quality badge for a download started with saved settings."""
    if o["mode"] == "audio":
        return o["audio_format"].upper()
    return "Best" if o["quality"] == "Best" else o["quality"]


# ---------------------------------------------------------------- parsing (yt-dlp -J)

def parse_url(url, tools, playlist, browser="none"):
    """Run yt-dlp -J. Returns (info dict, None) or (None, error message)."""
    cmd = tools.base_args() + ["-J", "--flat-playlist",
                               "--yes-playlist" if playlist else "--no-playlist"]
    if browser != "none":
        cmd += ["--cookies-from-browser", browser]
    cookie_file = None
    try:
        cmd, cookie_file = cookies.prepare(cmd + ["--", url], url)
        r = run_hidden(cmd, timeout=180)
    except subprocess.TimeoutExpired:
        return None, "Timed out while reading the link."
    except OSError as e:
        return None, str(e)
    finally:
        cookies.discard(cookie_file)
    if r.returncode == 0 and r.stdout.strip():
        try:
            return json.loads(r.stdout), None
        except ValueError:
            pass
    errors = [ln[7:] for ln in r.stderr.splitlines() if ln.startswith("ERROR: ")]
    return None, (cookies.explain(errors[-1], url) if errors else "Could not read this link.")


def human_size(n):
    if not n:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def human_duration(sec):
    if not sec:
        return ""
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def human_count(n):
    if n is None:
        return ""
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            return f"{n / div:.1f}{suffix}".replace(".0", "")
    return str(n)


def format_size(f, duration):
    size = f.get("filesize") or f.get("filesize_approx")
    if not size and f.get("tbr") and duration:
        size = f["tbr"] * 1000 / 8 * duration
    return size or 0


def _codec(c):
    return (c or "").split(".")[0]


def video_formats(info):
    """[(label, format_id, size, has_audio)] best first, de-duplicated."""
    dur = info.get("duration")
    fmts = [f for f in info.get("formats") or []
            if f.get("vcodec") not in (None, "none") and f.get("height") and f.get("ext") != "mhtml"]
    if any(not f.get("protocol", "").startswith("m3u8") for f in fmts):
        fmts = [f for f in fmts if not f.get("protocol", "").startswith("m3u8")]
    best = {}
    for f in fmts:
        fps = round(f.get("fps") or 0)
        key = (f["height"], fps, f.get("ext"), _codec(f.get("vcodec")), f.get("acodec") not in (None, "none"))
        if key not in best or (f.get("tbr") or 0) > (best[key].get("tbr") or 0):
            best[key] = f
    out = []
    for f in sorted(best.values(), key=lambda f: (f["height"], f.get("fps") or 0, f.get("tbr") or 0),
                    reverse=True):
        fps = round(f.get("fps") or 0)
        size = format_size(f, dur)
        has_audio = f.get("acodec") not in (None, "none")
        parts = [f"{f['height']}p" + (f" {fps}fps" if fps else ""), f"{f.get('ext')} ({_codec(f.get('vcodec'))})"]
        if has_audio:
            parts.append("with audio")
        if size:
            parts.append(human_size(size))
        out.append((" · ".join(parts), f["format_id"], size, has_audio))
    return out


def audio_formats(info):
    dur = info.get("duration")
    fmts = [f for f in info.get("formats") or []
            if f.get("vcodec") in (None, "none") and f.get("acodec") not in (None, "none")]
    if any(not f.get("protocol", "").startswith("m3u8") for f in fmts):
        fmts = [f for f in fmts if not f.get("protocol", "").startswith("m3u8")]
    out, seen = [], set()
    for f in sorted(fmts, key=lambda f: f.get("abr") or f.get("tbr") or 0, reverse=True):
        abr = f.get("abr") or f.get("tbr") or 0
        size = format_size(f, dur)
        parts = [f"{abr:.0f} kbps" if abr else (f.get("format_note") or f["format_id"]),
                 f"{f.get('ext')} ({_codec(f.get('acodec'))})"]
        if f.get("language"):
            parts.append(f["language"])
        if size:
            parts.append(human_size(size))
        label = " · ".join(parts)
        if label in seen:
            continue
        seen.add(label)
        out.append((label, f["format_id"], size))
    return out


def default_size(info):
    """Size of yt-dlp's default choice (requested_formats in -J output)."""
    dur = info.get("duration")
    req = info.get("requested_formats") or ([info] if info.get("format_id") else [])
    return sum(format_size(f, dur) for f in req)


def subtitle_choices(info):
    """[(label, code)] of manually uploaded subtitles."""
    subs = info.get("subtitles") or {}
    out = []
    for code, tracks in subs.items():
        if code == "live_chat":
            continue
        name = (tracks[0].get("name") if tracks else None) or code
        out.append((f"{name} ({code})", code))
    return sorted(out)


# ---------------------------------------------------------------- download queue

DEST_RES = [
    re.compile(r'^\[(?:download|ExtractAudio|VideoConvertor|VideoRemuxer)\] Destination: (.+)$'),
    re.compile(r'^\[Merger\] Merging formats into "(.+)"$'),
    re.compile(r'^\[download\] (.+) has already been downloaded$'),
]
ITEM_RE = re.compile(r"^\[download\] Downloading (?:item|video) (\d+) of (\d+)")
FORMATS_RE = re.compile(r"^\[info\] .+: Downloading \d+ format\(s\): (\S+)")
PP_NAMES = {"Merger": "Merging", "ExtractAudio": "Converting audio", "EmbedThumbnail": "Embedding thumbnail",
            "FFmpegMetadata": "Writing metadata", "FFmpegEmbedSubtitle": "Embedding subtitles",
            "SponsorBlock": "Removing sponsors", "ModifyChapters": "Cutting segments"}


def _na(v):
    v = (v or "").strip()
    return "" if v in ("NA", "N/A", "None", "none") else v


class Job:
    _ids = itertools.count(1)

    def __init__(self, url, cmd, title=None, thumbnail=None, quality="", output_dir=""):
        self.id = next(self._ids)
        self.url, self.cmd = url, cmd
        self.title = title or url
        self.thumbnail = thumbnail
        self.quality = quality
        self.output_dir = output_dir
        self.state = "queued"  # queued | running | paused | done | failed | cancelled
        self.percent = 0.0
        self.downloaded = self.total = self.speed = self.eta = ""
        self.stage = ""
        self.part = ""
        self.multi_part = False
        self.item = ""
        self.filepath = None
        self.error = ""
        self.log = []
        self.proc = None
        self.stop_reason = None
        self.created = time.time()
        self.finished = None

    def parse(self, line):
        if line.startswith("__FK__ "):
            p = line[7:].split("|", 11)
            if len(p) < 12:
                return
            status, pct, done, total, est, speed, eta, _fid, height, fps, vcodec = (s.strip() for s in p[:11])
            title, _, thumb = p[11].rpartition("|")
            try:
                self.percent = float(pct.rstrip("%"))
            except ValueError:
                pass
            self.downloaded = _na(done)
            self.total = _na(total) or (("~" + _na(est)) if _na(est) else "")
            self.speed = _na(speed) if status == "downloading" else ""
            self.eta = _na(eta) if status == "downloading" else ""
            is_video = _na(vcodec) != "" and _na(height) != ""
            self.part = "Video" if is_video else "Audio"
            title = _json_str(title)
            if _na(title):
                self.title = title.strip()
            if _na(thumb):
                self.thumbnail = thumb.strip()
            if is_video:  # show the real resolution being downloaded
                fps_txt = _na(fps)
                try:
                    fps_n = round(float(fps_txt)) if fps_txt else 0
                except ValueError:
                    fps_n = 0
                self.quality = f"{height}p" + (f" {fps_n}fps" if fps_n > 30 else "")
            self.stage = ""
            return
        if line.startswith("__FKPP__ "):
            status, _, pp = line[9:].partition("|")
            if status.strip() == "started" and pp.strip() in PP_NAMES:
                self.stage = PP_NAMES[pp.strip()]
                self.speed = self.eta = ""
            return
        self.log.append(line)
        if len(self.log) > 3000:
            del self.log[:1000]
        for rx in DEST_RES:
            m = rx.match(line)
            if m:
                self.filepath = m.group(1).strip().strip('"')
                break
        m = ITEM_RE.match(line)
        if m:
            self.item = f"{m.group(1)}/{m.group(2)}"
        m = FORMATS_RE.match(line)
        if m:
            self.multi_part = "+" in m.group(1)
        if line.startswith("ERROR: "):
            self.error = cookies.explain(line[7:], self.url)


def _json_str(text):
    """Decode a %(field)j value; fall back to the raw text."""
    try:
        value = json.loads(text)
    except ValueError:
        return text
    return value if isinstance(value, str) else ""


class DownloadManager:
    """All state changes happen on the UI thread; worker threads only post
    ("line", job, text) and ("exit", job, returncode) through `post`."""

    def __init__(self, post):
        self.post = post
        self.jobs = []
        self.concurrency = 2

    def active(self):
        return [j for j in self.jobs if j.state in ("queued", "running", "paused")]

    def running(self):
        return [j for j in self.jobs if j.state == "running"]

    def add(self, job):
        self.jobs.append(job)
        self.pump()

    def pump(self):
        free = self.concurrency - len(self.running())
        for job in self.jobs:
            if free <= 0:
                break
            if job.state == "queued":
                self._start(job)
                free -= 1

    def _start(self, job):
        job.state = "running"
        job.stop_reason = None
        job.error = ""
        job.stage = "Starting"
        threading.Thread(target=self._worker, args=(job,), daemon=True).start()

    def _worker(self, job):
        rc = -1
        cookie_file = None
        try:
            cmd, cookie_file = cookies.prepare(job.cmd, job.url)
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
            job.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=NO_WINDOW, env=env)
            for line in job.proc.stdout:
                self.post(("line", job, line.rstrip("\r\n")))
            rc = job.proc.wait()
        except Exception as e:  # noqa: BLE001 - report anything in the job log
            self.post(("line", job, f"ERROR: {e}"))
        finally:
            cookies.discard(cookie_file)
        self.post(("exit", job, rc))

    def handle_exit(self, job, rc):
        job.proc = None
        if job.stop_reason == "pause":
            job.state = "paused"
        elif job.stop_reason == "cancel":
            job.state = "cancelled"
        elif rc == 0:
            job.state = "done"
            job.percent = 100.0
            job.finished = time.time()
        else:
            job.state = "failed"
            job.error = job.error or f"yt-dlp exited with code {rc}"
        job.stage = job.speed = job.eta = ""
        self.pump()

    def pause(self, job):
        if job.state == "running":
            job.stop_reason = "pause"
            kill_tree(job.proc)

    def resume(self, job):
        if job.state in ("paused", "failed", "cancelled"):
            job.state = "queued"
            job.stop_reason = None
            self.pump()

    def cancel(self, job):
        if job.state == "running":
            job.stop_reason = "cancel"
            kill_tree(job.proc)
        elif job.state in ("queued", "paused"):
            job.state = "cancelled"

    def remove(self, job):
        if job.state != "running" and job in self.jobs:
            self.jobs.remove(job)

    def stop_all(self):
        for job in self.running():
            job.stop_reason = "cancel"
            kill_tree(job.proc)
        cookies.cleanup(0)
