#!/usr/bin/env python3
"""Package a local Orsay widget and serve it and diagnostic videos."""
import argparse
import datetime
import functools
import http.server
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from media import generate_media, NASA_URL

ROOT = Path(__file__).resolve().parent
NASA_RELAY_PATH = "/media/nasa-moon.mp4"


def cache_nasa(path, source=NASA_URL):
    """Download the exact original once; atomic publish, no partial reads."""
    path = Path(path)
    if path.is_file() and path.stat().st_size > 0:
        print("NASA CACHE: using", path, "(" + str(path.stat().st_size) + " bytes)", flush=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".part")
    started = time.monotonic()
    try:
        with urlopen(Request(source, headers={"Accept-Encoding": "identity",
                                              "User-Agent": "Samsung-Superapp-LAN/1.130"}), timeout=60) as response:
            expected = response.headers.get("Content-Length")
            if response.status != 200:
                raise RuntimeError("Unexpected NASA HTTP status %s" % response.status)
            if response.headers.get("Content-Type", "").lower().startswith("text/"):
                raise RuntimeError("NASA returned text instead of video")
            count, next_report = 0, 5 * 1024 * 1024
            with temp.open("wb") as file:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    file.write(chunk)
                    count += len(chunk)
                    if count >= next_report:
                        print("NASA CACHE: %.1f MiB downloaded (%.2f MiB/s)" %
                              (count / 2**20, count / 2**20 / max(0.001, time.monotonic()-started)), flush=True)
                        next_report = count + 5 * 1024 * 1024
            if not count or (expected is not None and count != int(expected)):
                raise RuntimeError("Incomplete NASA download: %s / %s bytes" % (count, expected))
        temp.replace(path)
        print("NASA CACHE: ready, %s bytes in %.1fs" % (count, time.monotonic()-started), flush=True)
    finally:
        if temp.exists():
            temp.unlink()


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Single HTTP byte ranges for old TV players and seek requests."""
    nasa_url = NASA_URL
    nasa_cache = False

    def do_HEAD(self):
        if urlparse(self.path).path == NASA_RELAY_PATH:
            if self.nasa_cache:
                print("NASA CACHE: HEAD", self.headers.get("Range", "full"), flush=True)
            else:
                return self.relay_nasa("HEAD")
        return super().do_HEAD()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == NASA_RELAY_PATH:
            if self.nasa_cache:
                print("NASA CACHE: GET", self.headers.get("Range", "full"), flush=True)
            else:
                return self.relay_nasa("GET")
        if parsed.path == "/diagnostic":
            event = parse_qs(parsed.query).get("event", [""])[0]
            print("TV DIAG:", repr(event[:1000]), flush=True)
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

    def relay_nasa(self, method):
        # Fixed allowlisted provider URL only: never accept an upstream URL from a client.
        # urllib validates the upstream HTTPS certificate by default.
        headers = {"Accept-Encoding": "identity", "User-Agent": "Samsung-Superapp-LAN/1.130"}
        for name in ("Range", "If-Range"):
            value = self.headers.get(name)
            if value:
                if name == "Range" and not re.fullmatch(r"bytes=(?:\d+-\d*|-\d+)", value):
                    self.send_error(400, "Unsupported range")
                    return
                headers[name] = value
        try:
            upstream = urlopen(Request(self.nasa_url, headers=headers, method=method), timeout=30)
        except HTTPError as error:
            upstream = error
        except (URLError, OSError) as error:
            print("NASA RELAY: connection failed:", repr(error), flush=True)
            self.send_error(502, "NASA upstream connection failed")
            return
        with upstream:
            status = upstream.status
            print("NASA RELAY:", method, headers.get("Range", "full"), "->", status,
                  upstream.headers.get("Content-Range", ""), flush=True)
            if status not in (200, 206, 416):
                self.send_error(502, "NASA upstream returned %s" % status)
                return
            self.send_response(status)
            # M4V is an MP4-family container; give the legacy player a familiar MIME type.
            self.send_header("Content-Type", "video/mp4")
            for name in ("Content-Length", "Content-Range", "ETag", "Last-Modified"):
                value = upstream.headers.get(name)
                if value is not None:
                    self.send_header(name, value)
            self.end_headers()
            if method == "GET":
                try:
                    shutil.copyfileobj(upstream, self.wfile, length=65536)
                except (BrokenPipeError, ConnectionResetError):
                    print("NASA RELAY: TV closed connection", flush=True)
                except OSError as error:
                    print("NASA RELAY: stream interrupted:", repr(error), flush=True)

    def send_head(self):
        self._remaining = None
        header = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not header or not os.path.isfile(path):
            return super().send_head()
        try:
            file = open(path, "rb")
        except OSError:
            self.send_error(404)
            return None
        length = os.fstat(file.fileno()).st_size
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
        if not match or not any(match.groups()) or length == 0:
            start, end = length, length
        elif not match[1]:
            start, end = max(0, length - int(match[2])), length - 1
        else:
            start = int(match[1])
            end = min(int(match[2]), length - 1) if match[2] else length - 1
        if start >= length or end < start:
            file.close()
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % length)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        self._remaining = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Length", str(self._remaining))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, length))
        self.end_headers()
        file.seek(start)
        return file

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def copyfile(self, source, outputfile):
        if self._remaining is None:
            shutil.copyfileobj(source, outputfile)
            return
        while self._remaining:
            data = source.read(min(self._remaining, 65536))
            if not data:
                break
            outputfile.write(data)
            self._remaining -= len(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip", type=ipaddress.IPv4Address, help="Your computer's LAN IP")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--build-only", action="store_true")
    nasa_mode = parser.add_mutually_exclusive_group()
    nasa_mode.add_argument("--nasa-direct", action="store_true", help="Bypass LAN relay and test the original HTTPS URL")
    nasa_mode.add_argument("--nasa-cache", action="store_true", help="Download the original once and serve from LAN storage")
    parser.add_argument("--skip-media", action="store_true", help="Use previously generated clips (or package only)")
    args = parser.parse_args()
    app = ROOT / "app"
    config = ET.parse(app / "config.xml").getroot()
    version = config.findtext("ver")
    name = config.findtext("widgetname")
    if not version or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        parser.error("Invalid widget version")
    dist = ROOT / "dist"
    widget_dir = dist / "Widget"
    widget_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_media:
        generate_media(dist / "media")
    if args.nasa_cache:
        cache_nasa(dist / NASA_RELAY_PATH.lstrip("/"))
    package = widget_dir / ("HelloTV_%s_Europe_%s.zip" % (version, datetime.date.today().strftime("%Y%m%d")))
    host = str(args.ip) + ((":%d" % args.port) if args.port != 80 else "")
    nasa_playback_url = NASA_URL if args.nasa_direct else "http://" + host + NASA_RELAY_PATH
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(app).as_posix())
        z.writestr("runtime-config.js", "window.SUPERAPP_MEDIA = " + json.dumps("http://" + host + "/media/") + ";\n" + "window.SUPERAPP_NASA_URL = " + json.dumps(nasa_playback_url) + ";\n")
    response = ET.Element("rsp", {"stat": "ok"})
    widget = ET.SubElement(ET.SubElement(response, "list"), "widget", {"id": "HelloTV"})
    ET.SubElement(widget, "title").text = name
    ET.SubElement(widget, "compression", {"type": "zip", "size": str(package.stat().st_size)})
    ET.SubElement(widget, "description").text = "Playback diagnostics"
    ET.SubElement(widget, "download").text = "http://" + host + "/Widget/" + package.name
    ET.ElementTree(response).write(dist / "widgetlist.xml", encoding="utf-8", xml_declaration=True)
    print("Built:", package)
    print("Manifest: http://" + host + "/widgetlist.xml", flush=True)
    print("NASA playback:", nasa_playback_url, flush=True)
    if args.build_only:
        return
    RangeHandler.nasa_cache = args.nasa_cache
    handler = functools.partial(RangeHandler, directory=str(dist))
    with http.server.ThreadingHTTPServer((str(args.ip), args.port), handler) as server:
        print("TV: enter IP", args.ip, "then Start App Sync. Keep this server running during playback.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
