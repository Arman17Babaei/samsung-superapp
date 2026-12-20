#!/usr/bin/env python3
"""Package a local Orsay widget and serve it to the TV."""
import argparse
import datetime
import functools
import http.server
import ipaddress
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip", type=ipaddress.IPv4Address, help="Your computer's LAN IP")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    app = ROOT / "app"
    config = ET.parse(app / "config.xml").getroot()
    version = config.findtext("ver")
    name = config.findtext("widgetname")
    assert version and all(c.isdigit() or c == "." for c in version)
    dist = ROOT / "dist"
    widget_dir = dist / "Widget"
    widget_dir.mkdir(parents=True, exist_ok=True)
    package = widget_dir / ("HelloTV_%s_Europe_%s.zip" % (version, datetime.date.today().strftime("%Y%m%d")))
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(app).as_posix())
    response = ET.Element("rsp", {"stat": "ok"})
    widget = ET.SubElement(ET.SubElement(response, "list"), "widget", {"id": "HelloTV"})
    ET.SubElement(widget, "title").text = name
    ET.SubElement(widget, "compression", {"type": "zip", "size": str(package.stat().st_size)})
    ET.SubElement(widget, "description").text = "Local demo"
    host = str(args.ip) + ((":%d" % args.port) if args.port != 80 else "")
    ET.SubElement(widget, "download").text = "http://" + host + "/Widget/" + package.name
    ET.ElementTree(response).write(dist / "widgetlist.xml", encoding="utf-8", xml_declaration=True)
    print("Built:", package)
    print("Manifest: http://" + host + "/widgetlist.xml", flush=True)
    if args.build_only:
        return
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(dist))
    with http.server.ThreadingHTTPServer((str(args.ip), args.port), handler) as server:
        print("TV: enter IP", args.ip, "then Start App Sync. Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
