"""Thử nhanh: Bonsai chạy ngầm có tạo được cửa, cửa sổ, cầu thang, mái, lan can, render và xuất glTF không.

    .tools/blender-5.2.5-windows-x64/blender.exe -b --python spike/probe_bonsai.py -- out/probe

In ra một dòng STEP cho mỗi bước (OK/FAIL); ghi probe2.ifc, probe2.png, probe2.glb vào thư mục đích.
"""
import os
import bpy, traceback, sys
OUT = os.path.abspath(sys.argv[sys.argv.index("--")+1])
os.makedirs(OUT, exist_ok=True)
def step(name, fn):
    try:
        r = fn(); print("STEP", name, "OK", r)
    except Exception as e:
        print("STEP", name, "FAIL", type(e).__name__, str(e)[:300])
step("create_project", lambda: bpy.ops.bim.create_project())
import bonsai.tool as tool
print("IFC_FILE", tool.Ifc.get())
for op in ("mesh.add_window","mesh.add_door","mesh.add_stair","mesh.add_roof","mesh.add_railing","bim.add_wall"):
    mod, name = op.split(".")
    before = set(bpy.data.objects)
    step(op, lambda: getattr(getattr(bpy.ops, mod), name)())
    new = [o.name for o in set(bpy.data.objects)-before]
    print("  NEW", new)
ifc = tool.Ifc.get()
if ifc:
    print("ENTITIES", {t: len(ifc.by_type(t)) for t in ("IfcWall","IfcWindow","IfcDoor","IfcStair","IfcRoof","IfcRailing","IfcSlab")})
    ifc.write(OUT + "/probe2.ifc"); print("WROTE IFC")
for o in bpy.data.objects:
    if o.type=="MESH": print("OBJ", o.name, len(o.data.vertices), tuple(round(d,2) for d in o.dimensions))
scn = bpy.context.scene
for eng in ("BLENDER_EEVEE","BLENDER_EEVEE_NEXT"):
    try: scn.render.engine = eng; break
    except Exception: pass
print("ENGINE", scn.render.engine)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam
cam.location = (9,-9,7); cam.rotation_euler = (1.0,0,0.785)
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun","SUN")); scn.collection.objects.link(sun); sun.rotation_euler=(0.8,0.2,0.6)
scn.render.resolution_x, scn.render.resolution_y = 800, 600
scn.render.filepath = OUT + "/probe2.png"
step("render", lambda: bpy.ops.render.render(write_still=True))
step("gltf", lambda: bpy.ops.export_scene.gltf(filepath=OUT + "/probe2.glb"))
