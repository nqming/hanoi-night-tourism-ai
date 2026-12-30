"""A headless Chrome or Edge driven over the DevTools protocol, with nothing to install but the browser."""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from websockets.sync.client import connect

_WINDOWS_PATHS = (
    r"Google\Chrome\Application\chrome.exe",
    r"Microsoft\Edge\Application\msedge.exe",
)


def find_browser() -> Optional[str]:
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        for path in _WINDOWS_PATHS:
            full = Path(os.environ.get(base, "")) / path
            if os.environ.get(base) and full.exists():
                return str(full)
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return str(mac) if mac.exists() else None


class Page:
    """One tab. `init_script` runs before the scripts of every page that is opened."""

    def __init__(self, width: int = 1366, height: int = 850, mobile: bool = False, init_script: str = ""):
        self._profile = tempfile.mkdtemp(prefix="hanoi-test-")
        self._process = subprocess.Popen(
            [
                str(find_browser()), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self._profile}",
                "--no-first-run", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                # Edge signs new profiles in to the Windows account; synced extensions then open tabs over the page
                "--disable-extensions", "--disable-sync", "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._id = 0
        self._socket = connect(self._debugger_url(), max_size=None)
        for domain in ("Page", "Runtime"):
            self.command(f"{domain}.enable")
        if init_script:
            self.command("Page.addScriptToEvaluateOnNewDocument", source=init_script)
        self.command("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
        self.resize(width, height, mobile)

    def _debugger_url(self) -> str:
        port_file = Path(self._profile) / "DevToolsActivePort"
        for _ in range(150):
            try:
                port = port_file.read_text().split()[0]
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json") as response:
                    return next(t for t in json.load(response) if t["type"] == "page")["webSocketDebuggerUrl"]
            except (OSError, IndexError, StopIteration):
                time.sleep(0.1)
        raise RuntimeError("the browser did not start")

    def __enter__(self) -> "Page":
        return self

    def __exit__(self, *_exc: Any) -> None:
        try:
            self.command("Browser.close")
        except Exception:  # the connection may close before the answer arrives
            pass
        try:
            self._process.wait(5)
        except subprocess.TimeoutExpired:
            self._process.kill()
        shutil.rmtree(self._profile, ignore_errors=True)

    def command(self, method: str, **params: Any) -> Dict[str, Any]:
        self._id += 1
        self._socket.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            message = json.loads(self._socket.recv(timeout=60))
            if message.get("id") == self._id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']['message']}")
                return message["result"]

    def resize(self, width: int, height: int, mobile: bool = False) -> None:
        self.command("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=mobile)

    def open(self, url: str) -> None:
        self.command("Page.navigate", url="about:blank")  # a change of the hash alone would not reload the page
        self.command("Page.navigate", url=url)

    def js(self, expression: str) -> Any:
        result = self.command("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            raise RuntimeError(details.get("exception", {}).get("description") or details["text"])
        return result["result"].get("value")

    def wait(self, condition: str, seconds: float = 15) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                if self.js(f"!!({condition})"):
                    return True
            except RuntimeError:  # the page is still loading
                pass
            time.sleep(0.1)
        return False

    def click(self, selector: str) -> None:
        """A real mouse click, so a covered or hidden button makes the test fail."""
        found = self.js(
            f"""(async () => {{
              const e = [...document.querySelectorAll({json.dumps(selector)})].find((x) => x.getClientRects().length);
              if (!e) return null;
              e.scrollIntoView({{ block: "center", behavior: "instant" }});
              await new Promise((r) => setTimeout(r, 120));
              const b = e.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2;
              const top = document.elementFromPoint(x, y);
              return [x, y, !!top && (e.contains(top) || top.contains(e))];
            }})()"""
        )
        if not found or not found[2]:
            raise RuntimeError(f"{selector} is {'covered' if found else 'not on the page'}")
        for kind in ("mousePressed", "mouseReleased"):
            self.command("Input.dispatchMouseEvent", type=kind, x=found[0], y=found[1], button="left", clickCount=1)

    def type(self, selector: str, text: str) -> None:
        self.click(selector)
        self.js("document.activeElement.select?.()")
        self.command("Input.insertText", text=text)

    def set(self, element_id: str, value: Any) -> None:
        """For sliders, dates and lists, which cannot be typed into."""
        self.js(
            f"""(() => {{ const e = document.getElementById({json.dumps(element_id)}); e.value = {json.dumps(str(value))};
            for (const kind of ["input", "change"]) e.dispatchEvent(new Event(kind, {{ bubbles: true }})); }})()"""
        )

    def frame_urls(self) -> list:
        """Pages shown inside this one. A frame the browser refused to load is not among them."""
        frames = [f["frame"] for f in self.command("Page.getFrameTree")["frameTree"].get("childFrames", [])]
        return [f["url"] for f in frames if not f.get("unreachableUrl")]

    def photo(self, whole_page: bool = False) -> bytes:
        options: Dict[str, Any] = {}
        if whole_page:
            size = self.js("(({ width, height }) => ({ width, height }))(document.body.getBoundingClientRect())")
            options = {
                "captureBeyondViewport": True,
                "clip": {"x": 0, "y": 0, "width": size["width"], "height": size["height"], "scale": 1},
            }
        return base64.b64decode(self.command("Page.captureScreenshot", format="png", **options)["data"])
