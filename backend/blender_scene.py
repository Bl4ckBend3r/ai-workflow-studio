"""Trusted Blender entry point. Scene inputs are data, never Python expressions."""
import json
import math
import textwrap
from pathlib import Path

import bpy
from mathutils import Vector


def configure_device(scene, request):
    scene.cycles.device = "CPU"
    if request == "cpu":
        return "CPU"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX","CUDA","HIP","METAL","ONEAPI"):
        try:
            preferences.compute_device_type = backend
            preferences.refresh_devices()
            devices = [item for item in preferences.devices if item.type==backend]
            if devices:
                for item in preferences.devices:
                    item.use = item.type==backend
                scene.cycles.device = "GPU"
                return backend
        except (RuntimeError, ValueError, TypeError):
            continue
    return "CPU"


def material(color, metallic=.35):
    mat = bpy.data.materials.new("Studio")
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    rgb = [(int(color[i:i+2],16)/255)**2.2 for i in (1,3,5)]
    shader.inputs["Base Color"].default_value = (*rgb,1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = .32
    return mat


def title(body, width, height, z, ink, depth):
    bpy.ops.object.text_add(location=(0,-.6,z),rotation=(math.pi/2,0,0))
    obj = bpy.context.object
    obj.data.body = textwrap.fill(body,width=22)
    obj.data.align_x = "CENTER"
    obj.data.align_y = "CENTER"
    obj.data.extrude = depth
    obj.data.bevel_depth = .012
    obj.data.materials.append(ink)
    bpy.context.view_layer.update()
    obj.scale *= min(width/max(.01,obj.dimensions.x),height/max(.01,obj.dimensions.z),1.25)
    return obj


def animate(obj, frame, location, rotation, scale):
    obj.location = location
    obj.rotation_euler = rotation
    obj.scale = scale
    for key in ("location","rotation_euler","scale"):
        obj.keyframe_insert(data_path=key,frame=frame)


def leaf_diagram(width, height, frames):
    """A raised leaf blade, midrib and veins. Pigment changes are illustrative."""
    origin = height*.11
    scale = min(width*.42,height*.22)
    # Emissive diagram materials avoid speckling at one sample per pixel.
    def pigment(name):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        shader = nodes.new("ShaderNodeEmission")
        mat.node_tree.links.new(shader.outputs[0],nodes["Material Output"].inputs["Surface"])
        return mat,shader
    blade,shader = pigment("Pigment")
    facing = blade.node_tree.nodes.new("ShaderNodeLayerWeight")
    ramp = blade.node_tree.nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = .7
    ramp.inputs["To Max"].default_value = 1.15
    blade.node_tree.links.new(facing.outputs["Facing"],ramp.inputs["Value"])
    blade.node_tree.links.new(ramp.outputs[0],shader.inputs["Strength"])
    for frame,color in ((1,"#358842"),(round(frames*.6),"#e5ad31"),(frames,"#b83818")):
        shader.inputs["Color"].default_value = (*((int(color[i:i+2],16)/255)**2.2 for i in (1,3,5)),1)
        shader.inputs["Color"].keyframe_insert("default_value",frame=frame)
    # Mirror a serrated outline about the midrib. The centre is slightly raised.
    contour = [(0,-.8),(.28,-.7),(.41,-.49),(.58,-.45),(.53,-.35),(.78,-.16),
               (.69,-.04),(.85,.12),(.63,.13),(.67,.37),(.5,.31),(.49,.59),(.3,.48),
               (.24,.77),(.13,.67),(0,1)]
    rim = contour + [(-x,z) for x,z in reversed(contour[1:-1])]
    vertices = [(0,-.13*scale,origin)]+[(x*scale,0,origin+z*scale) for x,z in rim]
    faces = [(0,i+1,(i+1)%len(rim)+1) for i in range(len(rim))]
    mesh = bpy.data.meshes.new("Blade")
    mesh.from_pydata(vertices,[],faces)
    leaf = bpy.data.objects.new("Leaf",mesh)
    bpy.context.collection.objects.link(leaf)
    leaf.data.materials.append(blade)
    leaf.modifiers.new("Thickness","SOLIDIFY").thickness = .035
    vein,ink = pigment("Veins")
    ink.inputs["Color"].default_value = (1,.84,.48,1)
    def line(points, radius):
        curve = bpy.data.curves.new("Vein","CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = radius
        stroke = curve.splines.new("POLY")
        stroke.points.add(len(points)-1)
        for point, (x,y,z) in zip(stroke.points,points):
            point.co = (x*scale,y*scale,origin+z*scale,1)
        obj = bpy.data.objects.new("Vein",curve)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(vein)
    line([(0,-.02,-1),(0,-.15,0),(0,-.02,.98)],.015)
    for side in (-1,1):
        for z,tip,edge in ((-.53,-.38,.46),(-.28,-.08,.64),(-.06,.17,.62),(.16,.38,.48),(.34,.58,.28)):
            line([(0,-.15+.13*abs(z),z),(side*edge*.5,-.105,(tip+z)/2),(side*edge,-.022,tip)],.009)


def water_landscape(layout, width, height, frames):
    """A miniature landscape with independently animated water and cloud meshes."""
    process = layout["process"]
    blue,green,cloud = material("#288cb5",0),material("#4d8860",0),material("#d7e8ee",0)
    def sphere(location, scale, surface):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,location=location)
        obj = bpy.context.object
        obj.scale = scale
        obj.data.materials.append(surface)
        for face in obj.data.polygons:
            face.use_smooth = True
        return obj
    sphere((0,0,-height*.18),(width*.53,1,.28),blue)
    for i in range(5):
        x = (i-2)*width*.24
        bpy.ops.mesh.primitive_cone_add(vertices=8,radius1=width*.22,depth=height*(.18+i%2*.08),
                                       location=(x,1,-height*.07))
        bpy.context.object.data.materials.append(green)
    for i in range(5):
        cloudlet = sphere(((i-2)*width*.1,0,height*.22),(width*.13,.5,.5+i%2*.18),cloud)
        for frame,phase in ((1,0),(frames,1)):
            cloudlet.location.x = (i-2)*width*.1+phase*.28
            cloudlet.keyframe_insert(data_path="location",frame=frame)
    for i in range(10):
        droplet = sphere(((i-5)*width*.054,-.7,0),(.07,.07,.13),blue)
        for frame,phase in ((1,0),(frames,1)):
            q = (phase+i/10)
            if process=="river":
                droplet.location.x = width*(q*.4-.4)
                droplet.location.z = -height*.18
            else:
                droplet.location.z = height*((.18-q*.2) if process=="rain" else (-.15+q*.17))
            droplet.keyframe_insert(data_path="location",frame=frame)


def build(data):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = data["options"]["samples"]
    scene.cycles.use_denoising = False
    scene.cycles.seed = 17
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(Path.cwd()/"frame-")
    scene.render.resolution_x = data["width"]
    scene.render.resolution_y = data["height"]
    scene.render.resolution_percentage = 100
    scene.render.fps = data["fps"]
    scene.frame_start,scene.frame_end = 1,data["frames"]
    scene.view_settings.view_transform = "Standard"
    opts = data["options"]
    device = configure_device(scene,opts["device"])
    aspect = data["width"]/data["height"]
    width,height = 8*min(1,aspect),8*min(1,1/aspect)
    bpy.ops.object.camera_add()
    camera = scene.camera = bpy.context.object
    camera.data.type = "ORTHO"
    for frame,phase in ((1,0),(data["frames"],1)):
        angle = (phase-.5)*.55 if opts["camera"]=="orbit" else 0
        camera.location = (math.sin(angle)*12,-math.cos(angle)*12,2.4)
        camera.rotation_euler = (-camera.location).to_track_quat("-Z","Y").to_euler()
        camera.data.ortho_scale = 8*(1-.15*phase if opts["camera"]=="push" else 1)
        if data.get("direction"):
            direction = data["direction"]
            key = direction["keys"][phase]
            angle = (phase-.5)*.8 if direction["move"]=="orbit" else 0
            altitude = 15 if direction["size"]=="aerial" else 2.4
            camera.location = (math.sin(angle)*12,-math.cos(angle)*12,altitude)
            camera.rotation_euler = (-camera.location).to_track_quat("-Z","Y").to_euler()
            camera.data.ortho_scale = 8/key["scale"]
            camera.location.x -= width*key["x"]/100
            camera.location.z += height*key["y"]/100
        camera.keyframe_insert(data_path="location",frame=frame)
        camera.keyframe_insert(data_path="rotation_euler",frame=frame)
        camera.data.keyframe_insert(data_path="ortho_scale",frame=frame)
    for position,power in [((-3,-4,5),950),((4,-2,2),550),((0,3,4),850)]:
        bpy.ops.object.light_add(type="AREA",location=position)
        light = bpy.context.object
        light.data.energy = power
        light.data.size = 4
        light.rotation_euler = (-Vector(position)).to_track_quat("-Z","Y").to_euler()
    accent,ink = material(data["colors"][1]),material(data["colors"][2],.1)
    kind,depth = opts["template"],opts["depth"]
    frames = data["frames"]
    for layer in data["titles"]:
        first = math.ceil(layer["start"]*data["fps"]-1e-8)+1
        last = math.ceil(layer["end"]*data["fps"]-1e-8)
        if last<first:
            continue
        z = 0 if kind=="typography" else height*.29
        obj = title(layer["text"],width*.74,height*(.46 if kind=="typography" else .15),z,ink,depth)
        scale = obj.scale.copy()
        base = layer.get("transform",{})
        motion = layer.get("motion") or data["motion"].get("title",{})
        keys = motion.get("keyframes") or [{"at":0,"scale":.62,"rotation":-12},{"at":1,"rotation":0}]
        for key in keys:
            phase = motion.get("start",0)+key["at"]*(motion.get("end",1)-motion.get("start",0))
            frame = first+round((last-first)*phase)
            x = width*(base.get("x",0)+key.get("x",0))*.008
            y = height*(base.get("y",0)+key.get("y",0))*.008
            rotation = math.radians(base.get("rotation",0)+key.get("rotation",0))
            animate(obj,frame,(x,-.6,z-y),(math.pi/2,rotation,0),
                    scale*base.get("scale",1)*key.get("scale",1))
        for frame,hidden in ((first-1,True),(first,False),(last+1,True)):
            obj.hide_render = hidden
            obj.keyframe_insert(data_path="hide_render",frame=frame)
    if kind=="water" and data.get("composition"):
        water_landscape(data["composition"],width,height,frames)
        scene.cycles.use_denoising = True
    elif kind=="product":
        bpy.ops.mesh.primitive_cube_add()
        obj = bpy.context.object
        if data.get("productImage"):
            nodes = accent.node_tree.nodes
            texture = nodes.new("ShaderNodeTexImage")
            texture.image = bpy.data.images.load(str(Path.cwd()/data["productImage"]))
            accent.node_tree.links.new(texture.outputs["Color"],nodes["Principled BSDF"].inputs["Base Color"])
            nodes["Principled BSDF"].inputs["Metallic"].default_value = 0
        obj.data.materials.append(accent)
        bevel = obj.modifiers.new("Rounded edges","BEVEL")
        bevel.width,bevel.segments = .13,4
        for frame,phase in ((1,0),(frames,1)):
            animate(obj,frame,(0,0,-height*.06),(.2,0,phase*opts["spin"]*math.tau),
                    (width*.2,depth+.35,height*.2))
    elif kind in {"planet","book","sun","water"}:
        radius = min(width,height)*.28
        if kind=="book":
            bpy.ops.mesh.primitive_cube_add()
            obj = bpy.context.object
            obj.scale = (radius,.17,radius*1.35)
            obj.data.materials.append(material("#bc4131",0))
            for frame,phase in ((1,0),(frames,1)):
                animate(obj,frame,(0,0,height*.09),(.15,0,phase*math.pi),(radius,.17,radius*1.35))
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=radius,segments=48,ring_count=32)
            obj = bpy.context.object
            colors = {"planet":"#2674b6","sun":"#f6ae33","water":"#58c7da"}
            obj.data.materials.append(material(colors[kind],0))
            obj.location.z = height*.08
            if kind=="water":
                for vertex in obj.data.vertices:
                    vertex.co.z *= 1.45
                    vertex.co.x *= 1-vertex.co.z/(radius*2.7)
                    vertex.co.y *= 1-vertex.co.z/(radius*2.7)
            if kind=="planet":
                land = material("#9acd68",0)
                obj.data.materials.append(land)
                for face in obj.data.polygons:
                    x,y,z = face.center
                    face.material_index = int(math.sin(x*3+y*2)+math.cos(y*4-z*3)>.65)
                for frame,phase in ((1,0),(frames,1)):
                    animate(obj,frame,(0,0,height*.08),(.2,0,phase*math.tau),(1,1,1))
            for face in obj.data.polygons:
                face.use_smooth = True
        scene.cycles.use_denoising = True
    elif kind=="leaf":
        leaf_diagram(width,height,frames)
    elif kind=="chart":
        bars = data["bars"] or [{"value":v,"label":""} for v in (30,60,90)]
        # Keep the chart and its legend above the vertical caption area.
        raised = data.get("reserveCaptions",False)
        base = height*(.09 if raised else -.24)
        label = height*(.02 if raised else -.31)
        if raised:
            scene.cycles.use_denoising = True
        step = width*.74/len(bars)
        for i,bar in enumerate(bars):
            x = (i-(len(bars)-1)/2)*step
            bpy.ops.mesh.primitive_cube_add()
            obj = bpy.context.object
            obj.data.materials.append(accent)
            for frame,amount in ((1,.01),(max(2,round(frames*.65)),bar["value"]/100)):
                h = max(.01,height*(.30 if raised else .38)*amount)
                animate(obj,frame,(x,0,h/2+base),(0,0,0),(step*.33,depth,h/2))
            title(f'{bar["label"]} {bar["value"]:g}%',step*.92,height*.08,label,ink,.02).location.x = x
    elif kind=="abstract":
        for i in range(5):
            bpy.ops.mesh.primitive_torus_add(major_radius=width*(.12+i*.055),minor_radius=depth*.35)
            obj = bpy.context.object
            obj.data.materials.append(ink if i%2 else accent)
            for frame,phase in ((1,0),(frames,1)):
                animate(obj,frame,(0,0,-height*.06),(1.2,i*.45,phase*opts["spin"]*math.tau),(1,1,1))
    return scene,device


if __name__=="__main__":
    scene,device = build(json.loads(Path("scene.json").read_text(encoding="utf-8")))
    try:
        bpy.ops.render.render(animation=True)
    except RuntimeError:
        if device=="CPU":
            raise
        scene.cycles.device = device = "CPU"
        bpy.ops.render.render(animation=True)
    Path("device.txt").write_text(device,encoding="utf-8")
