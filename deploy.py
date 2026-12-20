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
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import urlparse, parse_qs
from media import generate_media, NASA_URL

ROOT = Path(__file__).resolve().parent


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Single HTTP byte ranges for old TV players and seek requests."""
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/diagnostic":
            event = parse_qs(parsed.query).get("event", [""])[0]
            print("TV DIAG:", repr(event[:1000]), flush=True)
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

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
    package = widget_dir / ("HelloTV_%s_Europe_%s.zip" % (version, datetime.date.today().strftime("%Y%m%d")))
    host = str(args.ip) + ((":%d" % args.port) if args.port != 80 else "")
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(app).as_posix())
        z.writestr("runtime-config.js", "window.SUPERAPP_MEDIA = " + json.dumps("http://" + host + "/media/") + ";\n" + "window.SUPERAPP_NASA_URL = " + json.dumps(NASA_URL) + ";\n")
    response = ET.Element("rsp", {"stat": "ok"})
    widget = ET.SubElement(ET.SubElement(response, "list"), "widget", {"id": "HelloTV"})
    ET.SubElement(widget, "title").text = name
    ET.SubElement(widget, "compression", {"type": "zip", "size": str(package.stat().st_size)})
    ET.SubElement(widget, "description").text = "Playback diagnostics"
    ET.SubElement(widget, "download").text = "http://" + host + "/Widget/" + package.name
    ET.ElementTree(response).write(dist / "widgetlist.xml", encoding="utf-8", xml_declaration=True)
    print("Built:", package)
    print("Manifest: http://" + host + "/widgetlist.xml", flush=True)
    if args.build_only:
        return
    handler = functools.partial(RangeHandler, directory=str(dist))
    with http.server.ThreadingHTTPServer((str(args.ip), args.port), handler) as server:
        print("TV: enter IP", args.ip, "then Start App Sync. Keep this server running during playback.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
