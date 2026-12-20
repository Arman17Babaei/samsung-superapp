import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import io
from media import generate_media, NASA_URL

ROOT = pathlib.Path(__file__).resolve().parents[1]


class DeploymentTest(unittest.TestCase):
    def test_package_and_http(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            shutil.copy(ROOT / "deploy.py", path)
            shutil.copy(ROOT / "media.py", path)
            generate_media(path / "dist/media", duration=1)
            shutil.copytree(ROOT / "app", path / "app")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            command = [sys.executable, str(path / "deploy.py"),
                       "127.0.0.1", "--port", str(port), "--skip-media"]
            with subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) as server:
                try:
                    url = "http://127.0.0.1:%d/widgetlist.xml" % port
                    for attempt in range(50):
                        try:
                            with urllib.request.urlopen(url, timeout=1) as response:
                                manifest = ET.fromstring(response.read())
                            break
                        except OSError:
                            time.sleep(0.1)
                    else:
                        self.fail("HTTP server did not start")
                    self.assertEqual(manifest.tag, "rsp")
                    item = manifest.find("./list/widget")
                    self.assertEqual(item.attrib["id"], "HelloTV")
                    with urllib.request.urlopen(item.findtext("download"), timeout=2) as response:
                        package = response.read()
                    self.assertEqual(len(package), int(item.find("compression").attrib["size"]))
                    with zipfile.ZipFile(io.BytesIO(package)) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertEqual(set(archive.namelist()), {
                            "index.html", "config.xml", "widget.info",
                            "main.js", "style.css", "icon.png", "runtime-config.js"
                        })
                        self.assertEqual(ET.fromstring(archive.read("config.xml")).findtext("widgetname"), "Samsung Superapp")
                        self.assertIn(("/media/").encode(), archive.read("runtime-config.js"))
                        self.assertIn(("/media/nasa-moon.mp4").encode(), archive.read("runtime-config.js"))
                        self.assertNotIn(NASA_URL.encode(), archive.read("runtime-config.js"))
                    for clip in ("2d", "sbs", "tab", "sbs-tagged", "tab-tagged"):
                        request = urllib.request.Request("http://127.0.0.1:%d/media/%s.mp4" % (port, clip), headers={"Range": "bytes=4-15"})
                        with urllib.request.urlopen(request, timeout=2) as response:
                            self.assertEqual(response.status, 206)
                            self.assertEqual(response.read(), (path / "dist/media" / (clip+".mp4")).read_bytes()[4:16])
                    with urllib.request.urlopen("http://127.0.0.1:%d/diagnostic?event=hello" % port, timeout=2) as response:
                        self.assertEqual(response.status, 204)
                    request = urllib.request.Request("http://127.0.0.1:%d/media/2d.mp4" % port, headers={"Range":"bytes=-8"})
                    with urllib.request.urlopen(request, timeout=2) as response:
                        self.assertEqual(response.read(), (path / "dist/media/2d.mp4").read_bytes()[-8:])
                finally:
                    server.terminate()
                    server.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
