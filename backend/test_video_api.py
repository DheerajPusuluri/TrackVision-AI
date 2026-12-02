import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.requests import Request

from backend.main import get_uploaded_video


class UploadedVideoRangeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.video_path = Path(self.temp_dir.name) / "clip.mp4"
        self.video_path.write_bytes(b"0123456789")
        self.camera_patch = patch(
            "backend.main.camera_manager.get_camera",
            return_value=object(),
        )
        self.path_patch = patch(
            "backend.main.camera_feed_manager.video_path",
            return_value=self.video_path,
        )
        self.camera_patch.start()
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop()
        self.camera_patch.stop()
        self.temp_dir.cleanup()

    @staticmethod
    def make_request(range_header: str) -> Request:
        return Request(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/api/cameras/CAM_01/video",
                "raw_path": b"/api/cameras/CAM_01/video",
                "query_string": b"",
                "headers": [(b"range", range_header.encode("ascii"))],
                "client": ("test", 0),
                "server": ("test", 80),
            }
        )

    def test_returns_partial_content_for_byte_range(self):
        response = get_uploaded_video("CAM_01", self.make_request("bytes=2-5"))
        body = asyncio.run(self.read_response_body(response))

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.headers["content-range"], "bytes 2-5/10")
        self.assertEqual(body, b"2345")

    def test_rejects_unsatisfiable_byte_range(self):
        response = get_uploaded_video("CAM_01", self.make_request("bytes=10-"))

        self.assertEqual(response.status_code, 416)
        self.assertEqual(response.headers["content-range"], "bytes */10")

    @staticmethod
    async def read_response_body(response) -> bytes:
        return b"".join([chunk async for chunk in response.body_iterator])


if __name__ == "__main__":
    unittest.main()
