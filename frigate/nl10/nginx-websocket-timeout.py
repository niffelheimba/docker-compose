#!/usr/bin/env python3
"""Bound slow browser sends without changing media-stream proxy timeouts."""
import argparse
import re
from pathlib import Path

def apply(conf_dir: Path) -> None:
    nginx_path = conf_dir / "nginx.conf"
    proxy_path = conf_dir / "proxy.conf"
    websocket_path = conf_dir / "proxy-websocket.conf"
    nginx = nginx_path.read_text()
    proxy = proxy_path.read_text()
    locations = list(re.finditer(r"(?m)^\s*location /ws \{\s*\n(?P<body>[^{}]*)\}", nginx))
    if len(locations) != 1:
        raise RuntimeError("Expected exactly one /ws location; refusing to change nginx")
    location = locations[0]
    body = location.group("body")
    includes = list(re.finditer(r"(?m)^(?P<indent>[ \t]*)include proxy(?:-websocket)?\.conf;[ \t]*$", body))
    if len(includes) != 1:
        raise RuntimeError("Expected exactly one proxy include in /ws")
    websocket_proxy, count = re.subn(
        r"(?m)^send_timeout\s+[^;]+;",
        "# A slow browser must not block Frigate's shared IPC dispatcher.\nsend_timeout 30s;",
        proxy,
    )
    if count != 1:
        raise RuntimeError("Expected exactly one send_timeout in upstream proxy.conf")
    include = includes[0]
    body = body[:include.start()] + include.group("indent") + "include proxy-websocket.conf;" + body[include.end():]
    updated = nginx[:location.start("body")] + body + nginx[location.end("body"):]
    # Validate both inputs before writing; all other locations keep proxy.conf.
    if not websocket_path.exists() or websocket_path.read_text() != websocket_proxy:
        websocket_path.write_text(websocket_proxy)
    if updated != nginx:
        nginx_path.write_text(updated)
    print("Frigate /ws send_timeout=30s; other proxy locations unchanged")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--conf-dir", type=Path, default=Path("/usr/local/nginx/conf"))
    apply(parser.parse_args().conf_dir)
