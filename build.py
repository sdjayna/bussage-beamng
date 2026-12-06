"""Add UK street-name plates to a Bussage MapNG export. Python 3.10+ and Pillow."""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from math import cos, floor, hypot, sin, pi
from pathlib import Path
import re
from struct import unpack_from
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile
from plates import artwork, model, png

LEVEL = "levels/bussage_and_chalford/"
ART = LEVEL + "art/street_name_plates/"
SIGNS = LEVEL + "main/MissionGroup/signs/items.level.json"


def lines(data):
    return [json.loads(row) for row in data.splitlines() if row.strip()]


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.casefold()).strip("_")


def street_name(value):
    name = value.strip()
    if not name or len(name)>50 or re.search(r"→|->|\s[-–—]\s|\bparkrun\b|\bwalk around\b",name,re.I):
        return None
    if re.match(r"^(?:bus\b|route\s+\w|\d+[A-Z]?\s*:|[AB]\d+\b)",name,re.I):
        return None
    return name


class Grid:
    def __init__(self):
        self.cells = defaultdict(list)

    def insert(self, bounds, item):
        x, y, u, v = bounds
        for i in range(floor(x/20), floor(u/20)+1):
            for j in range(floor(y/20), floor(v/20)+1):
                self.cells[i,j].append(item)

    def at(self, x, y):
        return self.cells.get((floor(x/20),floor(y/20)), ())


def distance(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy or 1)))
    return hypot(x-a[0]-t*dx,y-a[1]-t*dy)


def inside(x,y,p):
    hit=False
    for a,b in zip(p,p[1:]+p[:1]):
        if distance(x,y,a,b)<.45:
            return True
        if (a[1]>y)!=(b[1]>y) and x < a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):
            hit=not hit
    return hit


