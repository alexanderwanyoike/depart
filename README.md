# depart

A Blender addon that decomposes a mesh into parts using the
[Fal](https://fal.ai/) **Hunyuan3D Part Splitter** (Tencent Hunyuan3D-Part /
P3-SAM). Select a mesh, click **Decompose Into Parts**, and the segmented pieces
import back into your scene. Bring your own Fal API key; nothing runs on your GPU.

It's the part-decomposition sibling to [MeshMaker](https://github.com/alexanderwanyoike/meshmaker)
(generate) and [ai-mesh](https://github.com/alexanderwanyoike/ai-mesh): generate a
mesh, then split it into parts.

```
Selected mesh ──(export FBX, <= 30k faces)──> Fal Part Splitter ──> N part meshes
```

## How it works

1. **Export.** The selected mesh is duplicated and exported to a temporary FBX.
   The Part Splitter is **FBX-only and caps input at 30,000 faces**, so denser
   meshes are automatically decimated to fit (your original mesh is untouched).
2. **Decompose.** The FBX goes to `fal-ai/hunyuan-3d/v3.1/part` (same Fal queue
   API used by MeshMaker). The splitter takes FBX in and returns one **GLB** per
   detected part.
3. **Import.** Each part is downloaded and imported into a **Depart Parts**
   collection.

## Install

1. Download `depart.zip` from [Releases](https://github.com/alexanderwanyoike/depart/releases), or build it:
   ```
   make depart
   ```
2. In Blender: **Edit > Preferences > Add-ons > Install from Disk** > select `depart.zip`
3. Enable **Depart**, then set your **Fal API Key** in the addon preferences
   ([get one here](https://fal.ai/dashboard/keys)).

## Usage

Open the sidebar (**N**), go to the **Depart** tab, select a mesh object, and
click **Decompose Into Parts**. The panel shows the face count and whether the
mesh will be decimated. The parts land in a `Depart Parts` collection.

## Repo structure

```
depart/                     # Blender addon (install as zip)
├── __init__.py             # entry point, registration
├── api.py                  # HTTP helpers (stdlib only)
├── preferences.py          # Fal API key
├── part/                   # the Depart tab
│   ├── operators.py        #   export + decimate + decompose + import
│   └── panels.py           #   the sidebar UI
└── providers/              # the provider spine
    ├── base.py             #   Provider, DecomposeRequest, Part/PartResult
    ├── cloud.py            #   FalPartProvider
    └── registry.py         #   active providers
tests/                      # provider mapping + HTTP helper tests
```

## Notes

- **Input delivery.** The FBX is sent inline as a base64 data URI in
  `input_file_url`. If Fal ever rejects this for the part endpoint (e.g. it needs
  a hosted `.fbx` URL), `_fbx_input_url` in `providers/cloud.py` is the single
  place to swap in Fal's storage-upload step.
- **Quality.** Decomposition works best on clean, watertight meshes. Heavy
  decimation (for very dense inputs) can affect part boundaries.

## Development

```
make depart    # build the addon zip
make clean     # remove it
python -m pytest -q
```

## License

MIT - see [LICENSE](LICENSE). The hosted model (Hunyuan3D-Part on Fal) is
governed by Fal's and Tencent's terms.
