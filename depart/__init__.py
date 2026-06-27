bl_info = {
    "name": "Depart",
    "author": "Alexander Wanyoike",
    "version": (0, 1, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Depart",
    "description": "Decompose a mesh into parts via the Fal Hunyuan3D Part Splitter",
    "category": "3D View",
}

ADDON_ID = __name__

from . import preferences
from .part import operators as part_ops, panels as part_panels


def register():
    preferences.register()
    part_ops.register()
    part_panels.register()


def unregister():
    part_panels.unregister()
    part_ops.unregister()
    preferences.unregister()
