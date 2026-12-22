"""
Export transparent 288x384 RGBA sprite frames from spider-scrollbar.blend
for SpiderScrollbar:
  - renders/export/down.png         (HangDown pose, frame 1)
  - renders/export/crawl_01..24.png (WallCrawlUp loop, frames 1..24)

Run headless:
  blender --background --python export_sprites.py
"""

import os
import math
import glob
import bpy
from mathutils import Vector, Euler

SCRIPT_DIR = (
    os.path.dirname(os.path.abspath(__file__))
    if "__file__" in globals()
    else (os.path.dirname(bpy.data.filepath) if bpy.data.filepath else r"c:\xampp\htdocs\rishabh-panchal\blender")
)
BLEND_PATH = os.path.join(SCRIPT_DIR, "spider-scrollbar.blend")
EXPORT_DIR = os.path.join(SCRIPT_DIR, "renders", "export")
os.makedirs(EXPORT_DIR, exist_ok=True)


def set_active_action(arm_obj, action_name):
    act = bpy.data.actions.get(action_name)
    if not act:
        raise RuntimeError(f"Action '{action_name}' not found in {BLEND_PATH}")
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    arm_obj.animation_data.action = act
    if hasattr(act, "slots") and len(act.slots) > 0:
        try:
            arm_obj.animation_data.action_slot = act.slots[0]
        except Exception:
            pass


def main():
    for old_png in glob.glob(os.path.join(EXPORT_DIR, "*.png")):
        os.remove(old_png)

    bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
    scene = bpy.context.scene

    arm_obj = bpy.data.objects.get("SpiderRig")
    cam_obj = bpy.data.objects.get("ScrollbarCam")
    if not arm_obj or not cam_obj:
        raise RuntimeError("Expected 'SpiderRig' and 'ScrollbarCam' in blend file.")

    web_preview = bpy.data.objects.get("Preview_WebLine")
    if web_preview:
        web_preview.hide_render = True

    scene.camera = cam_obj
    scene.render.resolution_x = 288
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'

    # Render Pose 1: HangDown (tight 3:4 framing around boots -> head)
    set_active_action(arm_obj, "HangDown")
    cam_obj.location = Vector((0.0, -5.5, 0.94))
    cam_obj.rotation_euler = Euler((math.pi / 2, 0.0, 0.0), 'XYZ')
    cam_obj.data.ortho_scale = 1.92
    scene.frame_set(1)
    scene.render.filepath = os.path.join(EXPORT_DIR, "down.png")
    bpy.ops.render.render(write_still=True)

    # Render Pose 2: WallCrawlUp (24 seamless frames)
    set_active_action(arm_obj, "WallCrawlUp")
    cam_obj.location = Vector((0.0, -5.5, 1.15))
    cam_obj.rotation_euler = Euler((math.pi / 2, 0.0, 0.0), 'XYZ')
    cam_obj.data.ortho_scale = 2.22
    for f in range(1, 25):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(EXPORT_DIR, f"crawl_{f:02d}.png")
        bpy.ops.render.render(write_still=True)

    print(f"Exported 25 transparent frames to {EXPORT_DIR}")


if __name__ == "__main__":
    main()
