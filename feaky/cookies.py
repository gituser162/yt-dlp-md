"""Cookies from logging in (login.py) or pasted in Settings.

They work like a password, so they are stored encrypted for the current Windows user (DPAPI)
and only reach yt-dlp through a short-lived file holding the cookies of the site in question.
"""

import ctypes
import datetime
import json
import os
import re
import shutil
import tempfile
import time
from urllib.parse import urlsplit

from . import core as C

# Plain name=value text doesn't say which site it is from; these login cookies give it away.
SITE_MARKERS = [({"LOGIN_INFO", "SAPISID", "__Secure-3PSID"}, ".youtube.com"), ({"auth_token"}, ".x.com"),
                ({"sid_tt", "tt_chain_token", "tt_csrf_token"}, ".tiktok.com"), ({"c_user"}, ".facebook.com"),
                ({"sessionid"}, ".instagram.com")]
ALIASES = {"youtu.be": "youtube.com", "instagr.am": "instagram.com", "twitter.com": "x.com",
           "fb.watch": "facebook.com"}


def _store_path():
    return os.path.join(C.CONFIG_DIR, "cookies.dat")


def temp_dir():
    path = os.path.join(C.CONFIG_DIR, "tmp")
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------- reading pasted text

def _guess_domain(names):
    names = set(names)
    for markers, domain in SITE_MARKERS:
        if markers & names:
            return domain
    raise ValueError("Can't tell which site these cookies are from. Paste a cookies.txt file instead.")


def _cookie(domain, name, value, path="/", secure=True, expires=0, host_only=False):
    domain, name, value = str(domain).strip().lower(), str(name).strip(), str(value).strip()
    path = str(path or "/")
    if not name or not domain or re.search(r"[\t\r\n]", domain + name + value + path):
        return None
    if not host_only and not domain.startswith("."):
        domain = "." + domain
    try:
        expires = max(0, int(float(expires or 0)))
    except (TypeError, ValueError, OverflowError):
        expires = 0
    return {"domain": domain, "name": name, "value": value, "path": path,
            "secure": bool(secure), "expires": expires}


def _from_json(text):
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("cookies", [data])
    if not isinstance(data, list):
        return []
    data = [c for c in data if isinstance(c, dict) and c.get("name")]
    fallback = "" if all(c.get("domain") for c in data) else _guess_domain(c["name"] for c in data)
    return [_cookie(c.get("domain") or fallback, c["name"], c.get("value", ""), c.get("path"),
                    c.get("secure", True), c.get("expirationDate") or c.get("expires"),
                    bool(c.get("hostOnly")))
            for c in data]


def _from_lines(text):
    """cookies.txt lines, or rows copied from the browser's developer tools."""
    out = []
    for line in text.splitlines():
        line = line.strip("\r\n ")
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_"):]
        if not line or line.startswith("#"):
            continue
        p = line.split("\t") if "\t" in line else line.split(None, 6)
        if len(p) >= 6 and p[1].upper() in ("TRUE", "FALSE") and p[3].upper() in ("TRUE", "FALSE"):
            out.append(_cookie(p[0], p[5], p[6] if len(p) > 6 else "", p[2], p[3].upper() == "TRUE",
                               p[4], not p[0].startswith(".")))
        elif "\t" in line and len(p) >= 4 and "." in p[2] and p[3].startswith("/"):
            expires = 0
            try:
                expires = datetime.datetime.fromisoformat(p[4].replace("Z", "+00:00")).timestamp()
            except (IndexError, ValueError):
                pass  # "Session"
            out.append(_cookie(p[2], p[0], p[1], p[3], True, expires, not p[2].startswith(".")))
    return out


def _from_header(text):
    """`name=value; name2=value2`, or just the value of Instagram's sessionid."""
    text = re.sub(r"^\s*cookie:\s*", "", text, flags=re.I).strip().strip("'\"")
    if re.fullmatch(r"\d+(%3A|:)[^\s;=]+", text, re.I):
        text = "sessionid=" + text
    out = []
    for part in re.split(r"[;\r\n]+", text):
        if not part.strip():
            continue
        name, eq, value = part.strip().partition("=")
        if not eq or not re.fullmatch(r"[\w.\-]+", name):
            return []  # ordinary text, not cookies
        out.append((name, value))
    if not out:
        return []
    domain = _guess_domain(n for n, _v in out)
    return [_cookie(domain, n, v) for n, v in out]