def make_placements(z):
    report=json.loads(z.read(LEVEL+"mapng_source/export_report.json"))
    bounds=report["terrain"]["bounds"]
    block=next(o for o in lines(z.read(LEVEL+"main/MissionGroup/level_objects/items.level.json")) if o["class"]=="TerrainBlock")
    ter=z.read(block["terrainFile"].lstrip("/"))
    n=unpack_from("<I",ter,1)[0]
    if ter[0]!=9 or len(ter)<5+2*n*n:
        raise ValueError("Expected a BeamNG version 9 height field")
    x0,y0,z0=block["position"]
    step=block["squareSize"]
    def ground(x,y):
        u,v=(x-x0)/step,(y-y0)/step
        if not (0<=u<n-1 and 0<=v<n-1):
            return None
        i,j=floor(u),floor(v)
        def height(k,l):
            return unpack_from("<H",ter,5+2*(l*n+k))[0]*block["maxHeight"]/65535+z0
        u,v=u-i,v-j
        return (1-v)*((1-u)*height(i,j)+u*height(i+1,j))+v*((1-u)*height(i,j+1)+u*height(i+1,j+1))
    def xy(p):
        return (x0+(p["lng"]-bounds["west"])/(bounds["east"]-bounds["west"])*n*step,
                y0+(p["lat"]-bounds["south"])/(bounds["north"]-bounds["south"])*n*step)
    names={}
    buildings,obstacles,segments=Grid(),Grid(),Grid()
    for f in report["mapData"]["features"]:
        tags=f.get("tags",{})
        if f.get("type")=="road" and tags.get("highway") in {"residential","living_street","tertiary","secondary","primary","unclassified","service"} and tags.get("name") and tags.get("access")!="private":
            name=street_name(tags["name"])
            if name:
                names[slug(name)]=name
        if f.get("type")=="building":
            p=[xy(k) for k in f["geometry"] if "lng" in k]
            if len(p)>2:
                xx,yy=zip(*p)
                buildings.insert((min(xx)-1,min(yy)-1,max(xx)+1,max(yy)+1),p)
    for file in z.namelist():
        if file.startswith(LEVEL+"forest/") and file.endswith(".forest4.json") and not re.search("fern|grass|clump",file,re.I):
            for o in lines(z.read(file)):
                x,y=o["pos"][:2]
                obstacles.insert((x-1.4,y-1.4,x+1.4,y+1.4),(x,y))
    for file in (SIGNS,LEVEL+"main/MissionGroup/street_furniture/items.level.json"):
        for o in lines(z.read(file)):
            if o.get("class")=="TSStatic" and not o.get("name","").startswith("bsg_plate_"):
                x,y=o["position"][:2]
                obstacles.insert((x-1,y-1,x+1,y+1),(x,y))
    roads=[]
    for file in sorted(z.namelist()):
        if "/Decal_Roads/" not in file or not file.endswith("/items.level.json"):
            continue
        for r in lines(z.read(file)):
            nodes=r.get("nodes",[])
            if len(nodes)<2 or r.get("class")!="DecalRoad" or r.get("drivability",0)<=0:
                continue
            group=r["__parent"].lower()
            street=names.get(group) or names.get(re.sub(r"_\d+$","",group))
            rid=len(roads)
            roads.append((street,nodes))
            for a,b in zip(nodes,nodes[1:]):
                pad=max(a[3],b[3])*.5+8
                segments.insert((min(a[0],b[0])-pad,min(a[1],b[1])-pad,max(a[0],b[0])+pad,max(a[1],b[1])+pad),(rid,street,a,b))
    placed=[]
    def add(street,nodes):
        s=nodes[0]
        for node in nodes[1:]:
            d=hypot(node[0]-s[0],node[1]-s[1])
            if d>=5:break
        else:return
        dx,dy=(node[0]-s[0])/d,(node[1]-s[1])/d
        for along in (9,13,6,18):
            for side in (1,-1):
                for extra in (1.1,1.8,2.5):
                    offset=side*(s[3]*.5+extra)
                    x,y=s[0]+dx*along-dy*offset,s[1]+dy*along+dx*offset
                    if any(distance(x,y,a,b)<(a[3]+b[3])*.25+.65 for _,_,a,b in segments.at(x,y)):continue
                    if any(inside(x,y,p) for p in buildings.at(x,y)):continue
                    if any(hypot(x-u,y-v)<1.3 for u,v in obstacles.at(x,y)):continue
                    if any(hypot(x-o[1],y-o[2])<(65 if o[0]==street else 3) for o in placed):continue
                    h=ground(x,y)
                    if h is None or abs(h-s[2])>2.5:continue
                    placed.append((street,x,y,h,dx,dy))
                    return
    # Place a readable repeater ahead of the UK spawn before deduplicating junction plates.
    haw=[n for name,n in roads if name=="The Hawthorns"]
    spawn=next(o for o in lines(z.read(LEVEL+"main/MissionGroup/PlayerDropPoints/items.level.json")) if o["name"]=="spawn_default")
    px,py=spawn["position"][:2]
    m=spawn["rotationMatrix"]
    fx,fy=-m[3],-m[4]
    options=[(hypot(n[i][0]-(px+16*fx),n[i][1]-(py+16*fy)),n,i) for n in haw for i in range(1,len(n)-1)]
    if options:
        _,hawthorns,i=min(options,key=lambda o:o[0])
        forward=(hawthorns[i+1][0]-hawthorns[i][0])*fx+(hawthorns[i+1][1]-hawthorns[i][1])*fy>0
        add("The Hawthorns",hawthorns[i:] if forward else hawthorns[i::-1])
    for rid,(name,nodes) in enumerate(roads):
        if not name:continue
        for ordered in (nodes,nodes[::-1]):
            x,y,zpos=ordered[0][:3]
            if any(other!=rid and label!=name and abs(a[2]-zpos)<3 and distance(x,y,a,b)<7 for other,label,a,b in segments.at(x,y)):
                add(name,ordered)
    return placed


