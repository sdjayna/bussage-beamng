"""Original double-sided enamel-style street plate and steel posts for BeamNG."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import Image, ImageDraw, ImageFont


def font(size, supplied=None):
    bundled = Path(__file__).with_name("fonts") / "DejaVuSans-Bold.ttf"
    for candidate in (supplied, str(bundled), "DejaVuSans-Bold.ttf", "arialbd.ttf"):
        if candidate:
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    raise ValueError("Supply the path to a bold sans-serif TTF with --font")


def artwork(name, supplied=None):
    face = font(112, supplied)
    label = name.upper()
    width = int(face.getlength(label)) + 100
    image = Image.new("RGB", (width, 172), "#f3f1e9")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((5, 5, width-6, 166), radius=11, outline="#202825", width=7)
    draw.text((width/2, 84), label, font=face, anchor="mm", fill="#151b18", stroke_width=0)
    for x in (22, width-22):
        draw.ellipse((x-2, 83, x+2, 87), fill="#727970")
    return image


def png(image):
    data = BytesIO()
    image.save(data, "PNG", optimize=True)
    return data.getvalue()


def model(key, ratio, traffic=False):
    """Collada Z-up, with a readable label on each side of the steel panel."""
    height = .72 if traffic else .30
    width = height * ratio
    pos, uv, normals, groups = [], [], [], {"face": [], "steel": []}
    if traffic:
        groups["back"] = []
    def quad(material, vertices, normal):
        start = len(pos)
        pos.extend(vertices)
        normals.extend([normal]*4)
        uv.extend([(0,0), (1,0), (1,1), (0,1)])
        groups[material].extend(start+i for i in (0,1,2,0,2,3))
    def box(l, r, front, back, bottom, top, panel=False):
        a,b,c,d=(l,front,bottom),(r,front,bottom),(r,front,top),(l,front,top)
        e,f,g,h=(r,back,bottom),(l,back,bottom),(l,back,top),(r,back,top)
        side = "face" if panel else "steel"
        quad(side, [a,b,c,d], (0,-1,0))
        quad("back" if panel and traffic else side, [e,f,g,h], (0,1,0))
        if not (traffic and panel):
            quad("steel",[f,a,d,g],(-1,0,0))
            quad("steel",[b,e,h,c],(1,0,0))
            quad("steel",[d,c,h,g],(0,0,1))
            quad("steel",[f,e,b,a],(0,0,-1))
    bottom = 1.52 if traffic else 1.04
    for x in ((0,) if traffic else (-width*.36, width*.36)):
        box(x-.021,x+.021,.01,.05,-.08,bottom+height*.55)
    box(-width/2,width/2,-.025,-.018,bottom,bottom+height,True)
    def source(name, values, axes):
        seq = " ".join(f"{v:.6g}" for row in values for v in row)
        params = "".join(f'<param name="{x}" type="float"/>' for x in axes)
        return f'<source id="{name}"><float_array id="{name}-a" count="{len(values)*len(axes)}">{seq}</float_array><technique_common><accessor source="#{name}-a" count="{len(values)}" stride="{len(axes)}">{params}</accessor></technique_common></source>'
    faces = "".join(f'<triangles material="{mat}" count="{len(ii)//3}"><input semantic="VERTEX" source="#verts" offset="0"/><input semantic="NORMAL" source="#norm" offset="0"/><input semantic="TEXCOORD" source="#uv" offset="0" set="0"/><p>{" ".join(map(str,ii))}</p></triangles>' for mat,ii in groups.items())
    materials = {"face":key, "steel":"bsg_plate_steel"}
    if traffic:
        materials["back"] = key+"_back"
    effects = "".join(f'<effect id="{v}-fx"><profile_COMMON><technique sid="common"><lambert><diffuse><color>0.62 0.64 0.61 1</color></diffuse></lambert></technique></profile_COMMON></effect>' for v in materials.values())
    mats = "".join(f'<material id="{v}" name="{v}"><instance_effect url="#{v}-fx"/></material>' for v in materials.values())
    bindings = "".join(f'<instance_material symbol="{k}" target="#{v}"/>' for k,v in materials.items())
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1"><asset><unit name="metre" meter="1"/><up_axis>Z_UP</up_axis></asset>
<library_effects>{effects}</library_effects><library_materials>{mats}</library_materials>
<library_geometries><geometry id="plate"><mesh>{source("pos",pos,"XYZ")}{source("norm",normals,"XYZ")}{source("uv",uv,"ST")}<vertices id="verts"><input semantic="POSITION" source="#pos"/></vertices>{faces}</mesh></geometry></library_geometries>
<library_visual_scenes><visual_scene id="scene"><node id="plate300" name="plate300"><instance_geometry url="#plate"><bind_material><technique_common>{bindings}</technique_common></bind_material></instance_geometry></node></visual_scene></library_visual_scenes><scene><instance_visual_scene url="#scene"/></scene></COLLADA>'''

