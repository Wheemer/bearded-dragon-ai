"""Teach can collect a primary negative before any model is installed."""
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if __package__:
    from .test_frame_source import FakeRtspSource, jpeg_of, make_worker
else:
    from test_frame_source import FakeRtspSource, jpeg_of, make_worker
from webui import PanelServer, PanelState


class TestPrimaryTeachCapture(unittest.TestCase):
    def test_capture_and_mark_empty_without_a_model_or_trainer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = jpeg_of((30, 60, 90))
            stream = FakeRtspSource(original)
            worker, _, _ = make_worker(directory, rtsp_source=stream)
            state = PanelState("camera.primary", "motion", str(root / "snapshots"),
                               feedback_root=str(root / "feedback"))
            state.capture_primary = worker.capture_primary
            panel = PanelServer(state, 0)
            panel.start()
            self.addCleanup(panel.stop)

            def post(path, token, **fields):
                req = Request(f"http://127.0.0.1:{panel.port}/{path}",
                              urlencode(dict(token=token, **fields)).encode())
                try:
                    with urlopen(req, timeout=5) as response:
                        return response.status, json.load(response)
                except HTTPError as exc:
                    return exc.code, json.load(exc)

            capture = "api/standalone-trainer/capture-primary"
            status, _ = post(capture, "bad-token")
            self.assertEqual(status, 403)
            self.assertEqual(state.snapshots(), [])

            status, result = post(capture, state.form_token)
            self.assertEqual(status, 200, result)
            name = result["filename"]
            self.assertIn("_primary_", name)
            self.assertEqual(state.snapshots(), [name])
            self.assertEqual((root / "snapshots" / name).read_bytes(), original)
            self.assertFalse(worker._published)

            status, result = post("answer", state.form_token,
                                  source="snapshot", frame=name, verdict="no")
            self.assertEqual(status, 200, result)
            self.assertEqual(state.snapshots(), [])
            lesson, = (root / "feedback" / "no").glob("*.jpg")
            self.assertEqual(lesson.read_bytes(), original)
            self.assertEqual(lesson.with_suffix(".txt").read_text(), "")

            stream.frame = None
            status, result = post(capture, state.form_token)
            self.assertEqual(status, 400, result)
            self.assertIn("fresh primary", result["message"])
            self.assertEqual(state.snapshots(), [])
