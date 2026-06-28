"""Blender operator for Depart mesh part decomposition."""

import os
import tempfile
import threading

import bpy
from bpy.types import Operator

from .. import ADDON_ID, api
from ..providers import registry
from ..providers.base import DecomposeRequest

# Fal's Part Splitter caps input at 30,000 faces. Target a little under so the
# decimated result is comfortably within the limit.
MAX_FACES = 30000
_DECIMATE_TARGET = 29000

PARTS_COLLECTION = "Depart Parts"


def export_selected_fbx(context, obj):
    """Duplicate obj, decimate to <= MAX_FACES if needed, export it to a temp FBX.

    Returns (fbx_path, original_face_count, exported_face_count). The original
    object is left untouched; the duplicate is removed before returning.
    """
    original_faces = len(obj.data.polygons)

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    context.view_layer.objects.active = obj
    bpy.ops.object.duplicate()
    dup = context.view_layer.objects.active

    try:
        if len(dup.data.polygons) > MAX_FACES:
            mod = dup.modifiers.new("DepartDecimate", 'DECIMATE')
            mod.decimate_type = 'COLLAPSE'
            mod.ratio = max(0.001, min(1.0, _DECIMATE_TARGET / len(dup.data.polygons)))
            bpy.ops.object.modifier_apply(modifier=mod.name)

        exported_faces = len(dup.data.polygons)

        tmp = tempfile.NamedTemporaryFile(suffix=".fbx", delete=False)
        tmp.close()
        bpy.ops.object.select_all(action='DESELECT')
        dup.select_set(True)
        context.view_layer.objects.active = dup
        bpy.ops.export_scene.fbx(
            filepath=tmp.name,
            use_selection=True,
            object_types={'MESH'},
        )
        return tmp.name, original_faces, exported_faces
    finally:
        bpy.data.objects.remove(dup, do_unlink=True)


def import_parts(context, parts):
    """Import (name, fbx_bytes) parts into a dedicated collection. Returns objects."""
    coll = bpy.data.collections.get(PARTS_COLLECTION)
    if coll is None:
        coll = bpy.data.collections.new(PARTS_COLLECTION)
        context.scene.collection.children.link(coll)

    imported = []
    for idx, (name, data) in enumerate(parts):
        # The splitter returns GLB parts; import by the file's real extension.
        ext = os.path.splitext(name or "")[1].lower() or ".glb"
        tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
        tmp.write(data)
        tmp.close()
        before = set(bpy.data.objects)
        try:
            if ext == ".fbx":
                bpy.ops.import_scene.fbx(filepath=tmp.name)
            else:
                bpy.ops.import_scene.gltf(filepath=tmp.name)
        finally:
            os.unlink(tmp.name)

        new_objs = [o for o in bpy.data.objects if o not in before]
        for o in new_objs:
            if name:
                o.name = os.path.splitext(name)[0]
            else:
                o.name = f"part_{idx}"
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
            imported.append(o)
    return imported


class DEPART_OT_decompose(Operator):
    bl_idname = "depart.decompose"
    bl_label = "Decompose Into Parts"
    bl_description = "Split the selected mesh into parts via Fal Hunyuan3D"

    _thread = None
    _result = None
    _error = None
    _timer = None

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == 'MESH'

    def execute(self, context):
        prefs = context.preferences.addons[ADDON_ID].preferences
        api_key = prefs.fal_api_key
        if not api_key:
            self.report({'ERROR'}, "Fal API key not set. Check addon preferences.")
            return {'CANCELLED'}

        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            self.report({'ERROR'}, "Select a mesh object first.")
            return {'CANCELLED'}

        wm = context.window_manager

        # Export (and decimate) on the main thread, then read the bytes.
        try:
            fbx_path, orig_faces, exp_faces = export_selected_fbx(context, obj)
            with open(fbx_path, "rb") as f:
                fbx_bytes = f.read()
            os.unlink(fbx_path)
        except Exception as e:
            self.report({'ERROR'}, f"FBX export failed: {e}")
            return {'CANCELLED'}

        provider = registry.resolve()
        request = DecomposeRequest(api_key=api_key, fbx=fbx_bytes)

        cls = DEPART_OT_decompose
        cls._thread = None
        cls._result = None
        cls._error = None

        if exp_faces != orig_faces:
            wm.depart_status = f"Decomposing ({orig_faces} -> {exp_faces} faces)..."
        else:
            wm.depart_status = f"Decomposing ({exp_faces} faces)..."

        def run():
            try:
                result = provider.decompose(request)
                parts = [(part.name, api.download(part.url)) for part in result.parts]
                cls._result = parts
            except Exception as e:
                cls._error = str(e)

        cls._thread = threading.Thread(target=run, daemon=True)
        cls._thread.start()

        self._timer = wm.event_timer_add(0.5, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}

        wm = context.window_manager
        cls = DEPART_OT_decompose
        thread = cls._thread

        if thread is not None and thread.is_alive():
            return {'PASS_THROUGH'}

        wm.event_timer_remove(self._timer)
        self._timer = None

        if cls._error:
            wm.depart_status = f"Error: {cls._error[:80]}"
            self.report({'ERROR'}, cls._error)
            return {'CANCELLED'}

        parts = cls._result or []
        if not parts:
            wm.depart_status = "Error: no parts returned"
            self.report({'ERROR'}, "No parts returned")
            return {'CANCELLED'}

        try:
            imported = import_parts(context, parts)
            wm.depart_status = f"Done: {len(imported)} parts"
            self.report({'INFO'}, f"Imported {len(imported)} parts")
        except Exception as e:
            wm.depart_status = f"Import error: {str(e)[:60]}"
            self.report({'ERROR'}, f"Failed to import parts: {e}")
            return {'CANCELLED'}

        return {'FINISHED'}

    def cancel(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None


def register():
    bpy.utils.register_class(DEPART_OT_decompose)
    bpy.types.WindowManager.depart_status = bpy.props.StringProperty(
        name="Status", default="Idle",
    )


def unregister():
    del bpy.types.WindowManager.depart_status
    bpy.utils.unregister_class(DEPART_OT_decompose)
