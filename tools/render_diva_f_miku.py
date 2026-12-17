"""Batch-render all desktop mascot animations from the Project DIVA F 3D Miku FBX in Blender 5.x.

Usage:
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b \
        --python tools/render_diva_f_miku.py
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import bpy  # type: ignore[import-not-found]
import mathutils  # type: ignore[import-not-found]

ROOT_DIR = Path(__file__).resolve().parents[1]
TEX_DIR = ROOT_DIR / "raw_models" / "extracted"
FBX_PATH = TEX_DIR / "Hatsune Miku (project diva f ).fbx"
OUT_DIR = ROOT_DIR / "assets" / "sprites"
TMP_DIR = OUT_DIR / "_tmp_3d"

FRAME_SIZE = 512
DISPLAY_SIZE = 220

# Exact material -> texture mapping extracted from PDF Diva Miku.pmd
MAT_TEX = {
    "mat1": ("Miku_041.png", (1, 1, 1, 1), 0.40, 0.08),
    "mat2": ("Miku_09.png", (1, 1, 1, 1), 0.28, 0.08),
    "mat3": ("Miku_11.png", (1, 1, 1, 1), 0.26, 0.08),
    "mat4": ("Miku_12.png", (1, 1, 1, 1), 0.38, 0.08),
    "mat5": ("Miku_102.png", (1, 1, 1, 1), 0.45, 0.08),
    "mat6": ("Miku_03.png", (1, 1, 1, 1), 0.45, 0.08),
    "mat7": ("Miku_113.png", (1, 1, 1, 1), 0.24, 0.10),
    "mat8": ("Miku_107.png", (1, 1, 1, 1), 0.30, 0.10),
    "mat9": ("Miku_107.png", (1, 1, 1, 1), 0.30, 0.10),
    "mat10": ("Miku_0090.png", (1, 1, 1, 1), 0.45, 0.06),
    "mat11": ("Miku_02.png", (1, 1, 1, 1), 0.22, 0.14),   # eyes
    "mat12": ("Miku_05.png", (1, 1, 1, 1), 0.35, 0.05),
    "mat13": ("Miku_4.5.png", (1, 1, 1, 1), 0.62, 0.02),  # skin (no overexposure)
    "mat14": ("Miku_4.5.png", (1, 1, 1, 1), 0.62, 0.02),  # face skin
    "mat15": (None, (0.04, 0.04, 0.05, 1), 0.60, 0.0),    # dark eyelashes/details
}


def setup_scene() -> tuple[bpy.types.Object, bpy.types.Object]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(FBX_PATH))

    # Hook up all 15 textures with crisp anime lighting
    for mname, (tfile, color, rough, emit) in MAT_TEX.items():
        mat = bpy.data.materials.get(mname)
        if not mat:
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out_n = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Roughness"].default_value = rough
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.30
        nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

        if tfile:
            img = bpy.data.images.load(str(TEX_DIR / tfile), check_existing=True)
            tex_n = nt.nodes.new("ShaderNodeTexImage")
            tex_n.image = img
            nt.links.new(tex_n.outputs["Color"], bsdf.inputs["Base Color"])
            nt.links.new(tex_n.outputs["Alpha"], bsdf.inputs["Alpha"])
            if emit > 0 and "Emission Color" in bsdf.inputs:
                nt.links.new(tex_n.outputs["Color"], bsdf.inputs["Emission Color"])
                bsdf.inputs["Emission Strength"].default_value = emit
        else:
            bsdf.inputs["Base Color"].default_value = color

    # Render engine settings (EEVEE HQ, transparent background, Standard view transform for true anime colors)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_x = FRAME_SIZE
    scene.render.resolution_y = FRAME_SIZE
    scene.render.resolution_percentage = 100
    scene.render.filter_size = 1.5
    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 64
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.15

    # Camera framed cleanly so feet touch near bottom and raised hands never clip top
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 72
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -5.65, 1.28)
    direction = mathutils.Vector((0.0, 0.0, 1.22)) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    # Balanced anime studio lighting (soft white world + warm key + subtle teal rim)
    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        bg.inputs[1].default_value = 0.55

    key_data = bpy.data.lights.new("Key", type="SUN")
    key_data.energy = 1.45
    key_obj = bpy.data.objects.new("Key", key_data)
    scene.collection.objects.link(key_obj)
    key_obj.rotation_euler = (math.radians(42), math.radians(15), math.radians(-22))

    rim_data = bpy.data.lights.new("Rim", type="SUN")
    rim_data.energy = 0.55
    rim_data.color = (0.75, 0.98, 0.96)
    rim_obj = bpy.data.objects.new("Rim", rim_data)
    scene.collection.objects.link(rim_obj)
    rim_obj.rotation_euler = (math.radians(-30), math.radians(-20), math.radians(155))

    arm = bpy.data.objects.get("腰")
    if arm is None:
        raise RuntimeError("Armature '腰' not found in FBX!")

    # Create a cute 3D leek prop parented to right hand ('右手首'), hidden by default
    leek = _create_leek_prop(arm)
    return arm, leek


def _create_leek_prop(arm: bpy.types.Object) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.032, depth=0.55, location=(0, 0, 0))
    leek = bpy.context.active_object
    leek.name = "MikuLeek"

    mat = bpy.data.materials.new("LeekMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    grad = nt.nodes.new("ShaderNodeTexGradient")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.94, 0.98, 0.90, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.28, 0.78, 0.24, 1.0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, math.radians(-90), 0.0)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    leek.data.materials.append(mat)

    leek.parent = arm
    leek.parent_type = "BONE"
    leek.parent_bone = "右手首"
    leek.scale = (1.0 / 112.98, 1.0 / 112.98, 1.0 / 112.98)
    leek.location = (0.0, 0.0, 0.001)
    leek.rotation_euler = (math.radians(20), 0.0, 0.0)
    leek.hide_render = True
    return leek


BASE_ARM_LOC = mathutils.Vector((0.0, 0.00026485, 0.00401848))
PARENT_SCALE = 112.97715759


def set_world_offset(arm: bpy.types.Object, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> None:
    """Shift armature by (dx, dy, dz) in world meters, compensating for parent scale."""
    arm.location = (
        BASE_ARM_LOC.x + dx / PARENT_SCALE,
        BASE_ARM_LOC.y + dy / PARENT_SCALE,
        BASE_ARM_LOC.z + dz / PARENT_SCALE,
    )


def reset_pose(arm: bpy.types.Object, leek: bpy.types.Object) -> None:
    set_world_offset(arm, 0.0, 0.0, 0.0)
    arm.rotation_euler = (0.0, 0.0, 0.0)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)
    leek.hide_render = True


def rot_world(arm: bpy.types.Object, bone_name: str, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> None:
    """Apply world-space Euler rotation (degrees: X=pitch, Y=roll/tilt, Z=yaw) to a pose bone."""
    pb = arm.pose.bones.get(bone_name)
    if pb is None:
        return
    # World rotation matrix
    w_rot = mathutils.Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ").to_matrix()
    # Convert world rotation into bone's local rest space: R_local = M_bone^T * R_world * M_bone
    m_bone = pb.bone.matrix_local.to_3x3()
    local_rot = m_bone.transposed() @ w_rot @ m_bone
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = local_rot.to_quaternion()


def apply_relaxed_arms(arm: bpy.types.Object, extra_l: tuple[float, float, float] = (0, 0, 0), extra_r: tuple[float, float, float] = (0, 0, 0)) -> None:
    """Lower A-pose arms cleanly down to Miku's sides (Y rotation lowers arms along X)."""
    rot_world(arm, "左肩", 0, 6, 0)
    rot_world(arm, "右肩", 0, -6, 0)
    rot_world(arm, "左腕", extra_l[0], 44 + extra_l[1], extra_l[2])
    rot_world(arm, "右腕", extra_r[0], -44 + extra_r[1], extra_r[2])
    rot_world(arm, "左ひじ", 0, 6, -8)
    rot_world(arm, "右ひじ", 0, -6, 8)


