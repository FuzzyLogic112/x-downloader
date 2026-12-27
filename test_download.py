"""Offline tests for writing and retrying local files."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop.app_core import load_engine

engine = load_engine()
URL = "https://example.invalid/sample.mp4"


def response(data, size=None):
    stream = io.BytesIO(data)
    stream.headers = {} if size is None else {"Content-Length": str(size)}
    return stream


class DownloadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "video.mp4"

    def test_incomplete_download_preserves_previous_file(self):
        self.target.write_bytes(b"previous")
        with patch.object(engine.urllib.request, "urlopen", return_value=response(b"new", 12)):
            with self.assertRaises(RuntimeError):
                engine.download(URL, self.target, retries=1)
        self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_empty_response_never_creates_a_video(self):
        with patch.object(engine.urllib.request, "urlopen", return_value=response(b"")):
            with self.assertRaises(RuntimeError):
                engine.download(URL, self.target, retries=1)
        self.assertFalse(list(self.target.parent.iterdir()))

    def test_retry_installs_only_the_complete_response(self):
        replies = [response(b"short", 50), response(b"complete")]
        with patch.object(engine.urllib.request, "urlopen", side_effect=replies), patch.object(engine.time, "sleep"):
            self.assertEqual(engine.download(URL, self.target, retries=2), 8)
        self.assertEqual(self.target.read_bytes(), b"complete")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_interruption_does_not_leave_a_partial_file(self):
        stream = response(b"")
        with patch.object(engine.urllib.request, "urlopen", return_value=stream), \
             patch.object(stream, "read", side_effect=[b"chunk", KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                engine.download(URL, self.target)
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_replace_failure_leaves_previous_file(self):
        self.target.write_bytes(b"previous")
        with patch.object(engine.urllib.request, "urlopen", return_value=response(b"full", 4)), \
             patch.object(engine.os, "replace", side_effect=PermissionError("busy")):
            with self.assertRaises(PermissionError):
                engine.download(URL, self.target, retries=1)
        self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])


if __name__ == "__main__":
    unittest.main()
