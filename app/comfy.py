"""Thin client for a running ComfyUI server.

Uses only ComfyUI's own HTTP/WebSocket API:
  GET  /system_stats, /object_info, /history/{id}, /view, /queue
  POST /prompt, /upload/image, /interrupt, /queue (delete)
  WS   /ws?clientId=...
"""
import json
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlparse

import httpx

try:
    import websocket  # websocket-client
except Exception:  # pragma: no cover - optional
    websocket = None


class ComfyError(RuntimeError):
    pass


class Comfy:
    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.client_id = "chmlab-" + uuid.uuid4().hex[:8]
        self.http = httpx.Client(timeout=httpx.Timeout(30.0, read=120.0))
        self._object_info = None
        self._oi_time = 0
        self._listeners = []
        self._ws_thread = None
        self._ws_stop = threading.Event()

    # ---------- basic HTTP ----------
    def _get(self, path, **params):
        r = self.http.get(self.base + path, params=params or None)
        r.raise_for_status()
        return r.json()

    def alive(self):
        try:
            self._get("/system_stats")
            return True
        except Exception:
            return False

    def system_stats(self):
        return self._get("/system_stats")

    def object_info(self, refresh=False):
        """All node definitions. Cached for 5 minutes (it is large)."""
        if refresh or self._object_info is None or time.time() - self._oi_time > 300:
            self._object_info = self._get("/object_info")
            self._oi_time = time.time()
        return self._object_info

    def has_node(self, class_type):
        try:
            return class_type in self.object_info()
        except Exception:
            return False

    def node_inputs(self, class_type):
        """{'required': {...}, 'optional': {...}} for one node, or {}."""
        info = self.object_info().get(class_type) or {}
        return info.get("input", {}) or {}

    def accepts(self, class_type, name):
        """Does a node accept this input name (also handles dynamic 'group.item_N' names)?"""
        ins = self.node_inputs(class_type)
        names = set(ins.get("required", {})) | set(ins.get("optional", {}))
        if name in names:
            return True
        group = name.split(".")[0]
        return group in names or any(n.startswith(group) for n in names)

    def choices(self, class_type, input_name):
        """The file list a loader offers, e.g. UNETLoader.unet_name."""
        ins = self.node_inputs(class_type)
        spec = ins.get("required", {}).get(input_name) or ins.get("optional", {}).get(input_name)
        if not spec:
            return []
        first = spec[0]
        if isinstance(first, list):
            return first
        if len(spec) > 1 and isinstance(spec[1], dict):
            opts = spec[1].get("options", [])
            # COMBO -> list of names; DynamicCombo -> list of {"key": name, "inputs": ...}
            return [o.get("key") if isinstance(o, dict) else o for o in opts if o is not None]
        return []

    # ---------- files ----------
    def upload(self, path, name=None):
        """Upload any input file (image/video/audio) into ComfyUI's input folder."""
        path = Path(path)
        name = name or path.name
        with open(path, "rb") as f:
            r = self.http.post(
                self.base + "/upload/image",
                files={"image": (name, f, "application/octet-stream")},
                data={"type": "input", "overwrite": "true"},
            )
        r.raise_for_status()
        info = r.json()
        sub = info.get("subfolder") or ""
        return f"{sub}/{info['name']}" if sub else info["name"]

    def download(self, filename, subfolder, ftype, dest):
        q = urlencode({"filename": filename, "subfolder": subfolder or "", "type": ftype or "output"})
        with self.http.stream("GET", f"{self.base}/view?{q}") as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return dest

    # ---------- queue ----------
    def queue_prompt(self, graph):
        r = self.http.post(self.base + "/prompt", json={"prompt": graph, "client_id": self.client_id})
        if r.status_code != 200:
            try:
                body = r.json()
            except Exception:
                body = {"error": r.text}
            raise ComfyError(_explain_error(body))
        return r.json()["prompt_id"]

    def history(self, prompt_id):
        data = self._get(f"/history/{prompt_id}")
        return data.get(prompt_id)

    def queue_state(self):
        return self._get("/queue")

    def interrupt(self):
        self.http.post(self.base + "/interrupt", json={})

    def cancel(self, prompt_id):
        self.http.post(self.base + "/queue", json={"delete": [prompt_id]})

    # ---------- websocket progress ----------
    def on_event(self, fn):
        self._listeners.append(fn)

    def start_ws(self):
        if websocket is None or (self._ws_thread and self._ws_thread.is_alive()):
            return
        self._ws_stop.clear()
        self._ws_thread = threading.Thread(target=self._ws_loop, daemon=True)
        self._ws_thread.start()

    def _ws_loop(self):
        u = urlparse(self.base)
        scheme = "wss" if u.scheme == "https" else "ws"
        url = f"{scheme}://{u.netloc}/ws?clientId={self.client_id}"
        while not self._ws_stop.is_set():
            try:
                ws = websocket.create_connection(url, timeout=10)
                ws.settimeout(30)
                while not self._ws_stop.is_set():
                    try:
                        msg = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        continue
                    if isinstance(msg, (bytes, bytearray)):
                        continue  # binary previews
                    try:
                        evt = json.loads(msg)
                    except Exception:
                        continue
                    for fn in list(self._listeners):
                        try:
                            fn(evt)
                        except Exception:
                            pass
            except Exception:
                time.sleep(3)  # ComfyUI not up yet / restarted

    def stop_ws(self):
        self._ws_stop.set()


def _explain_error(body):
    """Turn ComfyUI's /prompt error JSON into one readable line."""
    parts = []
    err = body.get("error")
    if isinstance(err, dict):
        parts.append(err.get("message", ""))
        if err.get("details"):
            parts.append(err["details"])
    elif err:
        parts.append(str(err))
    for node_id, ne in (body.get("node_errors") or {}).items():
        for e in ne.get("errors", []):
            parts.append(f"[{ne.get('class_type', node_id)}] {e.get('message','')}: {e.get('details','')}")
    return " | ".join(p for p in parts if p) or "ComfyUI rejected the workflow"


def outputs_of(history_entry):
    """Every saved file (video/image/audio) listed in a /history entry."""
    files = []
    for node_out in (history_entry or {}).get("outputs", {}).values():
        for key, items in node_out.items():
            if not isinstance(items, list):
                continue
            for it in items:
                if isinstance(it, dict) and it.get("filename"):
                    files.append({**it, "key": key})
    return files
