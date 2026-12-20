import functools
import http.server
import threading
import unittest
import urllib.request
import urllib.error
from deploy import RangeHandler, NASA_RELAY_PATH

SAMPLE = bytes(range(256)) * 16
REQUESTS = []


class Upstream(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.respond(False)

    def do_GET(self):
        self.respond(True)

    def respond(self, body):
        REQUESTS.append((self.command, self.path, self.headers.get("Range")))
        data = SAMPLE
        if self.headers.get("Range") == "bytes=8-15":
            self.send_response(206)
            self.send_header("Content-Range", "bytes 8-15/%s" % len(SAMPLE))
            data = SAMPLE[8:16]
        elif self.headers.get("Range") == "bytes=99999-":
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%s" % len(SAMPLE))
            data = b""
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", "video/x-m4v")
        self.end_headers()
        if body:
            self.wfile.write(data)

    def log_message(self, *args):
        pass


class RelayTest(unittest.TestCase):
    def test_fixed_upstream_stream_and_ranges(self):
        REQUESTS.clear()
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Upstream) as origin:
            origin_thread = threading.Thread(target=origin.serve_forever, daemon=True)
            origin_thread.start()
            try:
                class Relay(RangeHandler):
                    nasa_url = "http://127.0.0.1:%s/fixed.m4v" % origin.server_port

                    def log_message(self, *args):
                        pass

                with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Relay) as relay:
                    relay_thread = threading.Thread(target=relay.serve_forever, daemon=True)
                    relay_thread.start()
                    try:
                        url = "http://127.0.0.1:%s%s" % (relay.server_port, NASA_RELAY_PATH)
                        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=2) as r:
                            self.assertEqual(r.status, 200)
                            self.assertEqual(r.headers["Content-Type"], "video/mp4")
                            self.assertEqual(int(r.headers["Content-Length"]), len(SAMPLE))
                            self.assertEqual(r.read(), b"")
                        with urllib.request.urlopen(url+"?url=http://example.invalid", timeout=2) as r:
                            self.assertEqual(r.read(), SAMPLE)
                        req = urllib.request.Request(url, headers={"Range":"bytes=8-15"})
                        with urllib.request.urlopen(req, timeout=2) as r:
                            self.assertEqual(r.status, 206)
                            self.assertEqual(r.headers["Content-Range"], "bytes 8-15/%s" % len(SAMPLE))
                            self.assertEqual(r.read(), SAMPLE[8:16])
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            urllib.request.urlopen(urllib.request.Request(url, headers={"Range":"bytes=99999-"}), timeout=2)
                        self.assertEqual(error.exception.code, 416)
                        error.exception.close()
                        self.assertEqual(REQUESTS, [("HEAD","/fixed.m4v",None),("GET","/fixed.m4v",None),("GET","/fixed.m4v","bytes=8-15"),("GET","/fixed.m4v","bytes=99999-")])
                    finally:
                        relay.shutdown()
                        relay_thread.join()
            finally:
                origin.shutdown()
                origin_thread.join()


class CacheTest(unittest.TestCase):
    def test_cache_once_and_local_ranges(self):
        import pathlib
        import tempfile
        from deploy import cache_nasa
        REQUESTS.clear()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "media/nasa-moon.mp4"
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Upstream) as origin:
                worker = threading.Thread(target=origin.serve_forever, daemon=True)
                worker.start()
                try:
                    url = "http://127.0.0.1:%s/fixed.m4v" % origin.server_port
                    cache_nasa(path, source=url)
                    cache_nasa(path, source=url)
                    self.assertEqual(path.read_bytes(), SAMPLE)
                    self.assertEqual(REQUESTS, [("GET", "/fixed.m4v", None)])
                finally:
                    origin.shutdown()
                    worker.join()
            class Cached(RangeHandler):
                nasa_cache = True
                nasa_url = "http://127.0.0.1:1/unreachable"
                def log_message(self, *args):
                    pass
            handler = functools.partial(Cached, directory=tmp)
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    url = "http://127.0.0.1:%s%s" % (server.server_port, NASA_RELAY_PATH)
                    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=2) as r:
                        self.assertEqual(int(r.headers["Content-Length"]), len(SAMPLE))
                    with urllib.request.urlopen(url, timeout=2) as r:
                        self.assertEqual(r.read(), SAMPLE)
                    with urllib.request.urlopen(urllib.request.Request(url, headers={"Range":"bytes=8-15"}), timeout=2) as r:
                        self.assertEqual(r.status, 206)
                        self.assertEqual(r.read(), SAMPLE[8:16])
                    self.assertEqual(REQUESTS, [("GET", "/fixed.m4v", None)])
                finally:
                    server.shutdown()
                    worker.join()
