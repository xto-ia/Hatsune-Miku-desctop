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
    """Create an iconic 3D Hatsune Miku leek (white bulb + green stalk + V-shaped leaves)."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.025, depth=0.44, location=(0, 0, 0))
    leek = bpy.context.active_object
    leek.name = "MikuLeek"

    # Build simple green leaf tips joined to top of leek
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.026, radius2=0.004, depth=0.22, location=(-0.03, 0, 0.28), rotation=(0, math.radians(-22), 0))
    leaf1 = bpy.context.active_object
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.024, radius2=0.004, depth=0.20, location=(0.03, 0, 0.27), rotation=(0, math.radians(24), 0))
    leaf2 = bpy.context.active_object

    bpy.ops.object.select_all(action="DESELECT")
    leek.select_set(True)
    leaf1.select_set(True)
    leaf2.select_set(True)
    bpy.context.view_layer.objects.active = leek
    bpy.ops.object.join()

    mat = bpy.data.materials.new("LeekMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.42
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.95, 0.98, 0.92, 1.0)
    ramp.color_ramp.elements[1].position = 0.52
    ramp.color_ramp.elements[1].color = (0.18, 0.72, 0.16, 1.0)
    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.10
    leek.data.materials.append(mat)

    leek.hide_render = True
    return leek


def _attach_leek_to_right_hand(arm: bpy.types.Object, leek: bpy.types.Object, tilt_deg: float = 0.0) -> None:
    """Snap leek directly into Miku's evaluated right palm/fingers in world coordinates."""
    bpy.context.view_layer.update()
    pb = arm.pose.bones.get("右中指１") or arm.pose.bones.get("右手首")
    if pb is None:
        return
    palm_world = arm.matrix_world @ pb.matrix
    pos = palm_world.translation
    leek.location = (pos.x, pos.y - 0.02, pos.z + 0.12)
    leek.rotation_euler = (math.radians(10.0), math.radians(-14.0 + tilt_deg), 0.0)
    leek.hide_render = False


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


def apply_hair_gravity(
    arm: bpy.types.Object,
    head_rx: float = 0.0,
    head_ry: float = 0.0,
    sway_deg: float = 0.0,
    lift_deg: float = 0.0,
) -> None:
    """Keep twintails hanging physically downward under gravity with subtle damped sway.

    Rule (ANIMATIONS_GUIDE.md): counter-rotate upper hair bones against head tilt so tails
    always point down (-Z), and cap sway/lift so hair never sticks out unnaturally.
    """
    sway = max(-5.0, min(5.0, sway_deg))
    lift = max(0.0, min(10.0, lift_deg))
    # Counter-rotate segment 1 against head pitch/roll so gravity keeps tails vertical
    comp_x = -head_rx * 0.75
    comp_y = -head_ry * 0.80

    rot_world(arm, "左髪１", comp_x + lift * 0.25, comp_y + sway * 0.45 - lift * 0.35, 0)
    rot_world(arm, "左髪２", lift * 0.15, sway * 0.35 - lift * 0.25, 0)
    rot_world(arm, "左髪３", 0, sway * 0.20, 0)
    rot_world(arm, "左髪４", 0, sway * 0.10, 0)

    rot_world(arm, "右髪１", comp_x + lift * 0.25, comp_y + sway * 0.45 + lift * 0.35, 0)
    rot_world(arm, "右髪２", lift * 0.15, sway * 0.35 + lift * 0.25, 0)
    rot_world(arm, "右髪３", 0, sway * 0.20, 0)
    rot_world(arm, "右髪４", 0, sway * 0.10, 0)

    rot_world(arm, "tie1", lift * 0.2, sway * 0.35, 0)
    rot_world(arm, "tie2", lift * 0.1, sway * 0.45, 0)