def parse(text):
    """Cookies found in pasted text. Raises ValueError with a message for the user."""
    text = text.strip().lstrip("\ufeff")
    if not text:
        raise ValueError("Paste your cookies first.")
    found = []
    if text[0] in "[{":
        try:
            found = _from_json(text)
        except json.JSONDecodeError:
            raise ValueError("The cookies look cut off. Copy all of them and paste again.") from None
    found = [c for c in (found or _from_lines(text) or _from_header(text)) if c]
    if not found:
        raise ValueError("That doesn't look like cookies.")
    found = [c for c in found if not _expired(c)]
    if not found:
        raise ValueError("These cookies have expired. Log in again and copy new ones.")
    insta = [c for c in found if _matches(c["domain"], "instagram.com")]
    if insta and not any(c["name"] == "sessionid" and c["value"] for c in insta):
        raise ValueError("The sessionid cookie is missing. Log in to Instagram, then copy the cookies again.")
    return found


def from_browser(raw, site):
    """The site's cookies from a DevTools Storage.getCookies reply."""
    found = [_cookie(c["domain"], c["name"], c["value"], c["path"], c["secure"], c.get("expires"),
                     not c["domain"].startswith("."))
             for c in raw if _matches(c["domain"], site)]
    return [c for c in found if c and not _expired(c)]


# ---------------------------------------------------------------- encrypted storage

class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, encrypt):
    if os.name != "nt":
        return data
    crypt32, kernel32 = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):  # 1 = no UI
        raise OSError("Windows could not encrypt or decrypt the cookies")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        kernel32.LocalFree(dst.data)


def load():
    try:
        with open(_store_path(), "rb") as f:
            cookies = json.loads(_dpapi(f.read(), False))
        return [c for c in cookies if not _expired(c)]
    except (OSError, ValueError):
        return []


def _save(cookies):
    os.makedirs(C.CONFIG_DIR, exist_ok=True)
    tmp = _store_path() + ".tmp"
    with open(tmp, "wb") as f:
        f.write(_dpapi(json.dumps(cookies).encode(), True))
    os.replace(tmp, _store_path())


def add(text):
    """Save pasted cookies, replacing older ones of the same sites. Returns the site names."""
    return save_new(parse(text))


def save_new(new):
    names = {_site(c) for c in new}
    _save([c for c in load() if _site(c) not in names] + new)
    return sorted(names)


def clear():
    try:
        os.remove(_store_path())
    except FileNotFoundError:
        pass


def sites():
    return sorted({_site(c) for c in load()})


# ---------------------------------------------------------------- using them

def _expired(c):
    return bool(c["expires"]) and c["expires"] < time.time()


def _site(c):
    return re.sub(r"^www\.", "", c["domain"].lstrip("."))


def host_of(url):
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return ALIASES.get(re.sub(r"^www\.", "", host), host)


def _matches(domain, host):
    """True if a cookie domain and a host belong together (either may be the subdomain)."""
    a, b = (ALIASES.get(d, d) for d in (re.sub(r"^www\.", "", x.lstrip(".")) for x in (domain, host)))
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def for_url(url):
    host = host_of(url)
    return [c for c in load() if _matches(c["domain"], host)]


def prepare(cmd, url):
    """Returns (command, temp file or None). Saved cookies for this site take the place of
    --cookies-from-browser. yt-dlp writes to the file, so every run gets its own; pass it
    to discard() afterwards."""
    cookies = for_url(url)
    if not cookies:
        return cmd, None
    fd, path = tempfile.mkstemp(suffix=".txt", dir=temp_dir())
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Netscape HTTP Cookie File\n")
        for c in cookies:
            f.write("\t".join([c["domain"], "TRUE" if c["domain"].startswith(".") else "FALSE", c["path"],
                               "TRUE" if c["secure"] else "FALSE", str(c["expires"]), c["name"],
                               c["value"]]) + "\n")
    cmd = list(cmd)
    if "--cookies-from-browser" in cmd:
        i = cmd.index("--cookies-from-browser")
        del cmd[i:i + 2]
    return [cmd[0], "--cookies", path, *cmd[1:]], path


def discard(path):
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def discard_dir(path):
    """Delete a login window's browser profile. The browser may hold its files for a moment."""
    for _ in range(20):
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return
        time.sleep(0.25)


def cleanup(min_age=60):
    """Delete temp files left behind, e.g. after a crash."""
    try:
        for name in os.listdir(temp_dir()):
            path = os.path.join(temp_dir(), name)
            if time.time() - os.path.getmtime(path) < min_age:
                continue
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                discard(path)
    except OSError:
        pass


def explain(error, url):
    """Replace login errors with what to do about them."""
    if _matches("instagram.com", host_of(url)) and re.search(
            r"log.?in|cookies|private|empty media|not available|unavailable|rate.?limit|parse JSON", error, re.I):
        if for_url(url):
            return "Instagram refused. Check that your account can see it, or log in again in Settings → Cookies."
        return "Instagram wants a login. Log in under Settings → Cookies."
    if "--cookies" in error:  # yt-dlp's hint whenever a login could help
        if for_url(url):
            return "The site refused your login. Log in again in Settings → Cookies."
        return "This site wants a login. Log in under Settings → Cookies."
    return error
