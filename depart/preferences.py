import bpy
from bpy.props import StringProperty
from bpy.types import AddonPreferences

from . import ADDON_ID


class DepartPreferences(AddonPreferences):
    bl_idname = ADDON_ID

    fal_api_key: StringProperty(
        name="Fal API Key",
        description="API key for Fal (Hunyuan3D Part Splitter)",
        subtype='PASSWORD',
    )

    def draw(self, context):
        layout = self.layout
        layout.label(text="Fal (Hunyuan3D Part Splitter):", icon='URL')
        layout.prop(self, "fal_api_key")


def register():
    bpy.utils.register_class(DepartPreferences)


def unregister():
    bpy.utils.unregister_class(DepartPreferences)