def apply_pose(arm: bpy.types.Object, leek: bpy.types.Object, anim: str, idx: int, total: int) -> None:
    reset_pose(arm, leek)
    phase = (idx / max(1, total)) * math.tau

    if anim == "idle":
        breath = math.sin(phase)
        apply_relaxed_arms(arm, extra_l=(0, breath * 2.0, 0), extra_r=(0, -breath * 2.0, 0))
        rot_world(arm, "上半身2", breath * 1.5, 0, 0)
        head_rx = breath * 1.2
        head_ry = math.sin(phase * 0.5) * 2.5
        rot_world(arm, "頭", head_rx, head_ry, 0)
        apply_hair_gravity(arm, head_rx=head_rx, head_ry=head_ry, sway_deg=breath * 2.0)

    elif anim == "walk":
        # Natural anime 3/4 walk cycle facing right (+X)
        arm.rotation_euler = (0.0, 0.0, math.radians(34))
        s = math.sin(phase)
        c = math.cos(phase)
        # Gentle vertical step bounce (two peaks per stride)
        set_world_offset(arm, 0.0, 0.0, abs(s) * 0.035)
        # Natural forward/back leg swing (negative X = thigh forward, positive X = shin back)
        l_thigh = -s * 22.0
        r_thigh = s * 22.0
        l_knee = max(0.0, -c) * 28.0 + 5.0
        r_knee = max(0.0, c) * 28.0 + 5.0
        rot_world(arm, "左足", l_thigh, 0, 0)
        rot_world(arm, "左ひざ", l_knee, 0, 0)
        rot_world(arm, "右足", r_thigh, 0, 0)
        rot_world(arm, "右ひざ", r_knee, 0, 0)
        # Opposite arm swing (relaxed arms at sides swinging forward/back gently)
        apply_relaxed_arms(arm, extra_l=(s * 18.0, 0, 0), extra_r=(-s * 18.0, 0, 0))
        rot_world(arm, "左ひじ", -12.0 - max(0.0, -s) * 12.0, 4, -6)
        rot_world(arm, "右ひじ", -12.0 - max(0.0, s) * 12.0, -4, 6)
        # Slight torso lean and counter-twist
        rot_world(arm, "上半身", 3.0, 0, -s * 5.0)
        rot_world(arm, "頭", -2.0, 0, -14.0)
        apply_hair_gravity(arm, head_rx=-2.0, head_ry=0.0, sway_deg=c * 3.0, lift_deg=2.0)

    elif anim in ("sit_taskbar", "sit_window"):
        s = math.sin(phase)
        set_world_offset(arm, 0.0, 0.0, -0.36)
        rot_world(arm, "下半身", -6, 0, 0)
        rot_world(arm, "上半身", 6 + s * 1.5, 0, 0)
        rot_world(arm, "左足", -82, 4, 0)
        rot_world(arm, "左ひざ", 78 + s * 8, 0, 0)
        rot_world(arm, "右足", -82, -4, 0)
        rot_world(arm, "右ひざ", 78 - s * 8, 0, 0)
        for sk in ("スカート_0_0", "スカート_1_0", "スカート_12_0", "スカート_13_0", "スカート_14_0", "スカート_15_0", "スカート_11_0"):
            rot_world(arm, sk, -35, 0, 0)
        apply_relaxed_arms(arm, extra_l=(-18, -6, 12), extra_r=(-18, 6, -12))
        head_rx = 3 + s * 1.5
        head_ry = s * 3.0
        rot_world(arm, "頭", head_rx, head_ry, 0)
        apply_hair_gravity(arm, head_rx=head_rx, head_ry=head_ry, sway_deg=s * 1.8)

    elif anim == "drag":
        # Calm dangling pose: relaxed arms, zero baked body tilt (pendulum handles swing),
        # legs gently swinging forward and backward in alternating rhythm.
        s = math.sin(phase)
        apply_relaxed_arms(arm, extra_l=(-6, -5, 4), extra_r=(-6, 5, -4))
        rot_world(arm, "上半身", 2.0, 0, 0)
        rot_world(arm, "左足", -6.0 + s * 15.0, 2.0, 0)
        rot_world(arm, "左ひざ", 12.0 + max(0.0, -s) * 10.0, 0, 0)
        rot_world(arm, "右足", -6.0 - s * 15.0, -2.0, 0)
        rot_world(arm, "右ひざ", 12.0 + max(0.0, s) * 10.0, 0, 0)
        head_rx = 2.0 + math.cos(phase) * 1.5
        rot_world(arm, "頭", head_rx, 0, 0)
        apply_hair_gravity(arm, head_rx=head_rx, head_ry=0.0, sway_deg=s * 1.5, lift_deg=1.5)

    elif anim == "fall":
        s = math.sin(phase)
        rot_world(arm, "左腕", -10, -24, 0)
        rot_world(arm, "右腕", -10, 24, 0)
        rot_world(arm, "左ひじ", -20, 0, -15)
        rot_world(arm, "右ひじ", -20, 0, 15)
        rot_world(arm, "左足", -14 + s * 10, 8, 0)
        rot_world(arm, "左ひざ", 32, 0, 0)
        rot_world(arm, "右足", -14 - s * 10, -8, 0)
        rot_world(arm, "右ひざ", 32, 0, 0)
        apply_hair_gravity(arm, sway_deg=s * 3.0, lift_deg=10.0)

    elif anim == "land":
        crouch = [1.0, 0.5, 0.0][min(idx, 2)]
        set_world_offset(arm, 0.0, 0.0, -crouch * 0.22)
        rot_world(arm, "左足", -35 * crouch, 4, 0)
        rot_world(arm, "左ひざ", 65 * crouch, 0, 0)
        rot_world(arm, "右足", -35 * crouch, -4, 0)
        rot_world(arm, "右ひざ", 65 * crouch, 0, 0)
        rot_world(arm, "上半身", 14 * crouch, 0, 0)
        apply_relaxed_arms(arm, extra_l=(0, -14 * crouch, 0), extra_r=(0, 14 * crouch, 0))
        apply_hair_gravity(arm, head_rx=14 * crouch, lift_deg=5 * crouch)

    elif anim in ("jump_to_window", "jump_off_window"):
        t = idx / max(1, total - 1)
        rot_world(arm, "左腕", -20, -18 * (1 - t) + 15 * t, 0)
        rot_world(arm, "右腕", -20, 18 * (1 - t) - 15 * t, 0)
        rot_world(arm, "左足", -32, 4, 0)
        rot_world(arm, "左ひざ", 58, 0, 0)
        rot_world(arm, "右足", -18, -4, 0)
        rot_world(arm, "右ひざ", 35, 0, 0)
        apply_hair_gravity(arm, lift_deg=8.0)

    elif anim == "greet":
        s = math.sin(phase * 2.0)
        apply_relaxed_arms(arm)
        rot_world(arm, "右肩", 0, 12, 0)
        rot_world(arm, "右腕", -18, 38, -10)
        rot_world(arm, "右ひじ", -25, 32 + s * 20, 18)
        head_rx, head_ry = -3.0, -8.0 + s * 3.0
        rot_world(arm, "頭", head_rx, head_ry, 5.0)
        rot_world(arm, "上半身", -2.0, -3.0, 0)
        apply_hair_gravity(arm, head_rx=head_rx, head_ry=head_ry - 3.0, sway_deg=s * 2.5)

    elif anim == "dance_miku":
        # Iconic "I'm thinking Miku, Miku, oo-ee-oo" left-right sway dance with gravity-anchored hair!
        s = math.sin(phase)
        bounce = abs(math.cos(phase))
        set_world_offset(arm, s * 0.14, 0.0, bounce * 0.06)
        torso_ry = s * 12.0
        head_ry = -s * 14.0
        rot_world(arm, "上半身", -3, torso_ry, s * 6.0)
        rot_world(arm, "頭", -3, head_ry, -s * 5.0)
        rot_world(arm, "左腕", -24, -8 + s * 24, -12)
        rot_world(arm, "左ひじ", -38, -18 + s * 16, -20)
        rot_world(arm, "右腕", -24, 8 + s * 24, 12)
        rot_world(arm, "右ひじ", -38, 18 + s * 16, 20)
        rot_world(arm, "左足", -8 * bounce, s * 6, 0)
        rot_world(arm, "左ひざ", 14 * bounce, 0, 0)
        rot_world(arm, "右足", -8 * bounce, s * 6, 0)
        rot_world(arm, "右ひざ", 14 * bounce, 0, 0)
        apply_hair_gravity(arm, head_rx=-6.0, head_ry=torso_ry + head_ry, sway_deg=-s * 4.5, lift_deg=3.0 * bounce)

    elif anim == "special_leek":
        s = math.sin(phase)
        apply_relaxed_arms(arm)
        # Raise right arm in front of chest and wave the leek right in her hand!
        rot_world(arm, "右肩", 0, 8, 0)
        rot_world(arm, "右腕", -42, -12, -16)
        rot_world(arm, "右ひじ", -36 + s * 22, 16, 20)
        rot_world(arm, "右手首", 0, s * 16, 0)
        # Curl right fingers gently around the leek stem
        for finger in ("右人指１", "右人指２", "右中指１", "右中指２", "右薬指１", "右薬指２", "右小指１", "右小指２"):
            rot_world(arm, finger, 0, -45, 0)
        head_rx, head_ry = -2.0, -5.0 + s * 4.0
        rot_world(arm, "頭", head_rx, head_ry, 4.0)
        rot_world(arm, "上半身", 0, s * 4.0, 0)
        apply_hair_gravity(arm, head_rx=head_rx, head_ry=head_ry + s * 4.0, sway_deg=s * 3.0)
        _attach_leek_to_right_hand(arm, leek, tilt_deg=s * 18.0)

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
        head_rx, head_ry = 18 + s * 2.5, 6.0
        rot_world(arm, "頭", head_rx, head_ry, 0)
        apply_hair_gravity(arm, head_rx=14 + 16 + head_rx, head_ry=head_ry, sway_deg=s * 1.0)

    elif anim == "track_mouse":
        col = idx % 5
        row = idx // 5
        yaw = (col - 2) * 15.0
        pitch = (row - 1) * 13.0
        apply_relaxed_arms(arm)
        rot_world(arm, "上半身2", pitch * 0.15, 0, yaw * 0.16)
        rot_world(arm, "首", pitch * 0.35, 0, yaw * 0.35)
        head_rx = pitch * 0.50
        head_ry = -yaw * 0.10
        rot_world(arm, "頭", head_rx, head_ry, yaw * 0.52)
        rot_world(arm, "左目", pitch * 0.4, 0, yaw * 0.35)
        rot_world(arm, "右目", pitch * 0.4, 0, yaw * 0.35)
        apply_hair_gravity(arm, head_rx=pitch, head_ry=head_ry, sway_deg=0.0)

    elif anim == "track_mouse_sit":
        col = idx % 5
        row = idx // 5
        yaw = (col - 2) * 15.0
        pitch = (row - 1) * 13.0
        set_world_offset(arm, 0.0, 0.0, -0.36)
        rot_world(arm, "下半身", -6, 0, 0)
        rot_world(arm, "上半身", 6 + pitch * 0.10, 0, yaw * 0.12)
        rot_world(arm, "左足", -82, 4, 0)
        rot_world(arm, "左ひざ", 78, 0, 0)
        rot_world(arm, "右足", -82, -4, 0)
        rot_world(arm, "右ひざ", 78, 0, 0)
        for sk in ("スカート_0_0", "スカート_1_0", "スカート_12_0", "スカート_13_0", "スカート_14_0", "スカート_15_0", "スカート_11_0"):
            rot_world(arm, sk, -35, 0, 0)
        apply_relaxed_arms(arm, extra_l=(-18, -6, 12), extra_r=(-18, 6, -12))
        rot_world(arm, "首", pitch * 0.35, 0, yaw * 0.35)
        head_rx = pitch * 0.50
        head_ry = -yaw * 0.10
        rot_world(arm, "頭", head_rx, head_ry, yaw * 0.52)
        rot_world(arm, "左目", pitch * 0.4, 0, yaw * 0.35)
        rot_world(arm, "右目", pitch * 0.4, 0, yaw * 0.35)
        apply_hair_gravity(arm, head_rx=6 + pitch, head_ry=head_ry, sway_deg=0.0)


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
        ("drag", 8, 12, True, {}),
        ("fall", 4, 14, True, {}),
        ("land", 3, 16, False, {}),
        ("jump_to_window", 4, 14, False, {}),
        ("jump_off_window", 4, 14, False, {}),
        ("greet", 8, 14, False, {}),
        ("dance_miku", 12, 16, True, {}),
        ("special_leek", 8, 14, True, {}),
        ("sleep", 6, 6, True, {}),
        ("track_mouse", 15, 24, False, {"grid_cols": 5, "grid_rows": 3}),
        ("track_mouse_sit", 15, 24, False, {"grid_cols": 5, "grid_rows": 3}),
    ]

    manifest = {
        "frame_width": FRAME_SIZE,
        "frame_height": FRAME_SIZE,
        "display_width": DISPLAY_SIZE,
        "display_height": DISPLAY_SIZE,
        "head_anchor": [0.5, 0.22],
        "sit_head_anchor": [0.5, 0.34],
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