def apply_hair_sway(arm: bpy.types.Object, sway_deg: float = 0.0, lift_deg: float = 0.0) -> None:
    for i, bname in enumerate(["左髪１", "左髪２", "左髪３", "左髪４"], start=1):
        rot_world(arm, bname, lift_deg * 0.4, sway_deg * (0.4 + 0.15 * i) - lift_deg * 0.5, 0)
    for i, bname in enumerate(["右髪１", "右髪２", "右髪３", "右髪４"], start=1):
        rot_world(arm, bname, lift_deg * 0.4, sway_deg * (0.4 + 0.15 * i) + lift_deg * 0.5, 0)
    rot_world(arm, "tie1", lift_deg * 0.3, sway_deg * 0.5, 0)
    rot_world(arm, "tie2", lift_deg * 0.2, sway_deg * 0.7, 0)


def apply_pose(arm: bpy.types.Object, leek: bpy.types.Object, anim: str, idx: int, total: int) -> None:
    reset_pose(arm, leek)
    phase = (idx / max(1, total)) * math.tau

    if anim == "idle":
        breath = math.sin(phase)
        apply_relaxed_arms(arm, extra_l=(0, breath * 2.5, 0), extra_r=(0, -breath * 2.5, 0))
        rot_world(arm, "上半身2", breath * 1.8, 0, 0)
        rot_world(arm, "頭", breath * 1.5, math.sin(phase * 0.5) * 3.0, 0)
        apply_hair_sway(arm, sway_deg=breath * 4.0)

    elif anim == "walk":
        # Turn Miku 3/4 to the right (+X) so walking looks super natural!
        arm.rotation_euler = (0.0, 0.0, math.radians(52))
        s = math.sin(phase)
        c = math.cos(phase)
        set_world_offset(arm, 0.0, 0.0, abs(s) * 0.06)
        apply_relaxed_arms(arm, extra_l=(s * 24, 0, s * 14), extra_r=(-s * 24, 0, -s * 14))
        rot_world(arm, "左足", -s * 28, 0, 0)
        rot_world(arm, "左ひざ", max(0.0, s) * 36 + 6, 0, 0)
        rot_world(arm, "右足", s * 28, 0, 0)
        rot_world(arm, "右ひざ", max(0.0, -s) * 36 + 6, 0, 0)
        rot_world(arm, "上半身", 4.0, 0, -s * 8.0)
        rot_world(arm, "頭", -2.0, 0, -28.0)  # glance slightly toward viewer
        apply_hair_sway(arm, sway_deg=c * 8.0, lift_deg=6.0)

    elif anim in ("sit_taskbar", "sit_window"):
        s = math.sin(phase)
        # Drop hips down so she sits right on the bottom edge / window titlebar!
        set_world_offset(arm, 0.0, 0.0, -0.36)
        rot_world(arm, "下半身", -6, 0, 0)
        rot_world(arm, "上半身", 6 + s * 1.5, 0, 0)
        # Thighs forward (-82 deg X), knees bent down (+82 deg X) with gentle foot kick!
        rot_world(arm, "左足", -82, 4, 0)
        rot_world(arm, "左ひざ", 78 + s * 10, 0, 0)
        rot_world(arm, "右足", -82, -4, 0)
        rot_world(arm, "右ひざ", 78 - s * 10, 0, 0)
        # Lift front skirt bones slightly so thighs don't clip
        for sk in ("スカート_0_0", "スカート_1_0", "スカート_12_0", "スカート_13_0", "スカート_14_0", "スカート_15_0", "スカート_11_0"):
            rot_world(arm, sk, -35, 0, 0)
        apply_relaxed_arms(arm, extra_l=(-18, -6, 12), extra_r=(-18, 6, -12))
        rot_world(arm, "頭", 3 + s * 2.0, s * 4.0, 0)
        apply_hair_sway(arm, sway_deg=s * 3.5)

    elif anim == "drag":
        s = math.sin(phase)
        arm.rotation_euler = (0.0, math.radians(s * 6.0), 0.0)
        # Arms slightly out in surprise, legs kicking playfully
        rot_world(arm, "左腕", -15, 16, 0)
        rot_world(arm, "右腕", -15, -16, 0)
        rot_world(arm, "左ひじ", -25, 0, -18)
        rot_world(arm, "右ひじ", -25, 0, 18)
        rot_world(arm, "左足", -18 + s * 22, 6, 0)
        rot_world(arm, "左ひざ", 26 + abs(s) * 20, 0, 0)
        rot_world(arm, "右足", -18 - s * 22, -6, 0)
        rot_world(arm, "右ひざ", 26 + abs(s) * 20, 0, 0)
        rot_world(arm, "頭", -6, s * 8.0, 0)
        apply_hair_sway(arm, sway_deg=s * 12.0, lift_deg=18.0)

    elif anim == "fall":
        s = math.sin(phase)
        rot_world(arm, "左腕", -10, -28, 0)
        rot_world(arm, "右腕", -10, 28, 0)
        rot_world(arm, "左ひじ", -20, 0, -15)
        rot_world(arm, "右ひじ", -20, 0, 15)
        rot_world(arm, "左足", -14 + s * 10, 8, 0)
        rot_world(arm, "左ひざ", 32, 0, 0)
        rot_world(arm, "右足", -14 - s * 10, -8, 0)
        rot_world(arm, "右ひざ", 32, 0, 0)
        apply_hair_sway(arm, sway_deg=s * 8.0, lift_deg=26.0)

    elif anim == "land":
        crouch = [1.0, 0.5, 0.0][min(idx, 2)]
        set_world_offset(arm, 0.0, 0.0, -crouch * 0.22)
        rot_world(arm, "左足", -35 * crouch, 4, 0)
        rot_world(arm, "左ひざ", 65 * crouch, 0, 0)
        rot_world(arm, "右足", -35 * crouch, -4, 0)
        rot_world(arm, "右ひざ", 65 * crouch, 0, 0)
        rot_world(arm, "上半身", 14 * crouch, 0, 0)
        apply_relaxed_arms(arm, extra_l=(0, -14 * crouch, 0), extra_r=(0, 14 * crouch, 0))
        apply_hair_sway(arm, lift_deg=12 * crouch)

    elif anim in ("jump_to_window", "jump_off_window"):
        t = idx / max(1, total - 1)
        rot_world(arm, "左腕", -20, -20 * (1 - t) + 15 * t, 0)
        rot_world(arm, "右腕", -20, 20 * (1 - t) - 15 * t, 0)
        rot_world(arm, "左足", -32, 4, 0)
        rot_world(arm, "左ひざ", 58, 0, 0)
        rot_world(arm, "右足", -18, -4, 0)
        rot_world(arm, "右ひざ", 35, 0, 0)
        apply_hair_sway(arm, lift_deg=20.0)

    elif anim == "greet":
        s = math.sin(phase * 2.0)
        # Left arm relaxed, right arm raised waving cheerfully!
        apply_relaxed_arms(arm)
        rot_world(arm, "右肩", 0, 15, 0)
        rot_world(arm, "右腕", -18, 42, -10)
        rot_world(arm, "右ひじ", -25, 35 + s * 22, 18)
        rot_world(arm, "頭", -4, -10 + s * 4.0, 6)
        rot_world(arm, "上半身", -3, -4, 0)
        apply_hair_sway(arm, sway_deg=s * 7.0)

    elif anim == "dance_miku":
        # Iconic "I'm thinking Miku, Miku, oo-ee-oo" left-right sway dance!
        s = math.sin(phase)
        bounce = abs(math.cos(phase))
        set_world_offset(arm, s * 0.16, 0.0, bounce * 0.08)
        rot_world(arm, "上半身", -4, s * 14.0, s * 8.0)
        rot_world(arm, "頭", -4, -s * 16.0, -s * 6.0)
        # Cute raised rhythmic arms swaying with beat
        rot_world(arm, "左腕", -26, -10 + s * 28, -14)
        rot_world(arm, "左ひじ", -42, -20 + s * 18, -22)
        rot_world(arm, "右腕", -26, 10 + s * 28, 14)
        rot_world(arm, "右ひじ", -42, 20 + s * 18, 22)
        rot_world(arm, "左足", -10 * bounce, s * 8, 0)
        rot_world(arm, "左ひざ", 18 * bounce, 0, 0)
        rot_world(arm, "右足", -10 * bounce, s * 8, 0)
        rot_world(arm, "右ひざ", 18 * bounce, 0, 0)
        apply_hair_sway(arm, sway_deg=-s * 20.0, lift_deg=10.0 * bounce)

    elif anim == "special_leek":
        s = math.sin(phase)
        leek.hide_render = False
        apply_relaxed_arms(arm)
        rot_world(arm, "右肩", 0, 10, 0)
        rot_world(arm, "右腕", -35, 18, -10)
        rot_world(arm, "右ひじ", -45 + s * 25, 10, 15)
        rot_world(arm, "頭", -3, -6 + s * 5, 4)
        rot_world(arm, "上半身", 0, s * 5, 0)
        apply_hair_sway(arm, sway_deg=s * 9.0)

    elif anim == "sleep":
        s = math.sin(phase)
        set_world_offset(arm, 0.0, 0.0, -0.36)
        rot_world(arm, "下半身", -6, 0, 0)
        rot_world(arm, "上半身", 14 + s * 2.0, 0, 0)
        rot_world(arm, "左足", -82, 4, 0)
        rot_world(arm, "左ひざ", 80, 0, 0)
        rot_world(arm, "右足", -82, -4, 0)
        rot_world(arm, "右ひざ", 80, 0, 0)
        for sk in ("スカート_0_0", "スカート_1_0", "スカート_12_0", "スカート_13_0", "スカート_14_0", "スカート_15_0", "スカート_11_0"):
            rot_world(arm, sk, -35, 0, 0)
        apply_relaxed_arms(arm, extra_l=(-22, -4, 14), extra_r=(-22, 4, -14))
        rot_world(arm, "首", 16, 0, 0)
        rot_world(arm, "頭", 18 + s * 3.0, 8, 0)
        apply_hair_sway(arm, sway_deg=s * 2.0)

    elif anim == "track_mouse":
        # 5 cols x 3 rows = 15 frames
        col = idx % 5
        row = idx // 5
        # col 0 = viewer's left (-X) -> yaw negative Z; col 4 = viewer's right (+X) -> yaw positive Z
        yaw = (col - 2) * 16.0
        pitch = (row - 1) * 14.0
        apply_relaxed_arms(arm)
        rot_world(arm, "上半身2", pitch * 0.15, 0, yaw * 0.18)
        rot_world(arm, "首", pitch * 0.35, 0, yaw * 0.35)
        rot_world(arm, "頭", pitch * 0.55, -yaw * 0.12, yaw * 0.55)
        rot_world(arm, "左目", pitch * 0.4, 0, yaw * 0.35)
        rot_world(arm, "右目", pitch * 0.4, 0, yaw * 0.35)
        apply_hair_sway(arm, sway_deg=-yaw * 0.15)


