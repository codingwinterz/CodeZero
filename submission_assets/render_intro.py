"""
CodeZero — Pixar / Stylized 3D Animated Intro in Blender 5.3
14 seconds (420 frames @ 1920x1080, 30 fps) rendered headless via:
  Preview stills (75, 210, 350):
    blender --background --python submission_assets/render_intro.py -- --preview
  Full 420-frame MP4:
    blender --background --python submission_assets/render_intro.py
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

# Parse CLI args after "--"
ARGV = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
PREVIEW_MODE = "--preview" in ARGV

ASSETS_DIR = Path(__file__).resolve().parent
PREVIEW_DIR = ASSETS_DIR / "blender_preview"
OUTPUT_MP4 = ASSETS_DIR / "intro_blender.mp4"

FPS = 30
TOTAL_FRAMES = 420


# =============================================================================
# Scene Reset & Render / Color Management / World Mist Setup
# =============================================================================
def reset_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.fps = FPS
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100

    # Blender 5.3 EEVEE (prefer BLENDER_EEVEE_NEXT, fallback BLENDER_EEVEE)
    available_engines = {e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items}
    if "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    else:
        scene.render.engine = "BLENDER_EEVEE"

    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    if hasattr(scene.eevee, "use_shadows"):
        scene.eevee.use_shadows = True
    if hasattr(scene.eevee, "use_volumetric_shadows"):
        scene.eevee.use_volumetric_shadows = True
    if hasattr(scene.eevee, "volumetric_tile_size"):
        scene.eevee.volumetric_tile_size = "4"

    # AgX Color Management with Medium High Contrast
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.look = "Medium High Contrast"
        except Exception:
            scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.25

    # World: Deep night sky + subtle Principled Volume mist (density 0.012)
    world = bpy.data.worlds.new("CodeZeroNightWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.010, 0.022, 0.052, 1.0)
    bg.inputs["Strength"].default_value = 0.55

    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.48, 0.68, 1.0, 1.0)
    vol.inputs["Density"].default_value = 0.012
    vol.inputs["Anisotropy"].default_value = 0.58

    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    # Subtle Compositor Glare (Fog Glow) for Pixar atmospheric bloom on lights & beacons
    try:
        scene.use_nodes = True
        cnt = scene.node_tree
        if cnt is not None:
            cnt.nodes.clear()
            rl = cnt.nodes.new("CompositorNodeRLayers")
            glare = cnt.nodes.new("CompositorNodeGlare")
            glare.glare_type = "FOG_GLOW"
            if hasattr(glare, "quality"):
                glare.quality = "HIGH"
            if hasattr(glare, "threshold"):
                glare.threshold = 1.15
            if hasattr(glare, "size"):
                glare.size = 7
            if hasattr(glare, "mix"):
                glare.mix = 0.0
            comp = cnt.nodes.new("CompositorNodeComposite")
            cnt.links.new(rl.outputs["Image"], glare.inputs["Image"])
            cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])
    except Exception as exc:
        print(f"[WARN] Compositor glare skipped: {exc}")

    return scene


# =============================================================================
# Material & Geometry Helpers
# =============================================================================
def make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.4,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    subsurface: float = 0.0,
    coat: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if subsurface > 0.0 and "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    return mat


def make_wet_asphalt_mat() -> bpy.types.Material:
    mat = bpy.data.materials.new("WetAsphaltMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.025, 0.032, 0.048, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.35
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.08

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (0.35, 0.14, 0.35)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.58

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.38
    ramp.color_ramp.elements[0].color = (0.06, 0.06, 0.06, 1.0)  # Mirror-like wet puddles
    ramp.color_ramp.elements[1].position = 0.66
    ramp.color_ramp.elements[1].color = (0.38, 0.38, 0.38, 1.0)  # Damp asphalt

    # Fine asphalt micro-grain bump
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 45.0
    grain.inputs["Detail"].default_value = 6.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.02

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])

    nt.links.new(tex_coord.outputs["Object"], grain.inputs["Vector"])
    nt.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def shade_smooth(obj: bpy.types.Object) -> None:
    if obj.type != "MESH":
        return
    for poly in obj.data.polygons:
        poly.use_smooth = True


def add_bevel(obj: bpy.types.Object, width: float = 0.08, segments: int = 3) -> None:
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    shade_smooth(obj)


def add_subsurf(obj: bpy.types.Object, levels: int = 2) -> None:
    mod = obj.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    shade_smooth(obj)


def make_cube(name: str, loc, scale, mat, bevel: float = 0.06, subsurf: int = 0, parent=None) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    if mat:
        obj.data.materials.append(mat)
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=3)
    if subsurf > 0:
        add_subsurf(obj, levels=subsurf)
    if parent:
        obj.parent = parent
    return obj


def make_sphere(name: str, loc, radius: float, scale=(1, 1, 1), mat=None, subsurf: int = 1, parent=None) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=radius, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    if mat:
        obj.data.materials.append(mat)
    if subsurf > 0:
        add_subsurf(obj, levels=subsurf)
    else:
        shade_smooth(obj)
    if parent:
        obj.parent = parent
    return obj


def make_cylinder(name: str, loc, radius: float, depth: float, rot=(0, 0, 0), mat=None, bevel: float = 0.0, parent=None) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=2)
    else:
        shade_smooth(obj)
    if parent:
        obj.parent = parent
    return obj


def make_capsule_limb(name: str, loc, radius: float, length: float, rot=(0, 0, 0), mat=None, parent=None) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=radius, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    # Stretch cleanly into a rounded capsule-like cartoon limb
    obj.scale = (1.0, 1.0, max(1.0, length / (2.0 * radius)))
    bpy.ops.object.transform_apply(scale=True)
    obj.location = loc
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    add_subsurf(obj, levels=2)
    if parent:
        obj.parent = parent
    return obj


def make_3d_sign(
    name: str,
    text: str,
    subtext: str,
    loc: tuple[float, float, float],
    rot_z: float,
    accent_rgba: tuple[float, float, float, float],
    bg_rgba: tuple[float, float, float, float],
    board_w: float = 7.6,
    board_h: float = 2.0,
    text_size: float = 0.68,
) -> bpy.types.Object:
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (0.0, 0.0, rot_z)

    bg_mat = make_pbr_mat(f"{name}_BG", bg_rgba, roughness=0.35, metallic=0.1)
    border_mat = make_pbr_mat(f"{name}_Border", accent_rgba, roughness=0.2, emission=accent_rgba, emission_strength=6.5)
    txt_mat = make_pbr_mat(f"{name}_Txt", (1, 1, 1, 1), roughness=0.2, emission=(1, 1, 1, 1), emission_strength=7.5)
    sub_mat = make_pbr_mat(f"{name}_Sub", accent_rgba, roughness=0.2, emission=accent_rgba, emission_strength=5.5)

    # Beveled dark backing plate
    make_cube(f"{name}_Plate", (0, 0, 0), (board_w / 2, 0.14, board_h / 2), bg_mat, bevel=0.06, parent=root)
    # Glowing accent top & bottom trim bars
    make_cube(f"{name}_TopBar", (0, -0.15, board_h / 2 - 0.07), (board_w / 2 - 0.1, 0.04, 0.055), border_mat, bevel=0.02, parent=root)
    make_cube(f"{name}_BotBar", (0, -0.15, -board_h / 2 + 0.07), (board_w / 2 - 0.1, 0.04, 0.055), border_mat, bevel=0.02, parent=root)

    # Main 3D extruded text facing -Y (toward camera)
    bpy.ops.object.text_add(location=(0, -0.18, board_h * 0.14 if subtext else 0.0), rotation=(math.pi / 2, 0, 0))
    t_obj = bpy.context.active_object
    t_obj.name = f"{name}_MainText"
    t_obj.data.body = text
    t_obj.data.align_x = "CENTER"
    t_obj.data.align_y = "CENTER"
    t_obj.data.size = text_size
    t_obj.data.extrude = 0.035
    t_obj.data.bevel_depth = 0.012
    t_obj.data.materials.append(txt_mat)
    t_obj.parent = root

    if subtext:
        bpy.ops.object.text_add(location=(0, -0.18, -board_h * 0.22), rotation=(math.pi / 2, 0, 0))
        s_obj = bpy.context.active_object
        s_obj.name = f"{name}_SubText"
        s_obj.data.body = subtext
        s_obj.data.align_x = "CENTER"
        s_obj.data.align_y = "CENTER"
        s_obj.data.size = text_size * 0.56
        s_obj.data.extrude = 0.025
        s_obj.data.materials.append(sub_mat)
        s_obj.parent = root

    return root


def keyframe_emission_blink(mat: bpy.types.Material, start_f: int, end_f: int, period: int = 12, hi: float = 20.0, lo: float = 0.4, phase_offset: int = 0) -> None:
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    sock = bsdf.inputs["Emission Strength"]
    half = max(1, period // 2)
    for f in range(start_f, end_f + 1, half):
        on = (((f + phase_offset) // half) % 2) == 0
        sock.default_value = hi if on else lo
        sock.keyframe_insert("default_value", frame=f)


def set_bezier_interpolation(obj: bpy.types.Object) -> None:
    if not obj.animation_data or not obj.animation_data.action:
        return
    action = obj.animation_data.action
    # Blender 4.x / 5.x safe fcurve iteration
    fcurves = getattr(action, "fcurves", None)
    if fcurves is None and hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "BEZIER"
                            kp.handle_left_type = "AUTO_CLAMPED"
                            kp.handle_right_type = "AUTO_CLAMPED"
        return
    if fcurves:
        for fc in fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


# =============================================================================
# Build World Environment: NH-48 Wet Night Highway & Warm Streetlights
# =============================================================================
def build_highway() -> None:
    wet_asphalt = make_wet_asphalt_mat()
    ground_mat = make_pbr_mat("NightGround", (0.014, 0.024, 0.042, 1.0), roughness=0.88)
    curb_mat = make_pbr_mat("CurbConcrete", (0.09, 0.12, 0.18, 1.0), roughness=0.62)
    dash_mat = make_pbr_mat("LaneDash", (0.95, 0.96, 1.0, 1.0), roughness=0.25, emission=(0.85, 0.92, 1.0, 1.0), emission_strength=2.2)
    edge_mat = make_pbr_mat("EdgeStripe", (0.15, 0.72, 0.96, 1.0), roughness=0.25, emission=(0.15, 0.72, 0.96, 1.0), emission_strength=2.8)
    pole_mat = make_pbr_mat("LampPole", (0.14, 0.18, 0.26, 1.0), roughness=0.35, metallic=0.75)
    bulb_mat = make_pbr_mat("SodiumBulb", (1.0, 0.82, 0.48, 1.0), roughness=0.1, emission=(1.0, 0.72, 0.32, 1.0), emission_strength=24.0)

    # Outer dark terrain
    make_cube("Terrain", (0, 50, -0.35), (140, 140, 0.25), ground_mat, bevel=0.0)

    # Beveled wet asphalt highway deck (top surface cleanly at Z = 0.0)
    make_cube("NH48_Deck", (0, 50, -0.15), (7.6, 110, 0.15), wet_asphalt, bevel=0.12)

    # Beveled paved shoulders & curbs
    for sx in (-8.4, 8.4):
        make_cube(f"Shoulder_{sx}", (sx, 50, -0.09), (1.1, 110, 0.12), curb_mat, bevel=0.05)

    # Glowing dashed center markings + cyan edge stripes
    for y in range(-24, 118, 7):
        make_cube(f"Dash_{y}", (0, y, 0.008), (0.11, 1.45, 0.008), dash_mat, bevel=0.004)
    for ex in (-6.8, 6.8):
        make_cube(f"Edge_{ex}", (ex, 50, 0.008), (0.08, 108, 0.008), edge_mat, bevel=0.004)

    # Overhead Warm Streetlights (placed clear of Shot 2 bystander at Y=4.2!)
    lamp_ys = [-8, 14, 32, 50, 68, 86, 104]
    for idx, ly in enumerate(lamp_ys):
        for side in (-8.8, 8.8):
            d = 1.0 if side < 0 else -1.0
            make_cylinder(f"Pole_{ly}_{side}", (side, ly, 3.8), 0.11, 7.6, mat=pole_mat, bevel=0.02)
            make_cube(f"Arm_{ly}_{side}", (side + d * 1.35, ly, 7.55), (1.4, 0.09, 0.09), pole_mat, bevel=0.03)
            make_cube(f"Hood_{ly}_{side}", (side + d * 2.65, ly, 7.45), (0.48, 0.24, 0.12), pole_mat, bevel=0.04)
            make_cube(f"Bulb_{ly}_{side}", (side + d * 2.65, ly, 7.31), (0.36, 0.15, 0.05), bulb_mat, bevel=0.02)

            # Warm sodium Area light casting rich reflections onto wet puddles
            if (idx % 2 == 0 and side < 0) or (idx % 2 == 1 and side > 0):
                ldata = bpy.data.lights.new(f"StreetArea_{ly}_{side}", type="AREA")
                ldata.energy = 650.0
                ldata.color = (1.0, 0.76, 0.44)
                ldata.shape = "RECTANGLE"
                ldata.size = 1.8
                ldata.size_y = 0.8
                ldata.use_shadow = (idx <= 1)  # Only foreground streetlights cast shadows to keep EEVEE shadow buffer clean
                lobj = bpy.data.objects.new(f"StreetArea_{ly}_{side}", ldata)
                lobj.location = (side + d * 2.65, ly, 7.15)
                bpy.context.collection.objects.link(lobj)

    # Soft cool moonlight directional fill + cyan rim light
    moon_data = bpy.data.lights.new("MoonSun", type="SUN")
    moon_data.energy = 0.9
    moon_data.color = (0.58, 0.78, 1.0)
    moon_obj = bpy.data.objects.new("MoonSun", moon_data)
    moon_obj.rotation_euler = (math.radians(48), math.radians(-22), math.radians(32))
    bpy.context.collection.objects.link(moon_obj)


# =============================================================================
# Shot 1 Hero Assets: Stylized Rounded Delivery Truck + Scooter + Hazard Blinkers
# =============================================================================
def build_shot1_vehicles() -> None:
    tire_mat = make_pbr_mat("TireRubber", (0.025, 0.03, 0.04, 1.0), roughness=0.72)
    rim_mat = make_pbr_mat("AlloyRim", (0.62, 0.68, 0.78, 1.0), roughness=0.24, metallic=0.82)
    glass_mat = make_pbr_mat("WindshieldGlass", (0.03, 0.06, 0.12, 1.0), roughness=0.06, metallic=0.15, coat=1.0)
    hl_mat = make_pbr_mat("HeadlightGlow", (1.0, 0.96, 0.82, 1.0), roughness=0.1, emission=(1.0, 0.92, 0.72, 1.0), emission_strength=22.0)
    hazard_mat = make_pbr_mat("AmberHazard", (1.0, 0.52, 0.05, 1.0), roughness=0.15, emission=(1.0, 0.48, 0.04, 1.0), emission_strength=18.0)
    keyframe_emission_blink(hazard_mat, 1, 280, period=12, hi=22.0, lo=0.35)

    # --- Stylized Rounded Delivery Truck (pulled safely onto left shoulder) ---
    truck = bpy.data.objects.new("StylizedTruck", None)
    bpy.context.collection.objects.link(truck)
    truck.location = (-3.2, 5.2, 0.0)
    truck.rotation_euler = (0, 0, math.radians(-168))  # Facing toward camera (-Y) slightly angled

    cab_mat = make_pbr_mat("TruckCabBlue", (0.14, 0.28, 0.48, 1.0), roughness=0.26, coat=0.65)
    box_mat = make_pbr_mat("TruckCargo", (0.76, 0.80, 0.86, 1.0), roughness=0.34, coat=0.35)
    stripe_mat = make_pbr_mat("TruckStripe", (0.95, 0.62, 0.10, 1.0), roughness=0.25, emission=(0.95, 0.55, 0.08, 1.0), emission_strength=1.4)

    # Rounded beveled cargo box
    make_cube("TruckBox", (0, -1.3, 2.05), (1.32, 2.75, 1.28), box_mat, bevel=0.22, parent=truck)
    make_cube("TruckStripe", (0, -1.3, 1.18), (1.35, 2.70, 0.11), stripe_mat, bevel=0.03, parent=truck)
    # Cute subdivided rounded cab
    make_cube("TruckCab", (0, 2.45, 1.65), (1.22, 1.15, 0.98), cab_mat, bevel=0.22, subsurf=1, parent=truck)
    make_cube("TruckWindshield", (0, 3.38, 1.98), (0.98, 0.24, 0.42), glass_mat, bevel=0.08, parent=truck)
    make_cube("TruckBumper", (0, 3.56, 0.72), (1.26, 0.22, 0.18), rim_mat, bevel=0.07, parent=truck)

    # 6 Chunky Wheels seated cleanly at Z = 0.54
    for wy in (-2.9, -1.2, 2.45):
        for wx in (-1.22, 1.22):
            make_cylinder(f"TW_{wx}_{wy}", (wx, wy, 0.54), 0.54, 0.36, rot=(0, math.pi / 2, 0), mat=tire_mat, bevel=0.08, parent=truck)
            make_cylinder(f"TR_{wx}_{wy}", (wx, wy, 0.54), 0.30, 0.40, rot=(0, math.pi / 2, 0), mat=rim_mat, bevel=0.04, parent=truck)

    # Headlights + Blinking Amber Hazard Lights
    for hx in (-0.82, 0.82):
        make_sphere(f"THL_{hx}", (hx, 3.55, 1.12), 0.16, mat=hl_mat, parent=truck)
        make_sphere(f"THZ_{hx}", (hx * 1.28, 3.52, 1.12), 0.11, mat=hazard_mat, parent=truck)
        # Warm volumetric headlight spotlight
        sdata = bpy.data.lights.new(f"TruckSpot_{hx}", type="SPOT")
        sdata.energy = 900.0
        sdata.color = (1.0, 0.90, 0.68)
        sdata.spot_size = math.radians(48)
        sdata.spot_blend = 0.55
        sobj = bpy.data.objects.new(f"TruckSpot_{hx}", sdata)
        sobj.location = (hx, 3.65, 1.15)
        sobj.rotation_euler = (math.radians(-82), 0, 0)
        sobj.parent = truck
        bpy.context.collection.objects.link(sobj)

    # --- Stylized Rounded Scooter (pulled safely onto right roadside hazard zone, ZERO clipping) ---
    scooter = bpy.data.objects.new("StylizedScooter", None)
    bpy.context.collection.objects.link(scooter)
    scooter.location = (2.35, 1.4, 0.0)
    scooter.rotation_euler = (0, 0, math.radians(142))

    scoot_mat = make_pbr_mat("ScooterTeal", (0.08, 0.68, 0.88, 1.0), roughness=0.22, coat=0.85)
    seat_mat = make_pbr_mat("ScooterSeat", (0.12, 0.08, 0.06, 1.0), roughness=0.55)
    chrome_mat = make_pbr_mat("ScooterChrome", (0.82, 0.86, 0.92, 1.0), roughness=0.16, metallic=0.9)

    # Wheels (radius 0.34 seated cleanly at Z = 0.34)
    for wy in (-0.64, 0.68):
        make_cylinder(f"SW_{wy}", (0, wy, 0.34), 0.34, 0.18, rot=(0, math.pi / 2, 0), mat=tire_mat, bevel=0.06, parent=scooter)
        make_cylinder(f"SR_{wy}", (0, wy, 0.34), 0.19, 0.21, rot=(0, math.pi / 2, 0), mat=chrome_mat, bevel=0.03, parent=scooter)

    # Rounded Vespa-like subdivided body & front shield
    make_sphere("ScootRearBody", (0, -0.45, 0.66), 0.42, scale=(0.82, 1.45, 0.72), mat=scoot_mat, subsurf=2, parent=scooter)
    make_cube("ScootFloor", (0, 0.05, 0.34), (0.28, 0.55, 0.08), scoot_mat, bevel=0.05, subsurf=1, parent=scooter)
    make_sphere("ScootShield", (0, 0.58, 0.78), 0.34, scale=(0.85, 0.55, 1.25), mat=scoot_mat, subsurf=2, parent=scooter)
    make_sphere("ScootSeat", (0, -0.35, 0.96), 0.28, scale=(0.85, 1.65, 0.48), mat=seat_mat, subsurf=2, parent=scooter)
    make_cylinder("ScootStem", (0, 0.62, 1.12), 0.06, 0.42, mat=chrome_mat, parent=scooter)
    make_cylinder("ScootBar", (0, 0.62, 1.28), 0.045, 0.82, rot=(0, math.pi / 2, 0), mat=chrome_mat, bevel=0.02, parent=scooter)
    make_sphere("ScootHL", (0, 0.78, 1.22), 0.14, mat=hl_mat, parent=scooter)
    # Scooter pulsing amber hazard blinkers
    for bx in (-0.28, 0.28):
        make_sphere(f"SHZ_{bx}", (bx, 0.72, 1.02), 0.065, mat=hazard_mat, parent=scooter)

    # Glowing Orange Safety Cones around the roadside hazard zone
    cone_mat = make_pbr_mat("SafetyCone", (1.0, 0.34, 0.05, 1.0), roughness=0.32, emission=(1.0, 0.28, 0.02, 1.0), emission_strength=0.9)
    cone_band = make_pbr_mat("ConeBand", (0.95, 0.96, 1.0, 1.0), roughness=0.2, emission=(0.95, 0.96, 1.0, 1.0), emission_strength=2.2)
    for idx, (cx, cy) in enumerate([(3.6, -0.4), (0.6, -0.8), (3.8, 3.0), (0.4, 3.4)]):
        make_cube(f"ConeBase_{idx}", (cx, cy, 0.03), (0.24, 0.24, 0.03), tire_mat, bevel=0.015)
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.18, radius2=0.035, depth=0.58, location=(cx, cy, 0.34))
        cobj = bpy.context.active_object
        cobj.name = f"Cone_{idx}"
        cobj.data.materials.append(cone_mat)
        shade_smooth(cobj)
        make_cylinder(f"ConeBand_{idx}", (cx, cy, 0.38), 0.135, 0.09, mat=cone_band)


# =============================================================================
# Shot 2 Hero Asset: Expressive Pixar-Style Cartoon Bystander + 94.5 dB Waves
# =============================================================================
def build_cartoon_bystander() -> None:
    root = bpy.data.objects.new("CartoonBystander", None)
    bpy.context.collection.objects.link(root)
    root.location = (5.35, 4.4, 0.0)
    root.rotation_euler = (0, 0, math.radians(118))  # Faces highway & front-3/4 toward Shot 2 camera

    skin_mat = make_pbr_mat("SkinTone", (0.86, 0.58, 0.42, 1.0), roughness=0.38, subsurface=0.18)
    hoodie_mat = make_pbr_mat("CozyHoodie", (0.82, 0.16, 0.06, 1.0), roughness=0.55)
    beanie_mat = make_pbr_mat("CozyBeanie", (0.06, 0.42, 0.52, 1.0), roughness=0.68)
    pants_mat = make_pbr_mat("PantsNavy", (0.10, 0.15, 0.26, 1.0), roughness=0.62)
    shoe_mat = make_pbr_mat("SneakerWhite", (0.90, 0.92, 0.96, 1.0), roughness=0.35)
    sclera_mat = make_pbr_mat("EyeSclera", (0.98, 0.98, 1.0, 1.0), roughness=0.08, coat=0.9)
    pupil_mat = make_pbr_mat("EyePupil", (0.02, 0.02, 0.04, 1.0), roughness=0.05, coat=1.0)
    catch_mat = make_pbr_mat("EyeCatch", (1, 1, 1, 1), roughness=0.0, emission=(1, 1, 1, 1), emission_strength=8.0)
    brow_mat = make_pbr_mat("BrowDark", (0.08, 0.05, 0.04, 1.0), roughness=0.5)
    phone_case = make_pbr_mat("PhoneCase", (0.05, 0.07, 0.12, 1.0), roughness=0.22, metallic=0.7)
    phone_scr = make_pbr_mat("PhoneScreen", (0.42, 0.88, 1.0, 1.0), roughness=0.08, emission=(0.35, 0.85, 1.0, 1.0), emission_strength=14.0)

    # Legs & chunky Pixar sneakers planted cleanly at Z = 0
    for side in (-1, 1):
        lx = side * 0.15
        make_sphere(f"Shoe_{side}", (lx, 0.06, 0.09), 0.12, scale=(0.95, 1.55, 0.75), mat=shoe_mat, subsurf=2, parent=root)
        make_capsule_limb(f"Leg_{side}", (lx, 0.0, 0.46), 0.095, 0.68, mat=pants_mat, parent=root)

    # Breathing Upper-Body Pivot (squash-and-stretch breathing on scale Z!)
    body_pivot = bpy.data.objects.new("BystanderBodyPivot", None)
    bpy.context.collection.objects.link(body_pivot)
    body_pivot.location = (0, 0, 0.80)
    body_pivot.parent = root

    # Cozy Hoodie Torso + Hood Collar + Front Pocket
    make_sphere("HoodieTorso", (0, 0, 0.32), 0.28, scale=(1.05, 0.86, 1.32), mat=hoodie_mat, subsurf=2, parent=body_pivot)
    make_sphere("HoodCollar", (0, -0.04, 0.62), 0.24, scale=(1.12, 1.05, 0.42), mat=hoodie_mat, subsurf=2, parent=body_pivot)
    make_cube("HoodiePocket", (0, 0.22, 0.18), (0.16, 0.05, 0.09), hoodie_mat, bevel=0.03, subsurf=1, parent=body_pivot)

    # Head Pivot (expressive Pixar tilt & worried glance)
    head_pivot = bpy.data.objects.new("BystanderHeadPivot", None)
    bpy.context.collection.objects.link(head_pivot)
    head_pivot.location = (0, 0.02, 0.72)
    head_pivot.parent = body_pivot

    make_cylinder("Neck", (0, 0, 0.05), 0.075, 0.12, mat=skin_mat, parent=head_pivot)
    make_sphere("Head", (0, 0.02, 0.24), 0.245, scale=(0.96, 1.02, 1.06), mat=skin_mat, subsurf=2, parent=head_pivot)
    # Cute rounded nose + worried little mouth + ears
    make_sphere("Nose", (0, 0.255, 0.22), 0.042, scale=(0.9, 1.1, 0.85), mat=skin_mat, subsurf=1, parent=head_pivot)
    make_sphere("Mouth", (0, 0.236, 0.142), 0.028, scale=(1.45, 0.55, 0.65), mat=brow_mat, subsurf=1, parent=head_pivot)
    for side in (-1, 1):
        make_sphere(f"Ear_{side}", (side * 0.23, 0.0, 0.23), 0.055, scale=(0.55, 0.85, 1.05), mat=skin_mat, subsurf=1, parent=head_pivot)

    # Big Expressive Cartoon Eyes (white sclera + dark pupils + specular catchlight + worried eyebrows)
    for side in (-1, 1):
        ex = side * 0.088
        make_sphere(f"Sclera_{side}", (ex, 0.215, 0.265), 0.062, scale=(0.95, 0.75, 1.08), mat=sclera_mat, subsurf=1, parent=head_pivot)
        make_sphere(f"Pupil_{side}", (ex * 0.96, 0.254, 0.262), 0.034, scale=(1.0, 0.65, 1.05), mat=pupil_mat, subsurf=1, parent=head_pivot)
        make_sphere(f"Catch_{side}", (ex + 0.016, 0.272, 0.282), 0.013, mat=catch_mat, subsurf=0, parent=head_pivot)
        # Curved worried eyebrow (angled slightly up in the center)
        brow = make_capsule_limb(
            f"Brow_{side}",
            (ex, 0.232, 0.352),
            0.016,
            0.095,
            rot=(0, math.pi / 2 + side * 0.26, 0),
            mat=brow_mat,
            parent=head_pivot,
        )

    # Cozy Knit Beanie + Pom-Pom
    make_sphere("BeanieDome", (0, -0.01, 0.35), 0.255, scale=(1.02, 1.06, 0.82), mat=beanie_mat, subsurf=2, parent=head_pivot)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.235, minor_radius=0.055, location=(0, 0.0, 0.34), rotation=(math.radians(-14), 0, 0))
    cuff = bpy.context.active_object
    cuff.name = "BeanieCuff"
    cuff.data.materials.append(beanie_mat)
    add_subsurf(cuff, levels=2)
    cuff.parent = head_pivot
    make_sphere("BeaniePom", (0, -0.07, 0.57), 0.072, mat=beanie_mat, subsurf=2, parent=head_pivot)

    # Left Arm (bent hesitantly near chest)
    make_capsule_limb("LeftUpperArm", (-0.30, 0.06, 0.44), 0.072, 0.32, rot=(math.radians(32), math.radians(-18), 0), mat=hoodie_mat, parent=body_pivot)
    make_capsule_limb("LeftForeArm", (-0.26, 0.24, 0.35), 0.064, 0.28, rot=(math.radians(78), math.radians(24), 0), mat=hoodie_mat, parent=body_pivot)
    make_sphere("LeftHand", (-0.18, 0.36, 0.34), 0.062, mat=skin_mat, subsurf=2, parent=body_pivot)

    # Right Arm Pivot raising glowing Smartphone
    arm_pivot = bpy.data.objects.new("RightArmPivot", None)
    bpy.context.collection.objects.link(arm_pivot)
    arm_pivot.location = (0.28, 0.02, 0.54)
    arm_pivot.parent = body_pivot

    make_capsule_limb("RightUpperArm", (0.04, 0.12, -0.10), 0.072, 0.32, rot=(math.radians(52), math.radians(14), 0), mat=hoodie_mat, parent=arm_pivot)
    make_capsule_limb("RightForeArm", (0.02, 0.32, -0.04), 0.064, 0.30, rot=(math.radians(102), math.radians(-10), 0), mat=hoodie_mat, parent=arm_pivot)
    make_sphere("RightHand", (-0.02, 0.46, 0.04), 0.065, mat=skin_mat, subsurf=2, parent=arm_pivot)

    # Beveled Glowing Smartphone + Face Illumination Light
    make_cube("PhoneBody", (-0.04, 0.49, 0.12), (0.085, 0.016, 0.155), phone_case, bevel=0.012, parent=arm_pivot)
    make_cube("PhoneScreen", (-0.04, 0.472, 0.12), (0.074, 0.005, 0.138), phone_scr, bevel=0.004, parent=arm_pivot)

    pl_data = bpy.data.lights.new("PhoneFaceLight", type="POINT")
    pl_data.energy = 24.0
    pl_data.color = (0.45, 0.88, 1.0)
    pl_data.shadow_soft_size = 0.25
    pl_obj = bpy.data.objects.new("PhoneFaceLight", pl_data)
    pl_obj.location = (-0.04, 0.40, 0.14)
    pl_obj.parent = arm_pivot
    bpy.context.collection.objects.link(pl_obj)

    # Rim Light sculpting the cartoon character silhouette in Shot 2
    rim_data = bpy.data.lights.new("BystanderRim", type="AREA")
    rim_data.energy = 180.0
    rim_data.color = (0.38, 0.82, 1.0)
    rim_data.size = 2.2
    rim_obj = bpy.data.objects.new("BystanderRim", rim_data)
    rim_obj.location = (6.8, 5.8, 2.8)
    direction = Vector((5.35, 4.4, 1.5)) - rim_obj.location
    rim_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(rim_obj)

    # Squash-and-Stretch Breathing & Expressive Head Tilt Keyframes (Frames 151–270)
    for f in range(145, 275, 10):
        t = (f - 150) / float(FPS)
        breath = math.sin(t * 3.1) * 0.028
        body_pivot.scale = (1.0 - breath * 0.45, 1.0 - breath * 0.45, 1.0 + breath)
        body_pivot.keyframe_insert("scale", frame=f)

        # Head glances down at glowing phone, then worriedly toward highway
        head_pivot.rotation_euler = (
            math.radians(-10 + math.sin(t * 1.4) * 9.0),
            math.radians(math.sin(t * 1.2) * 6.0),
            math.radians(math.sin(t * 1.1) * 16.0),
        )
        head_pivot.keyframe_insert("rotation_euler", frame=f)

        arm_pivot.rotation_euler = (math.radians(math.sin(t * 2.2) * 5.0), 0.0, 0.0)
        arm_pivot.keyframe_insert("rotation_euler", frame=f)

    set_bezier_interpolation(body_pivot)
    set_bezier_interpolation(head_pivot)
    set_bezier_interpolation(arm_pivot)

    # Expanding Emissive Cyan & Rose 94.5 dB Acoustic Wave Toruses (Frames 151–270)
    wave_mats = [
        make_pbr_mat(f"WaveMat_{i}", (0.96, 0.25, 0.38, 1.0) if i % 2 == 0 else (0.22, 0.76, 0.98, 1.0),
                     roughness=0.1,
                     emission=(0.96, 0.24, 0.38, 1.0) if i % 2 == 0 else (0.22, 0.76, 0.98, 1.0),
                     emission_strength=0.0)
        for i in range(4)
    ]
    for i in range(4):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=1.0,
            minor_radius=0.035,
            major_segments=48,
            minor_segments=12,
            location=(4.8, 4.3, 0.35 + i * 0.22),
        )
        ring = bpy.context.active_object
        ring.name = f"AcousticWave_{i}"
        ring.data.materials.append(wave_mats[i])
        shade_smooth(ring)
        em_sock = wave_mats[i].node_tree.nodes.get("Principled BSDF").inputs["Emission Strength"]

        # Hide before frame 148 and after frame 272
        ring.scale = (0.01, 0.01, 0.01)
        ring.keyframe_insert("scale", frame=148)
        em_sock.default_value = 0.0
        em_sock.keyframe_insert("default_value", frame=148)

        for f in range(150, 271, 6):
            phase = ((f - 150) / 48.0 + i * 0.25) % 1.0
            sc = 0.75 + phase * 4.2
            ring.scale = (sc, sc, 1.0)
            ring.keyframe_insert("scale", frame=f)
            em_sock.default_value = max(0.0, (1.0 - phase) * 14.0)
            em_sock.keyframe_insert("default_value", frame=f)

        ring.scale = (0.01, 0.01, 0.01)
        ring.keyframe_insert("scale", frame=273)
        em_sock.default_value = 0.0
        em_sock.keyframe_insert("default_value", frame=273)


# =============================================================================
# Shot 3 Hero Assets: Chubby Pixar Ambulance, Red-Lit PHC, Emerald Ribbon, Apex Trauma Tower
# =============================================================================
def build_shot3_routing() -> bpy.types.Object:
    # 1. Glowing Emerald Highway Ribbon (NURBS/Poly curve with bevel_depth)
    ribbon_pts = [
        (2.4, 24.0, 0.09),
        (2.4, 38.0, 0.09),
        (2.8, 52.0, 0.09),
        (4.2, 66.0, 0.09),
        (6.8, 78.0, 0.09),
        (9.2, 86.0, 0.09),
    ]
    curve_data = bpy.data.curves.new("EmeraldRouteCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 24
    curve_data.bevel_depth = 0.24
    curve_data.bevel_resolution = 6
    spline = curve_data.splines.new("NURBS")
    spline.points.add(len(ribbon_pts) - 1)
    for i, (x, y, z) in enumerate(ribbon_pts):
        spline.points[i].co = (x, y, z, 1.0)
    spline.use_endpoint_u = True
    spline.order_u = 4

    ribbon_mat = make_pbr_mat("EmeraldRibbon", (0.08, 0.92, 0.58, 1.0), roughness=0.1, emission=(0.06, 0.95, 0.56, 1.0), emission_strength=11.0)
    ribbon_obj = bpy.data.objects.new("EmeraldRibbon", curve_data)
    ribbon_obj.data.materials.append(ribbon_mat)
    bpy.context.collection.objects.link(ribbon_obj)
    # Show emerald ribbon cleanly only from Shot 3 onward
    for f, vis in ((1, True), (269, True), (270, False)):
        ribbon_obj.hide_render = vis
        ribbon_obj.keyframe_insert("hide_render", frame=f)

    # 2. Small Red-Lit PHC Clinic (Bypassed on Left at X=-11.4, Y=58.0)
    phc = bpy.data.objects.new("PHC_Clinic", None)
    bpy.context.collection.objects.link(phc)
    phc.location = (-11.4, 58.0, 0.0)

    phc_wall = make_pbr_mat("PHC_Wall", (0.14, 0.18, 0.24, 1.0), roughness=0.65)
    phc_roof = make_pbr_mat("PHC_Roof", (0.22, 0.14, 0.18, 1.0), roughness=0.55)
    phc_red = make_pbr_mat("PHC_RedGlow", (0.96, 0.20, 0.34, 1.0), roughness=0.2, emission=(0.96, 0.18, 0.32, 1.0), emission_strength=8.5)
    phc_win = make_pbr_mat("PHC_Win", (0.98, 0.45, 0.52, 1.0), roughness=0.2, emission=(0.95, 0.32, 0.42, 1.0), emission_strength=2.8)

    make_cube("PHC_Body", (0, 0, 1.85), (3.4, 3.0, 1.85), phc_wall, bevel=0.16, parent=phc)
    make_cube("PHC_RoofSlab", (0, 0, 3.85), (3.75, 3.35, 0.22), phc_roof, bevel=0.08, parent=phc)
    make_cube("PHC_Awning", (3.75, 0, 2.45), (1.05, 1.7, 0.14), phc_red, bevel=0.04, parent=phc)
    for wy in (-1.35, 1.35):
        make_cube(f"PHC_Win_{wy}", (3.42, wy, 1.9), (0.06, 0.65, 0.55), phc_win, bevel=0.02, parent=phc)

    phc_light_data = bpy.data.lights.new("PHC_RedLight", type="POINT")
    phc_light_data.energy = 850.0
    phc_light_data.color = (1.0, 0.18, 0.32)
    phc_light_data.shadow_soft_size = 1.2
    phc_light_data.use_shadow = False
    phc_light = bpy.data.objects.new("PHC_RedLight", phc_light_data)
    phc_light.location = (4.5, 0, 3.2)
    phc_light.parent = phc
    bpy.context.collection.objects.link(phc_light)

    # Crisp 3D Emissive Sign above PHC Clinic (clear of streetlight arms)
    make_3d_sign(
        "PHC_Sign",
        "PHC · NO 24/7 CT",
        "NO TRAUMA ICU · BYPASSED",
        loc=(-11.2, 58.0, 7.6),
        rot_z=math.radians(-14),
        accent_rgba=(0.98, 0.22, 0.36, 1.0),
        bg_rgba=(0.14, 0.03, 0.06, 1.0),
        board_w=8.4,
        board_h=2.1,
        text_size=0.68,
    )

    # 3. Tall Illuminated Modern Glass Trauma Tower (APEX TRAUMA · TPL-1)
    tower = bpy.data.objects.new("ApexTraumaTower", None)
    bpy.context.collection.objects.link(tower)
    tower.location = (14.2, 88.0, 0.0)

    tower_body = make_pbr_mat("TowerConcrete", (0.12, 0.18, 0.26, 1.0), roughness=0.38, metallic=0.25)
    tower_glass = make_pbr_mat("TowerGlass", (0.08, 0.52, 0.48, 1.0), roughness=0.08, metallic=0.45, emission=(0.08, 0.78, 0.64, 1.0), emission_strength=3.8, coat=1.0)
    em_trim = make_pbr_mat("TowerEmerald", (0.06, 0.94, 0.56, 1.0), roughness=0.15, emission=(0.06, 0.95, 0.56, 1.0), emission_strength=10.5)

    make_cube("TowerMain", (0, 0, 7.2), (5.6, 4.8, 7.2), tower_body, bevel=0.25, parent=tower)
    # Illuminated horizontal glass curtain bands
    for fz in (3.4, 6.0, 8.6, 11.2, 13.4):
        make_cube(f"GlassBand_{fz}", (0, 0, fz), (5.72, 4.92, 0.72), tower_glass, bevel=0.08, parent=tower)
    make_cube("TowerRoofTrim", (0, 0, 14.55), (5.85, 5.05, 0.18), em_trim, bevel=0.06, parent=tower)

    # Cantilevered Emerald-Lit Emergency Entrance Canopy
    make_cube("ER_Canopy", (-6.2, -1.5, 3.6), (2.4, 2.5, 0.22), tower_body, bevel=0.08, parent=tower)
    make_cube("ER_CanopyGlow", (-6.2, -1.5, 3.82), (2.48, 2.58, 0.09), em_trim, bevel=0.03, parent=tower)
    # Glowing Emerald Cross on Front Facade
    make_cube("ER_CrossV", (0, -4.95, 16.0), (0.36, 0.12, 1.35), em_trim, bevel=0.05, parent=tower)
    make_cube("ER_CrossH", (0, -4.95, 16.0), (1.35, 0.12, 0.36), em_trim, bevel=0.05, parent=tower)

    er_light_data = bpy.data.lights.new("ER_BayLight", type="AREA")
    er_light_data.energy = 2600.0
    er_light_data.color = (0.12, 1.0, 0.65)
    er_light_data.size = 5.0
    er_light = bpy.data.objects.new("ER_BayLight", er_light_data)
    er_light.location = (-5.8, -2.5, 3.3)
    er_light.parent = tower
    bpy.context.collection.objects.link(er_light)

    # Crisp 3D Emissive Rooftop Sign
    make_3d_sign(
        "Trauma_Sign",
        "APEX TRAUMA · TPL-1",
        "24/7 CT · TRAUMA ICU · ER READY",
        loc=(13.0, 82.0, 16.8),
        rot_z=math.radians(10),
        accent_rgba=(0.08, 0.94, 0.58, 1.0),
        bg_rgba=(0.02, 0.12, 0.09, 1.0),
        board_w=10.8,
        board_h=2.4,
        text_size=0.78,
    )

    # 4. Cute Chubby Pixar-Style Rounded Ambulance
    amb = bpy.data.objects.new("PixarAmbulance", None)
    bpy.context.collection.objects.link(amb)

    amb_white = make_pbr_mat("AmbWhite", (0.94, 0.96, 0.98, 1.0), roughness=0.20, coat=0.9)
    amb_red = make_pbr_mat("AmbRed", (0.94, 0.16, 0.28, 1.0), roughness=0.22, emission=(0.85, 0.12, 0.22, 1.0), emission_strength=1.2)
    amb_glass = make_pbr_mat("AmbGlass", (0.04, 0.08, 0.16, 1.0), roughness=0.05, metallic=0.2, coat=1.0)
    amb_tire = make_pbr_mat("AmbTire", (0.025, 0.03, 0.04, 1.0), roughness=0.72)
    amb_rim = make_pbr_mat("AmbRim", (0.78, 0.84, 0.92, 1.0), roughness=0.2, metallic=0.85)
    beacon_r_mat = make_pbr_mat("BeaconRed", (1.0, 0.12, 0.24, 1.0), roughness=0.1, emission=(1.0, 0.12, 0.24, 1.0), emission_strength=28.0)
    beacon_b_mat = make_pbr_mat("BeaconBlue", (0.12, 0.72, 1.0, 1.0), roughness=0.1, emission=(0.12, 0.72, 1.0, 1.0), emission_strength=28.0)
    amb_hl_mat = make_pbr_mat("AmbHL", (1.0, 0.96, 0.82, 1.0), roughness=0.1, emission=(1.0, 0.94, 0.76, 1.0), emission_strength=24.0)

    keyframe_emission_blink(beacon_r_mat, 265, 420, period=12, hi=32.0, lo=1.0, phase_offset=0)
    keyframe_emission_blink(beacon_b_mat, 265, 420, period=12, hi=32.0, lo=1.0, phase_offset=6)

    # Puffy subdivided Pixar body (oriented facing +Y locally)
    make_cube("AmbBody", (0, -0.45, 1.52), (1.22, 1.85, 1.02), amb_white, bevel=0.28, subsurf=2, parent=amb)
    make_cube("AmbCab", (0, 1.65, 1.24), (1.14, 0.88, 0.74), amb_white, bevel=0.26, subsurf=2, parent=amb)
    make_cube("AmbWindshield", (0, 2.22, 1.52), (0.94, 0.22, 0.36), amb_glass, bevel=0.08, parent=amb)
    make_cube("AmbStripe", (0, -0.45, 1.18), (1.26, 1.84, 0.14), amb_red, bevel=0.04, parent=amb)

    # Extruded 3D Red Cross on Sides & Back
    for sx in (-1.24, 1.24):
        make_cube(f"AmbCrossV_{sx}", (sx, -0.45, 1.82), (0.04, 0.11, 0.34), amb_red, bevel=0.015, parent=amb)
        make_cube(f"AmbCrossH_{sx}", (sx, -0.45, 1.82), (0.04, 0.34, 0.11), amb_red, bevel=0.015, parent=amb)
    make_cube("AmbBackCrossV", (0, -2.32, 1.78), (0.12, 0.04, 0.36), amb_red, bevel=0.015, parent=amb)
    make_cube("AmbBackCrossH", (0, -2.32, 1.78), (0.36, 0.04, 0.12), amb_red, bevel=0.015, parent=amb)

    # 4 Spinning Chunky Wheels seated cleanly at Z = 0.46
    wheels = []
    for wy in (-1.35, 1.55):
        for wx in (-1.12, 1.12):
            w = make_cylinder(f"AmbW_{wx}_{wy}", (wx, wy, 0.46), 0.46, 0.30, rot=(0, math.pi / 2, 0), mat=amb_tire, bevel=0.08, parent=amb)
            make_cylinder(f"AmbR_{wx}_{wy}", (wx, wy, 0.46), 0.24, 0.34, rot=(0, math.pi / 2, 0), mat=amb_rim, bevel=0.04, parent=amb)
            wheels.append(w)

    # Roof Beacons + Alternating Real Point Lights
    make_cube("LightbarBase", (0, 1.1, 2.52), (0.72, 0.22, 0.06), amb_tire, bevel=0.02, parent=amb)
    make_sphere("BeaconR", (-0.42, 1.1, 2.66), 0.17, scale=(1.2, 0.9, 0.85), mat=beacon_r_mat, subsurf=1, parent=amb)
    make_sphere("BeaconB", (0.42, 1.1, 2.66), 0.17, scale=(1.2, 0.9, 0.85), mat=beacon_b_mat, subsurf=1, parent=amb)

    br_l = bpy.data.lights.new("AmbRedLight", type="POINT")
    br_l.color = (1.0, 0.14, 0.24)
    br_l.shadow_soft_size = 0.4
    br_obj = bpy.data.objects.new("AmbRedLight", br_l)
    br_obj.location = (-0.5, 1.1, 2.95)
    br_obj.parent = amb
    bpy.context.collection.objects.link(br_obj)

    bb_l = bpy.data.lights.new("AmbBlueLight", type="POINT")
    bb_l.color = (0.14, 0.72, 1.0)
    bb_l.shadow_soft_size = 0.4
    bb_obj = bpy.data.objects.new("AmbBlueLight", bb_l)
    bb_obj.location = (0.5, 1.1, 2.95)
    bb_obj.parent = amb
    bpy.context.collection.objects.link(bb_obj)

    for f in range(265, 421, 6):
        red_on = ((f // 6) % 2) == 0
        br_l.energy = 900.0 if red_on else 35.0
        bb_l.energy = 35.0 if red_on else 900.0
        br_l.keyframe_insert("energy", frame=f)
        bb_l.keyframe_insert("energy", frame=f)

    # Headlights
    for hx in (-0.72, 0.72):
        make_sphere(f"AmbHL_{hx}", (hx, 2.48, 0.92), 0.15, mat=amb_hl_mat, parent=amb)

    # Animate Ambulance cleanly along the Emerald Ribbon (frames 271–420) + spinning wheels
    def sample_route(u: float) -> Vector:
        # Smooth cubic-like interpolation through ribbon_pts
        n = len(ribbon_pts) - 1
        t = max(0.0, min(1.0, u)) * n
        i = min(n - 1, int(t))
        frac = t - i
        p0 = Vector(ribbon_pts[max(0, i - 1)])
        p1 = Vector(ribbon_pts[i])
        p2 = Vector(ribbon_pts[min(n, i + 1)])
        p3 = Vector(ribbon_pts[min(n, i + 2)])
        # Catmull-Rom
        t2 = frac * frac
        t3 = t2 * frac
        return 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * frac
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )

    # Keep ambulance out of sight during Shots 1–2
    amb.location = (2.4, 24.0, -20.0)
    amb.keyframe_insert("location", frame=1)
    amb.keyframe_insert("location", frame=269)

    for f in range(270, 421, 5):
        u = (f - 270) / 150.0
        pos = sample_route(u)
        ahead = sample_route(min(1.0, u + 0.03))
        tang = (ahead - pos).normalized()
        yaw = math.atan2(tang.y, tang.x) - math.pi / 2.0
        amb.location = (pos.x, pos.y, 0.0)
        amb.rotation_euler = (0.0, 0.0, yaw)
        amb.keyframe_insert("location", frame=f)
        amb.keyframe_insert("rotation_euler", frame=f)

    for w in wheels:
        w.rotation_euler = (0.0, math.pi / 2, 0.0)
        w.keyframe_insert("rotation_euler", frame=270)
        w.rotation_euler = (-math.radians(2400), math.pi / 2, 0.0)
        w.keyframe_insert("rotation_euler", frame=420)

    set_bezier_interpolation(amb)
    return amb


# =============================================================================
# Cinema 50mm Camera + DOF + Organic Handheld Breathing (3-Shot Choreography)
# =============================================================================
def build_cinema_camera(scene: bpy.types.Scene) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new("CinemaCam")
    cam_data.lens = 50.0
    cam_data.clip_start = 0.2
    cam_data.clip_end = 350.0
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 2.8

    cam_obj = bpy.data.objects.new("CinemaCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    def aim_at(pos: Vector, target: Vector, f: int, fstop: float = 2.8) -> None:
        # Subtle organic handheld breathing micro-drift
        t = f / float(FPS)
        drift = Vector((math.sin(t * 1.7) * 0.035, math.cos(t * 1.3) * 0.025, math.sin(t * 2.1) * 0.022))
        p = pos + drift
        cam_obj.location = p
        rot = (target - p).to_track_quat("-Z", "Y").to_euler()
        rot.x += math.sin(t * 1.9) * 0.003
        rot.z += math.cos(t * 1.5) * 0.003
        cam_obj.rotation_euler = rot
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)

        cam_data.dof.focus_distance = (target - p).length
        cam_data.dof.aperture_fstop = fstop
        cam_data.dof.keyframe_insert("focus_distance", frame=f)
        cam_data.dof.keyframe_insert("aperture_fstop", frame=f)

    def smooth(x: float) -> float:
        x = max(0.0, min(1.0, x))
        return x * x * (3.0 - 2.0 * x)

    # --- SHOT 1 (Frames 1–150): Push-In Establisher on Wet NH-48 Truck & Scooter ---
    cam_data.lens = 50.0
    cam_data.keyframe_insert("lens", frame=1)
    cam_data.keyframe_insert("lens", frame=269)
    for f in range(1, 151, 5):
        u = smooth((f - 1) / 149.0)
        pos = Vector((5.4, -12.8, 3.6)).lerp(Vector((2.5, -6.2, 2.25)), u)
        tgt = Vector((-0.2, 3.8, 1.35)).lerp(Vector((-0.3, 3.6, 1.2)), u)
        aim_at(pos, tgt, f, fstop=2.8)

    # --- SHOT 2 (Frames 151–270): Medium Close-Up Orbit Around Cartoon Bystander ---
    for f in range(151, 271, 5):
        u = smooth((f - 151) / 119.0)
        ang = math.radians(200.0 + u * 52.0)  # Front-3/4 orbit facing bystander's eyes & phone
        rad = 4.35 - u * 0.25
        cx, cy = 5.35, 4.4
        pos = Vector((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad, 1.82 + u * 0.16))
        tgt = Vector((5.35, 4.4, 1.56))
        aim_at(pos, tgt, f, fstop=2.6)

    # --- SHOT 3 (Frames 271–420): Dynamic Crane Tracking -> Zoom into Apex Trauma Entrance ---
    cam_data.lens = 35.0  # Wide cinematic crane framing both bypassed PHC + Apex Trauma tower
    cam_data.keyframe_insert("lens", frame=271)
    cam_data.keyframe_insert("lens", frame=375)
    cam_data.lens = 50.0  # Smooth zoom into emerald trauma entrance
    cam_data.keyframe_insert("lens", frame=420)
    for f in range(271, 421, 5):
        raw_u = (f - 271) / 149.0
        if raw_u <= 0.72:
            u = smooth(raw_u / 0.72)
            pos = Vector((5.2, 14.0, 5.0)).lerp(Vector((-0.8, 28.0, 13.8)), u)
            tgt = Vector((0.0, 56.0, 4.2)).lerp(Vector((1.2, 72.0, 6.8)), u)
            aim_at(pos, tgt, f, fstop=3.5)
        else:
            u = smooth((raw_u - 0.72) / 0.28)
            pos = Vector((-0.8, 28.0, 13.8)).lerp(Vector((3.5, 60.0, 7.2)), u)
            tgt = Vector((1.2, 72.0, 6.8)).lerp(Vector((10.5, 86.0, 6.2)), u)
            aim_at(pos, tgt, f, fstop=2.8)

    set_bezier_interpolation(cam_obj)
    return cam_obj


# =============================================================================
# Main Execution
# =============================================================================
def main() -> None:
    scene = reset_scene()
    build_highway()
    build_shot1_vehicles()
    build_cartoon_bystander()
    build_shot3_routing()
    build_cinema_camera(scene)

    if PREVIEW_MODE:
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        scene.render.image_settings.file_format = "PNG"
        for frame_num in (75, 210, 350):
            scene.frame_set(frame_num)
            out_png = PREVIEW_DIR / f"frame_{frame_num:03d}.png"
            scene.render.filepath = str(out_png)
            print(f"[PREVIEW] Rendering frame {frame_num} -> {out_png}")
            bpy.ops.render.render(write_still=True)
        print("[PREVIEW] Done! Rendered frames 75, 210, 350.")
    else:
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.ffmpeg.ffmpeg_preset = "GOOD"
        scene.render.filepath = str(OUTPUT_MP4)
        print(f"[RENDER] Rendering {TOTAL_FRAMES} frames (1920x1080 @ {FPS} fps) -> {OUTPUT_MP4}")
        bpy.ops.render.render(animation=True)
        print(f"[RENDER] Complete: {OUTPUT_MP4}")


if __name__ == "__main__":
    main()
