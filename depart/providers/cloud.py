"""Hosted part-decomposition providers.

FalPartProvider calls Fal's Hunyuan3D Part Splitter queue API with the user's own
API key and returns a PartResult pointing at hosted FBX part files. HTTP transport
lives in depart.api.

To add a provider: subclass Provider here, implement decompose, and register the
instance in registry.py.
"""

import time

from .. import api
from .base import DecomposeRequest, Part, PartResult, Provider

_POLL_INTERVAL = 5
# Generous: the splitter can spend minutes in cold-start/queue before compute.
# Timing out early would discard a job the provider is still running.
_POLL_TIMEOUT = 1800


class ProviderError(Exception):
    """Raised when a hosted provider fails to return usable parts."""


def _format_from_name(name, default="glb"):
    """Derive a file format from a file name (e.g. part_0.glb -> 'glb')."""
    if name and "." in name:
        return name.rsplit(".", 1)[1].lower()
    return default


class FalPartProvider(Provider):
    """Tencent Hunyuan3D Part Splitter, hosted on Fal's queue API."""

    id = "FAL_PART"
    name = "Hunyuan3D Part (Fal)"
    description = "Tencent Hunyuan3D Part Splitter, hosted on Fal"
    api_key_pref_field = "fal_api_key"

    model_id = "fal-ai/hunyuan-3d/v3.1/part"

    def decompose(self, req: DecomposeRequest) -> PartResult:
        headers = {"Authorization": f"Key {req.api_key}"}

        # The part endpoint only accepts FBX and detects format by the file URL,
        # so upload the FBX to Fal storage (it keeps the .fbx name) rather than
        # inlining a data URI, which has no filename and gets rejected.
        file_url = api.fal_upload(req.fbx, req.api_key, "model.fbx")
        payload = {"input_file_url": file_url}

        submit = api.http_post_json(
            f"https://queue.fal.run/{self.model_id}", payload, headers,
        )
        status_url = submit.get("status_url")
        response_url = submit.get("response_url")
        if not status_url or not response_url:
            raise ProviderError(f"Fal submit returned no queue URLs: {submit}")

        result = self._poll(status_url, response_url, headers)

        files = result.get("result_files") or []
        # The splitter takes FBX in but returns GLB parts; report the real format
        # from each file name so the client imports it correctly.
        parts = [
            Part(
                url=f["url"],
                name=f.get("file_name"),
                format=_format_from_name(f.get("file_name")),
            )
            for f in files
            if f.get("url")
        ]
        if not parts:
            raise ProviderError(f"Fal part splitter returned no files: {result}")

        return PartResult(
            parts=parts,
            metadata={"provider": self.id, "count": len(parts)},
        )

    def _poll(self, status_url, response_url, headers):
        deadline = time.monotonic() + _POLL_TIMEOUT
        while time.monotonic() < deadline:
            status = api.http_get_json(status_url, headers, timeout=90)
            state = status.get("status")
            if state == "COMPLETED":
                return api.http_get_json(response_url, headers, timeout=_POLL_TIMEOUT)
            if state in ("IN_QUEUE", "IN_PROGRESS"):
                time.sleep(_POLL_INTERVAL)
                continue
            raise ProviderError(f"Fal job in unexpected state: {status}")
        raise ProviderError(f"Fal part job timed out after {_POLL_TIMEOUT}s")
