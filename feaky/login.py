"""Get cookies by logging in: opens a separate browser window and reads its cookies.

The window is a normal Chrome/Edge/Brave with a new, temporary profile, so the user's own browser
is never touched. Cookies are read through the browser's DevTools connection (a local WebSocket),
which works even though those browsers encrypt their cookie files. Passwords are never seen.
"""

import base64
import http.client
import json
import os
import socket
import struct
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from . import cookies
from . import core as C

# name: (login page, site, cookies that only exist once logged in)
SITES = {
    "Instagram": ("https://www.instagram.com/accounts/login/", "instagram.com", {"sessionid"}),
    "YouTube": ("https://accounts.google.com/ServiceLogin?service=youtube&continue="
                "https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26next%3D%252F",
                "youtube.com", {"LOGIN_INFO"}),
    "X": ("https://x.com/login", "x.com", {"auth_token"}),
    "TikTok": ("https://www.tiktok.com/login", "tiktok.com", {"sessionid"}),
    "Facebook": ("https://www.facebook.com/login", "facebook.com", {"c_user", "xs"}),
}
SETTLE = 4  # seconds to keep the window open after login, so the site can set its last cookies
BROWSER_PATHS = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                 r"BraveSoftware\Brave-Browser\Application\brave.exe"]


def find_browser():
    bases = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return next((p for rel in BROWSER_PATHS for p in (os.path.join(b, rel) for b in bases if b)
                 if os.path.isfile(p)), None)


def site_from_address(text):
    """(login page, site, no known login cookies) for an address typed by the user."""
    text = text.strip()
    url = text if "://" in text else "https://" + text
    host = cookies.host_of(url).removeprefix("www.")
    if urlsplit(url).scheme not in ("http", "https") or "." not in host or " " in text:
        raise ValueError("That is not a website address.")
    return url, host, set()


class _DevTools:
    """Just enough of a WebSocket client to send commands to the browser."""

    def __init__(self, port):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/json/version")
            path = urlsplit(json.loads(conn.getresponse().read())["webSocketDebuggerUrl"]).path
        finally:
            conn.close()
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.file = self.sock.makefile("rb")
        self.last_id = 0
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                               "Sec-WebSocket-Version: 13\r\n\r\n").encode())
            if b" 101 " not in self.file.readline():
                raise OSError("The browser refused the connection")
            while self.file.readline() not in (b"\r\n", b""):
                pass
        except OSError:
            self.close()
            raise

    def close(self):
        self.file.close()
        self.sock.close()

    def _send(self, opcode, data):
        size = len(data)
        head = bytes([0x80 | opcode])
        head += bytes([0x80 | size]) if size < 126 else struct.pack("!BH", 0x80 | 126, size)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, size):
        data = self.file.read(size)
        if len(data) < size:
            raise ConnectionError("The browser was closed")
        return data

    def _receive(self):
        message = b""
        while True:
            first, size = self._read(2)
            if size == 126:
                size = struct.unpack("!H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack("!Q", self._read(8))[0]
            data, opcode = self._read(size), first & 0x0F
            if opcode == 8:
                raise ConnectionError("The browser was closed")
            if opcode == 9:
                self._send(10, data)
            elif opcode in (0, 1):
                message += data
                if first & 0x80:
                    return json.loads(message)

    def call(self, method):
        self.last_id += 1
        self._send(1, json.dumps({"id": self.last_id, "method": method}).encode())
        while True:
            reply = self._receive()
            if reply.get("id") == self.last_id:
                if "error" in reply:
                    raise OSError(reply["error"].get("message", "Browser error"))
                return reply["result"]


class Login:
    """One login window. run() blocks, so call it from a worker thread."""

    def __init__(self, url, site, markers):
        self.url, self.site, self.markers = url, site, markers
        self.cancelled = False

    def cancel(self):
        self.cancelled = True

    def run(self):
        """Returns the site's cookies, or [] if the window was closed before logging in."""
        browser = find_browser()
        if not browser:
            raise OSError("Logging in needs Chrome, Edge or Brave. Paste your cookies instead.")
        profile = tempfile.mkdtemp(prefix="login-", dir=cookies.temp_dir())
        proc = tools = None
        try:
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            proc = subprocess.Popen(
                [browser, f"--user-data-dir={profile}", f"--remote-debugging-port={port}",
                 "--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-extensions",
                 "--disable-background-mode", "--disable-features=msImplicitSignin",
                 "--window-size=1000,800", "--new-window", self.url],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tools = self._connect(proc, port)
            return self._wait(tools) if tools else []
        finally:
            if tools:
                try:
                    tools.call("Browser.close")
                except (OSError, ValueError):
                    pass  # already closed
                tools.close()
            if proc:
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    C.kill_tree(proc)
            cookies.discard_dir(profile)

    def _connect(self, proc, port):
        deadline = time.time() + 30
        while not self.cancelled and time.time() < deadline:
            try:
                return _DevTools(port)
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                if proc.poll() is not None:
                    break
                time.sleep(0.3)
        if self.cancelled:
            return None
        raise OSError("Could not open the login window.")

    def _wait(self, tools):
        found, logged_in, opened = [], None, False
        while not self.cancelled:
            try:
                raw = tools.call("Storage.getCookies")["cookies"]
                # The browser keeps running for a moment, or for good, after its last window closes.
                pages = [t for t in tools.call("Target.getTargets")["targetInfos"] if t["type"] == "page"]
            except (OSError, ValueError):
                break  # the user closed the window
            if pages:  # session cookies vanish with the last window, so keep the previous ones then
                found = cookies.from_browser(raw, self.site)
            opened = opened or bool(pages)
            if opened and not pages:
                break
            if self.markers and self.markers <= {c["name"] for c in found if c["value"]}:
                logged_in = logged_in or time.time()
                if time.time() - logged_in >= SETTLE:
                    break
            else:
                logged_in = None
            time.sleep(0.7)
        if self.cancelled or not self.markers <= {c["name"] for c in found if c["value"]}:
            return []
        return found
