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

ROOT = pathlib.Path(__file__).resolve().parents[1]


class DeploymentTest(unittest.TestCase):
    def test_package_and_http(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            shutil.copy(ROOT / "deploy.py", path)
            shutil.copytree(ROOT / "app", path / "app")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            command = [sys.executable, str(path / "deploy.py"),
                       "127.0.0.1", "--port", str(port)]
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
                            "main.js", "style.css", "icon.png"
                        })
                        self.assertEqual(ET.fromstring(archive.read("config.xml")).findtext("widgetname"), "Hello TV")
                finally:
                    server.terminate()
                    server.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
