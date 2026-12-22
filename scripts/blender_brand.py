"""Apply exported brand colours in Blender and optionally render a check card.

    blender -b -t 4 --python-exit-code 1 --python blender_brand.py -- \
        --colours brand_colours.json [--save brand.blend] \
        [--render card.png --background color.ink [--logo logo.png] [--view Standard]]

Creates (or updates, on a second run) one emission material per colour, named
"brand/<token path>". Open a project first to add them to it:
    blender -b project.blend ... --python blender_brand.py -- --colours ... --save project_brand.blend

--save sets the scene's view transform to Standard so that emission colours reach
the file as the token's sRGB value; AgX and other tone-mapping views change them
by design. Use --view keep to leave the project's view alone. No other render
setting of the project is changed. --render works in a separate empty scene.
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import bpy
except ImportError:          # plain Python can still show --help
    bpy = None


def arguments():
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1:]
    else:
        argv = sys.argv[1:] if bpy is None else []
    parser = argparse.ArgumentParser(prog="blender_brand.py", description="Brand colour materials for Blender.")
    parser.add_argument("--colours", required=True, help="brand_colours.json from export_tokens.py")
    parser.add_argument("--save", help="write a .blend holding the materials")
    parser.add_argument("--render", help="render a flat end card to this PNG")
    parser.add_argument("--background", default="color.ink", help="token path of the card background")
    parser.add_argument("--accent", default="color.ember", help="token path of the accent bar")
    parser.add_argument("--logo", help="logo PNG with alpha, centred on the card")
    parser.add_argument("--logo-height", type=float, default=0.11, help="fraction of frame height")
    parser.add_argument("--matte", help="also write the logo's coverage to this PNG")
    parser.add_argument("--view", default="Standard", help="view transform, or 'keep' (with --save) to leave it")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    return parser.parse_args(argv)


def emission_material(name, rgba):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if material.node_tree is None:       # Blender 4.x
        material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = rgba
    emission.inputs["Strength"].default_value = 1.0
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    material.use_fake_user = True
    return material


def image_material(name, path):
    """Unlit image with alpha: the file is sRGB, so Blender linearises it."""
    material = emission_material(name, (1, 1, 1, 1))
    nodes, links = material.node_tree.nodes, material.node_tree.links
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(Path(path).resolve()))
    texture.image.colorspace_settings.name = "sRGB"
    texture.extension = "CLIP"
    emission = next(n for n in nodes if n.bl_idname == "ShaderNodeEmission")
    output = next(n for n in nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(texture.outputs["Color"], emission.inputs["Color"])
    links.new(texture.outputs["Alpha"], mix.inputs["Fac"])
    links.new(transparent.outputs["BSDF"], mix.inputs[1])
    links.new(emission.outputs["Emission"], mix.inputs[2])
    links.new(mix.outputs["Shader"], output.inputs["Surface"])
    return material, texture.image.size[0] / texture.image.size[1]


def plane(name, width, height, location, material):
    mesh = bpy.data.meshes.new(name)
    w, h = width / 2, height / 2
    mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for loop, coordinate in zip(uv.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        loop.uv = coordinate
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    return obj


def set_view(scene, view):
    scene.view_settings.view_transform = view
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def configure(scene, args, view):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
    scene.render.resolution_percentage = 100
    scene.render.dither_intensity = 0.0
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.display_settings.display_device = "sRGB"
    set_view(scene, view)


def main():
    args = arguments()
    if bpy is None:
        sys.exit("error: run inside Blender: blender -b --python blender_brand.py -- --colours ...")
    data = json.loads(Path(args.colours).read_text(encoding="utf-8"))
    working = getattr(bpy.data.colorspace, "working_space", "Linear Rec.709")
    if working != data["space"]:
        sys.exit(f"error: the blend file's working space is {working}; these values are {data['space']}. "
                 "Set Color Management > Working Space back, or convert the values first.")
    if args.matte and not (args.render and args.logo):
        sys.exit("error: --matte needs --render and --logo")
    if args.render and args.view == "keep":
        sys.exit("error: --view keep applies to --save; name a view for --render")
    for key in (args.background, args.accent) if args.render else ():
        if key not in data["colours"]:
            sys.exit(f"error: no colour token {key!r} in {args.colours}")

    def build():
        return {path: emission_material(f"brand/{path}", entry["linear"])
                for path, entry in data["colours"].items()}

    for target in (args.save, args.render, args.matte):
        if target:
            Path(target).resolve().parent.mkdir(parents=True, exist_ok=True)
    if args.save or not args.render:
        # Works on the open project, before anything below replaces it.
        materials = build()
        scene = bpy.context.scene
        before = scene.view_settings.view_transform
        if args.view != "keep":
            set_view(scene, args.view)
        print(f"BRAND {len(materials)} materials, view transform {before} -> {scene.view_settings.view_transform}")
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.save).resolve()))
    if not args.render:
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    materials = build()
    scene = bpy.context.scene
    configure(scene, args, args.view)
    aspect = args.width / args.height
    camera_data = bpy.data.cameras.new("cam")
    camera_data.type = "ORTHO"
    camera_data.sensor_fit = "VERTICAL"
    camera_data.ortho_scale = 10.0                 # frame is 10 units tall
    camera = bpy.data.objects.new("cam", camera_data)
    camera.location = (0, 0, 10)
    scene.collection.objects.link(camera)
    scene.camera = camera
    plane("background", 10 * aspect + 1, 11, (0, 0, 0), materials[args.background])
    bar = plane("accent", 2.0, 0.12, (0, -1.8, 0.1), materials[args.accent])
    logo = None
    if args.logo:
        material, ratio = image_material("brand/logo", args.logo)
        height = 10 * args.logo_height
        logo = plane("logo", height * ratio, height, (0, 0, 0.2), material)
    scene.render.filepath = str(Path(args.render).resolve())
    bpy.ops.render.render(write_still=True)
    print(f"BRAND rendered {Path(args.render).name}")
    if args.matte and logo:
        for obj in (bpy.data.objects["background"], bar):
            obj.hide_render = True
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = str(Path(args.matte).resolve())
        bpy.ops.render.render(write_still=True)
        print(f"BRAND rendered {Path(args.matte).name}")


main()
