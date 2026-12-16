"""Trusted headless Blender script. Read generated geometry; create and inspect Mesh datablocks."""
import bpy, bmesh, json, math, sys
from pathlib import Path

def main():
    args=sys.argv[sys.argv.index("--")+1:]
    src,dst=map(Path,args)
    payload=json.loads(src.read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system="METRIC"
    bpy.context.scene.unit_settings.scale_length=0.001
    results=[]
    for entry in payload:
        name=entry["name"]
        verts=entry["vertices"]; faces=entry["faces"]
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(verts,[],faces)
        mesh.update(calc_edges=True)
        if mesh.validate(verbose=False,clean_customdata=False):
            raise RuntimeError("Blender changed invalid topology")
        obj=bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        rgb=[int(entry["color"][i:i+2],16)/255 for i in (1,3,5)]
        material=bpy.data.materials.new(name=entry["color"])
        material.diffuse_color=(*rgb,1)
        mesh.materials.append(material)
        bm=bmesh.new(); bm.from_mesh(mesh)
        try:
            nonmanifold=sum(not e.is_manifold for e in bm.edges)
            vol=bm.calc_volume(signed=True)
            if nonmanifold or not math.isfinite(vol) or vol<=0:
                raise RuntimeError("Blender invalid solid")
        finally:
            bm.free()
        # Blender's internal mesh coordinates are single precision. Check that
        # actual Blender mesh topology matches the source without re-rounding
        # the authoritative double-precision SVG/3MF shared vertices.
        if len(mesh.vertices)!=len(verts) or len(mesh.polygons)!=len(faces):
            raise RuntimeError("Blender topology count changed")
        drift=max((abs(float(v.co[j])-verts[i][j]) for i,v in enumerate(mesh.vertices) for j in range(3)),default=0)
        if drift>0.0001:
            raise RuntimeError("Blender vertex drift exceeded 0.1 micron")
        if any(list(poly.vertices)!=faces[i] for i,poly in enumerate(mesh.polygons)):
            raise RuntimeError("Blender face indices differ from the vector master")
        results.append({"name":name,"vertices":len(verts),"triangles":len(faces),"nonmanifold_edges":nonmanifold,"volume_mm3":vol,"max_vertex_drift_mm":drift})
    dst.write_text(json.dumps({"engine":"Blender "+bpy.app.version_string,"mesh_count":len(results),"parts":results,"all_manifold":True,"geometry_source":"confirmed vector-master mesh topology","export_precision":"original shared double-precision coordinates preserved"},ensure_ascii=False))
if __name__=="__main__":main()
