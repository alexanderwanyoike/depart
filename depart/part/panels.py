"""Blender UI panel for Depart."""

import bpy
from bpy.types import Panel

from .. import ADDON_ID
from .operators import MAX_FACES


class DEPART_PT_main(Panel):
    bl_label = "Depart"
    bl_idname = "DEPART_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Depart"

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager

        prefs = context.preferences.addons.get(ADDON_ID)
        if prefs is None:
            layout.label(text="Addon not found", icon='ERROR')
            return
        prefs = prefs.preferences

        if not prefs.fal_api_key:
            layout.label(text="Set Fal API key in preferences", icon='INFO')
            layout.operator(
                "preferences.addon_show", text="Open Preferences", icon='PREFERENCES',
            ).module = ADDON_ID
            layout.separator()

        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            layout.label(text="Select a mesh object", icon='INFO')
        else:
            faces = len(obj.data.polygons)
            layout.label(text=f"{obj.name}: {faces:,} faces")
            if faces > MAX_FACES:
                layout.label(text=f"Will decimate to <= {MAX_FACES:,}", icon='MOD_DECIM')

        busy = wm.depart_status.startswith("Decomposing")
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.enabled = not busy
        row.operator(
            "depart.decompose",
            text="Decomposing..." if busy else "Decompose Into Parts",
            icon='MOD_EXPLODE',
        )

        layout.separator()
        status = wm.depart_status
        if status.startswith("Error"):
            icon = 'ERROR'
        elif status.startswith("Done"):
            icon = 'CHECKMARK'
        elif status.startswith("Decomposing"):
            icon = 'SORTTIME'
        else:
            icon = 'INFO'
        layout.label(text=status, icon=icon)


def register():
    bpy.utils.register_class(DEPART_PT_main)


def unregister():
    bpy.utils.unregister_class(DEPART_PT_main)