def build(src,dest,ttf=None):
    ttf=ttf or (Path(__file__).with_name("fonts")/"DejaVuSans-Bold.ttf")
    if src.resolve()==dest.resolve() or dest.exists():
        raise ValueError("Choose a new output ZIP so the original stays available")
    with TemporaryDirectory(dir=dest.parent) as temp, ZipFile(src) as original:
        placements=make_placements(original)
        if not placements:raise ValueError("No named street junctions found")
        materials={}
        assets={}
        shapes={}
        def mat(name, stage):
            materials[name]={"name":name,"mapTo":name,"class":"Material","version":1.5,"Stages":[stage,{}, {}, {}]}
        mat("bsg_plate_steel",{"baseColorFactor":[.24,.28,.26,1],"roughnessFactor":.7,"metallicFactor":.5})
        for name in sorted({p[0] for p in placements}):
            key="bsg_plate_"+sha256(name.encode()).hexdigest()[:14]
            pic=artwork(name,ttf)
            shapes[name]=ART+key+".dae"
            assets[shapes[name]]=model(key,pic.width/pic.height).encode()
            assets[ART+key+".png"]=png(pic)
            mat(key,{"baseColorMap":"/"+ART+key+".png","roughnessFactor":.64,"metallicFactor":.04})
        assets[ART+"main.materials.json"]=dump(materials)
        objects=[o for o in lines(original.read(SIGNS)) if not o.get("name","").startswith("bsg_plate_")]
        for street,x,y,h,dx,dy in placements:
            uid=str(uuid5(NAMESPACE_URL,f"bussage/street/{street}/{x:.2f}/{y:.2f}"))
            objects.append({"__parent":"signs","class":"TSStatic","name":"bsg_plate_"+uid.replace("-",""),"persistentId":uid,"position":[round(x,3),round(y,3),round(h,3)],"rotationMatrix":[dy,-dx,0,dx,dy,0,0,0,1],"shapeName":"/"+shapes[street],"useInstanceRenderData":True,"collisionType":"None"})
        assets[SIGNS]=b"\n".join(json.dumps(o,ensure_ascii=False).encode() for o in objects)+b"\n"
        info=json.loads(original.read(LEVEL+"info.json"))
        info["features"]="Named UK street plates at junctions, left-hand traffic, mapped buildings and trees"
        info["authors"]="Bussage map contributors; generated with MapNG. Map data © OpenStreetMap contributors and Overture Maps."
        assets[LEVEL+"info.json"]=dump(info)
        assets["mod_info/bussage_and_chalford/info.json"]=dump({"title":"Bussage and Chalford","tag_line":"A drive through the Gloucestershire hills","version_string":"0.2.0","category_title":"Terrains, Levels, Maps","resource_category_id":9,"authors":["Bussage map contributors"],"message":f"8.192 km square. {len(placements)} UK street-name plates covering {len(shapes)} named roads. Start at The Hawthorns.","via":"https://github.com/sdjayna/bussage-beamng"})
        from PIL import Image
        preview=Image.open(BytesIO(original.read(LEVEL+"preview.png"))).convert("RGB")
        preview.thumbnail((640,360))
        buf=BytesIO();preview.save(buf,"JPEG",quality=90)
        assets["mod_info/bussage_and_chalford/icon.jpg"]=buf.getvalue()
        packed=Path(temp)/"map.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=2) as target:
            for member in original.infolist():
                if member.filename not in assets and not member.filename.startswith(ART):
                    target.writestr(member,original.read(member))
            for path,data in assets.items():target.writestr(path,data)
        with ZipFile(packed) as result:
            if result.testzip():raise ValueError("ZIP check failed")
        packed.rename(dest)
    print(f"{len(placements)} plates, {len(shapes)} street names. Output: {dest}")
    return placements


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--font",help="Path to a locally installed bold TrueType font")
    args=parser.parse_args()
    build(args.source,args.output,args.font)
