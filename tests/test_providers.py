"""Tests for the Fal part-decomposition provider mapping."""

import importlib
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

_ROOT = os.path.join(os.path.dirname(__file__), "..")
_DEPART_DIR = os.path.join(_ROOT, "depart")
_PROVIDERS_DIR = os.path.join(_DEPART_DIR, "providers")


def _install_fake_depart_package():
    """Load provider modules without importing depart/__init__.py and bpy."""
    for name in list(sys.modules):
        if name == "depart" or name.startswith("depart."):
            del sys.modules[name]

    depart_pkg = types.ModuleType("depart")
    depart_pkg.__path__ = [_DEPART_DIR]
    sys.modules["depart"] = depart_pkg

    providers_pkg = types.ModuleType("depart.providers")
    providers_pkg.__path__ = [_PROVIDERS_DIR]
    sys.modules["depart.providers"] = providers_pkg

    api_module = types.ModuleType("depart.api")
    api_module.http_post_json = Mock()
    api_module.http_get_json = Mock()
    api_module.download = Mock()
    api_module.fal_upload = Mock()
    sys.modules["depart.api"] = api_module
    depart_pkg.api = api_module


_install_fake_depart_package()
base = importlib.import_module("depart.providers.base")
cloud = importlib.import_module("depart.providers.cloud")
registry = importlib.import_module("depart.providers.registry")


class TestRegistry(unittest.TestCase):
    def test_lists_providers(self):
        self.assertEqual([p.id for p in registry.list_providers()], ["FAL_PART"])

    def test_resolve_default(self):
        self.assertEqual(registry.resolve().id, "FAL_PART")

    def test_unknown_provider_raises(self):
        with self.assertRaises(LookupError):
            registry.resolve("NOPE")


class TestFalPartProvider(unittest.TestCase):
    def setUp(self):
        self.provider = cloud.FalPartProvider()
        self.req = base.DecomposeRequest(api_key="fal-key", fbx=b"FBX-bytes")

    def test_decompose_maps_request_and_response(self):
        submit = {"status_url": "https://q/status", "response_url": "https://q/response"}
        status = {"status": "COMPLETED"}
        result = {
            "result_files": [
                {"url": "https://fal.media/part0.glb", "file_name": "part_0.glb"},
                {"url": "https://fal.media/part1.glb", "file_name": "part_1.glb"},
            ]
        }

        with patch.object(cloud.api, "fal_upload", return_value="https://fal.media/uploaded/model.fbx") as mock_upload, \
                patch.object(cloud.api, "http_post_json", return_value=submit) as mock_post, \
                patch.object(cloud.api, "http_get_json", side_effect=[status, result]):
            res = self.provider.decompose(self.req)

        self.assertEqual(
            [p.url for p in res.parts],
            ["https://fal.media/part0.glb", "https://fal.media/part1.glb"],
        )
        self.assertEqual([p.name for p in res.parts], ["part_0.glb", "part_1.glb"])
        # Parts come back as GLB (the splitter takes FBX in, returns GLB out).
        self.assertTrue(all(p.format == "glb" for p in res.parts))
        self.assertEqual(res.metadata["count"], 2)

        # The FBX is uploaded (not inlined) and the hosted .fbx URL is submitted.
        up_args = mock_upload.call_args.args
        self.assertEqual(up_args[0], b"FBX-bytes")
        self.assertEqual(up_args[1], "fal-key")
        self.assertTrue(up_args[2].endswith(".fbx"))

        url, payload, headers = mock_post.call_args.args[:3]
        self.assertEqual(url, "https://queue.fal.run/fal-ai/hunyuan-3d/v3.1/part")
        self.assertEqual(payload["input_file_url"], "https://fal.media/uploaded/model.fbx")
        self.assertEqual(headers["Authorization"], "Key fal-key")

    def test_polls_until_completed(self):
        submit = {"status_url": "s", "response_url": "r"}
        result = {"result_files": [{"url": "https://m/p.fbx", "file_name": "p.fbx"}]}
        responses = [
            {"status": "IN_QUEUE"},
            {"status": "IN_PROGRESS"},
            {"status": "COMPLETED"},
            result,
        ]
        with patch.object(cloud.api, "http_post_json", return_value=submit), \
                patch.object(cloud.api, "http_get_json", side_effect=responses), \
                patch.object(cloud.time, "sleep"):
            res = self.provider.decompose(self.req)
        self.assertEqual(len(res.parts), 1)

    def test_no_files_raises(self):
        submit = {"status_url": "s", "response_url": "r"}
        with patch.object(cloud.api, "http_post_json", return_value=submit), \
                patch.object(cloud.api, "http_get_json", side_effect=[{"status": "COMPLETED"}, {"result_files": []}]):
            with self.assertRaises(cloud.ProviderError):
                self.provider.decompose(self.req)

    def test_missing_queue_urls_raises(self):
        with patch.object(cloud.api, "http_post_json", return_value={}):
            with self.assertRaises(cloud.ProviderError):
                self.provider.decompose(self.req)

    def test_unexpected_state_raises(self):
        submit = {"status_url": "s", "response_url": "r"}
        with patch.object(cloud.api, "http_post_json", return_value=submit), \
                patch.object(cloud.api, "http_get_json", return_value={"status": "FAILED"}):
            with self.assertRaises(cloud.ProviderError):
                self.provider.decompose(self.req)


if __name__ == "__main__":
    unittest.main()
