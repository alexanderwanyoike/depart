"""HTTP transport for Depart (stdlib only).

Generic JSON/asset helpers used by the hosted Fal part-splitter provider. No
third-party dependencies so the addon installs as a plain Blender zip.
"""

import json
import time
import urllib.error
import urllib.request

_DNS_RETRIES = 3
_DNS_RETRY_DELAY = 2


def _urlopen_with_retry(req, timeout):
    """urlopen wrapper that retries on transient DNS/connection errors."""
    for attempt in range(_DNS_RETRIES):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.URLError as e:
            is_dns = "Name or service not known" in str(e.reason)
            is_conn = "Temporary failure in name resolution" in str(e.reason)
            if (is_dns or is_conn) and attempt < _DNS_RETRIES - 1:
                time.sleep(_DNS_RETRY_DELAY)
                continue
            raise
    raise urllib.error.URLError("DNS resolution failed after retries")


class HttpError(Exception):
    pass


def _request_json(req, timeout):
    try:
        with _urlopen_with_retry(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise HttpError(f"HTTP {e.code}: {body}") from e
    except urllib.error.URLError as e:
        raise HttpError(f"Connection error: {e.reason}") from e


def http_post_json(url, payload, headers=None, timeout=120):
    """POST a JSON body and return the parsed JSON response."""
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=merged, method="POST")
    return _request_json(req, timeout)


def http_get_json(url, headers=None, timeout=120):
    """GET a URL and return the parsed JSON response."""
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    return _request_json(req, timeout)


def download(url, timeout=600):
    """Download a URL and return its raw bytes (for hosted part files)."""
    req = urllib.request.Request(url, method="GET")
    try:
        with _urlopen_with_retry(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise HttpError(f"HTTP {e.code}: {body}") from e
    except urllib.error.URLError as e:
        raise HttpError(f"Connection error: {e.reason}") from e


def fal_upload(data, api_key, file_name, content_type="application/octet-stream", timeout=600):
    """Upload bytes to Fal storage and return a hosted file URL.

    Two-step flow: POST initiate (Authorization: Key) to get a presigned PUT URL
    and the final file URL, then PUT the bytes. The file URL keeps ``file_name``
    (e.g. model.fbx) so format-checking endpoints recognise it - unlike an inline
    data URI, which has no filename.
    """
    init = http_post_json(
        "https://rest.fal.ai/storage/upload/initiate",
        {"file_name": file_name, "content_type": content_type},
        {"Authorization": f"Key {api_key}"},
        timeout=120,
    )
    upload_url = init.get("upload_url")
    file_url = init.get("file_url")
    if not upload_url or not file_url:
        raise HttpError(f"Fal upload initiate returned no URLs: {init}")

    req = urllib.request.Request(
        upload_url, data=data, method="PUT",
        headers={"Content-Type": content_type},
    )
    try:
        with _urlopen_with_retry(req, timeout=timeout) as resp:
            resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise HttpError(f"Fal upload PUT failed (HTTP {e.code}): {body}") from e
    except urllib.error.URLError as e:
        raise HttpError(f"Fal upload PUT connection error: {e.reason}") from e

    return file_url
