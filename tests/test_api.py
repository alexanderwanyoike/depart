"""Tests for depart/api.py - HTTP helpers."""

import importlib.util
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

# Import api.py directly to avoid depart/__init__.py pulling in bpy.
_api_path = os.path.join(os.path.dirname(__file__), "..", "depart", "api.py")
_spec = importlib.util.spec_from_file_location("depart_api", _api_path)
api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api)


def _make_http_response(body_dict):
    data = json.dumps(body_dict).encode("utf-8")
    resp = MagicMock()
    resp.read.return_value = data
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    return resp


def _patch_urlopen():
    return patch.object(api.urllib.request, "urlopen")


def _patch_sleep():
    return patch.object(api.time, "sleep")


def _patch_retry():
    return patch.object(api, "_urlopen_with_retry")


class TestUrlOpenWithRetry(unittest.TestCase):
    def test_success_first_try(self):
        with _patch_urlopen() as mock_urlopen:
            resp = _make_http_response({"ok": True})
            mock_urlopen.return_value = resp
            self.assertEqual(api._urlopen_with_retry("http://x", timeout=10), resp)
            self.assertEqual(mock_urlopen.call_count, 1)

    def test_retries_on_dns_failure(self):
        with _patch_urlopen() as mock_urlopen, _patch_sleep() as mock_sleep:
            err = urllib.error.URLError("Name or service not known")
            resp = _make_http_response({"ok": True})
            mock_urlopen.side_effect = [err, resp]
            self.assertEqual(api._urlopen_with_retry("http://x", timeout=10), resp)
            self.assertEqual(mock_urlopen.call_count, 2)
            mock_sleep.assert_called_once_with(api._DNS_RETRY_DELAY)

    def test_non_dns_error_not_retried(self):
        with _patch_urlopen() as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.URLError("Connection refused")
            with self.assertRaises(urllib.error.URLError):
                api._urlopen_with_retry("http://x", timeout=10)
            self.assertEqual(mock_urlopen.call_count, 1)


class TestHttpHelpers(unittest.TestCase):
    def test_post_json_sends_payload_and_headers(self):
        with _patch_retry() as mock_fetch:
            mock_fetch.return_value = _make_http_response({"status_url": "s"})
            result = api.http_post_json(
                "https://queue.fal.run/part",
                {"input_file_url": "data:..."},
                {"Authorization": "Key abc"},
            )
            self.assertEqual(result, {"status_url": "s"})
            req = mock_fetch.call_args[0][0]
            self.assertEqual(req.get_method(), "POST")
            payload = json.loads(req.data.decode("utf-8"))
            self.assertEqual(payload["input_file_url"], "data:...")
            self.assertEqual(req.headers["Authorization"], "Key abc")
            self.assertEqual(req.headers["Content-type"], "application/json")

    def test_get_json_sends_headers(self):
        with _patch_retry() as mock_fetch:
            mock_fetch.return_value = _make_http_response({"status": "COMPLETED"})
            result = api.http_get_json("https://q/status", {"Authorization": "Key abc"})
            self.assertEqual(result, {"status": "COMPLETED"})
            req = mock_fetch.call_args[0][0]
            self.assertEqual(req.get_method(), "GET")
            self.assertEqual(req.headers["Authorization"], "Key abc")

    def test_http_error_raises_httperror(self):
        with _patch_retry() as mock_fetch:
            mock_fetch.side_effect = urllib.error.HTTPError(
                "url", 401, "Unauthorized", {}, io.BytesIO(b"bad key")
            )
            with self.assertRaises(api.HttpError) as ctx:
                api.http_get_json("https://q/status")
            self.assertIn("HTTP 401", str(ctx.exception))

    def test_download_returns_bytes(self):
        with _patch_retry() as mock_fetch:
            resp = MagicMock()
            resp.read.return_value = b"fbx-bytes"
            resp.__enter__ = MagicMock(return_value=resp)
            resp.__exit__ = MagicMock(return_value=False)
            mock_fetch.return_value = resp
            data = api.download("https://fal.media/part.fbx")
            self.assertEqual(data, b"fbx-bytes")
            req = mock_fetch.call_args[0][0]
            self.assertEqual(req.get_method(), "GET")

    def test_download_http_error_raises(self):
        with _patch_retry() as mock_fetch:
            mock_fetch.side_effect = urllib.error.HTTPError(
                "url", 404, "Not Found", {}, io.BytesIO(b"gone")
            )
            with self.assertRaises(api.HttpError):
                api.download("https://fal.media/missing.fbx")


class TestFalUpload(unittest.TestCase):
    def test_upload_initiates_then_puts(self):
        init_resp = {"upload_url": "https://gcs/put", "file_url": "https://fal.media/model.fbx"}
        put_resp = MagicMock()
        put_resp.read.return_value = b""
        put_resp.__enter__ = MagicMock(return_value=put_resp)
        put_resp.__exit__ = MagicMock(return_value=False)

        with patch.object(api, "http_post_json", return_value=init_resp) as mock_init, \
                _patch_retry() as mock_put:
            mock_put.return_value = put_resp
            url = api.fal_upload(b"FBXDATA", "fal-key", "model.fbx")

        self.assertEqual(url, "https://fal.media/model.fbx")

        init_args = mock_init.call_args.args
        self.assertIn("storage/upload/initiate", init_args[0])
        self.assertEqual(init_args[1]["file_name"], "model.fbx")
        self.assertEqual(init_args[2]["Authorization"], "Key fal-key")

        put_req = mock_put.call_args[0][0]
        self.assertEqual(put_req.full_url, "https://gcs/put")
        self.assertEqual(put_req.get_method(), "PUT")
        self.assertEqual(put_req.data, b"FBXDATA")

    def test_upload_missing_urls_raises(self):
        with patch.object(api, "http_post_json", return_value={}):
            with self.assertRaises(api.HttpError):
                api.fal_upload(b"x", "fal-key", "model.fbx")


if __name__ == "__main__":
    unittest.main()