def pack_sheet_with_blender(frame_paths: list[Path], out_path: Path) -> None:
    """Pack horizontal RGBA sprite sheet using pure Blender image buffers (no external PIL needed)."""
    count = len(frame_paths)
    sheet_w = FRAME_SIZE * count
    sheet_h = FRAME_SIZE
    out_img = bpy.data.images.new("SheetTmp", width=sheet_w, height=sheet_h, alpha=True)
    # Use a flat bytearray / list buffer
    buf = [0.0] * (sheet_w * sheet_h * 4)

    for i, fp in enumerate(frame_paths):
        im = bpy.data.images.load(str(fp))
        px = list(im.pixels)
        x_off = i * FRAME_SIZE
        for y in range(sheet_h):
            src_start = y * FRAME_SIZE * 4
            dst_start = (y * sheet_w + x_off) * 4
            buf[dst_start : dst_start + FRAME_SIZE * 4] = px[src_start : src_start + FRAME_SIZE * 4]
        bpy.data.images.remove(im)
        fp.unlink(missing_ok=True)

    out_img.pixels.foreach_set(buf)
    out_img.filepath_raw = str(out_path)
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    arm, leek = setup_scene()
    scene = bpy.context.scene

    specs = [
        ("idle", 10, 10, True, {}),
        ("walk", 8, 14, True, {}),
        ("sit_taskbar", 8, 10, True, {}),
        ("sit_window", 8, 10, True, {}),
        ("drag", 6, 16, True, {}),
        ("fall", 4, 14, True, {}),
        ("land", 3, 16, False, {}),
        ("jump_to_window", 4, 14, False, {}),
        ("jump_off_window", 4, 14, False, {}),
        ("greet", 8, 14, False, {}),
        ("dance_miku", 12, 16, True, {}),
        ("special_leek", 8, 14, True, {}),
        ("sleep", 6, 6, True, {}),
        ("track_mouse", 15, 24, False, {"grid_cols": 5, "grid_rows": 3}),
    ]

    manifest = {
        "frame_width": FRAME_SIZE,
        "frame_height": FRAME_SIZE,
        "display_width": DISPLAY_SIZE,
        "display_height": DISPLAY_SIZE,
        "head_anchor": [0.5, 0.22],
        "sit_hips_ratio": 0.67,
        "animations": {},
    }

    for anim_name, count, fps, loop, extra in specs:
        # Reuse sit_taskbar sheet for sit_window to save render time & RAM!
        if anim_name == "sit_window":
            manifest["animations"][anim_name] = {
                "file": "sit_taskbar.png",
                "frames": count,
                "fps": fps,
                "loop": loop,
            }
            continue
        if anim_name == "jump_off_window":
            manifest["animations"][anim_name] = {
                "file": "jump_to_window.png",
                "frames": count,
                "fps": fps,
                "loop": loop,
            }
            continue

        frame_paths: list[Path] = []
        for idx in range(count):
            apply_pose(arm, leek, anim_name, idx, count)
            bpy.context.view_layer.update()
            fp = TMP_DIR / f"{anim_name}_{idx:02d}.png"
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            frame_paths.append(fp)

        sheet_path = OUT_DIR / f"{anim_name}.png"
        pack_sheet_with_blender(frame_paths, sheet_path)
        entry = {
            "file": f"{anim_name}.png",
            "frames": count,
            "fps": fps,
            "loop": loop,
        }
        entry.update(extra)
        manifest["animations"][anim_name] = entry
        print(f"RENDERED_SHEET: {anim_name} ({count} frames)")

    (OUT_DIR / "animations.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    try:
        TMP_DIR.rmdir()
    except OSError:
        pass
    print("ALL_SHEETS_DONE")


if __name__ == "__main__":
    main()
