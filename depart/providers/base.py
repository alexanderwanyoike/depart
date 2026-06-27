"""Provider contracts for Depart part decomposition.

Depart is mesh -> parts only. The Blender UI exports the selected mesh to FBX
(<= 30k faces), builds a DecomposeRequest, and consumes a PartResult. Each hosted
backend is one Provider subclass in cloud.py; adding one is a single class there
plus a line in registry.py.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Part:
    """One decomposed part, returned by a provider as a hosted download URL."""

    url: str
    format: str = "fbx"
    name: str | None = None


@dataclass(frozen=True)
class PartResult:
    parts: list[Part]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DecomposeRequest:
    """A provider-agnostic mesh-to-parts request.

    ``fbx`` is the raw FBX bytes of the mesh to split. The Fal Part Splitter is
    FBX-only and caps input at 30,000 faces, so the caller is responsible for
    exporting/decimating before building this request.
    """

    api_key: str
    fbx: bytes


class Provider:
    """Base class for a part-decomposition provider."""

    id: str
    name: str
    description: str = ""
    # Name of the addon preference holding this provider's API key.
    api_key_pref_field: str = ""

    def decompose(self, req: DecomposeRequest) -> PartResult:
        raise NotImplementedError
