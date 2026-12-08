"""Construct a separate playable open-data edition from a locally signed Bussage export."""
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path, PurePosixPath
import re
import struct
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image, ImageDraw
from build import LEVEL, lines
from habitats import GROUND, grid_rings
from plates import png

ROOT=Path(__file__).resolve().parent
OUT="levels/bussage_open/"
META="mod_info/bussage_open/"
CATEGORIES={"buildings","sidewalks","bridges","railways","tunnels","power_lines","terrain_backdrop"}
SIGN_DIRS=("art/street_name_plates/","art/uk_traffic_signs/")
TAGS=set("highway name ref natural landuse building height building:levels roof:shape roof:colour building:colour width lanes water waterway bridge tunnel railway surface leisure leaf_type maxspeed junction oneway barrier".split())
PALETTE=[(136,145,104),(121,144,93),(143,124,92),(104,112,80),(170,166,120),(84,84,78),(150,142,96),(159,152,136),(150,150,103),(140,157,105)]
def enc(obj):
    return json.dumps(obj,separators=(",",":"),ensure_ascii=False).encode()
def rows(items):
    return b"".join(enc(o)+b"\n" for o in items)
def game_paths(data):
    return data.replace(LEVEL.encode(),OUT.encode()).replace(b"bussage_and_chalfordTerrainMaterialTextureSet",b"bussageOpenTextureSet")
def simple_material(name,stage):
    return {"name":name,"class":"Material","mapTo":name,"version":1.5,"Stages":[stage,{}, {}, {}]}
def material_refs(original):
    result={}
    for key,item in original.items():
        if item.get("class")!="Material": continue
        name=item.get("name",key)
        first=(item.get("Stages") or [{}])[0]
        stage={"roughnessFactor":.82}
        for dest,keys in (("baseColorMap",("baseColorMap","colorMap","diffuseMap")),("normalMap",("normalMap",))):
            for src in keys:
                path=first.get(src)
                if isinstance(path,str) and path.startswith(("/assets/","/art/","/levels/")) and ".." not in path:
                    stage[dest]=path
                    break
        if "baseColorMap" not in stage:
            rgb=(.72,.68,.56) if "wall" in name.lower() else (.43,.43,.39)
            stage["baseColorFactor"]=[*rgb,1]
        mat=simple_material(name,stage)
        mat["mapTo"]=item.get("mapTo",name)
        if item.get("alphaTest"):mat.update(alphaTest=True,alphaRef=90)
        if item.get("doubleSided"):mat["doubleSided"]=True
        if item.get("translucent"):
            mat.update(translucent=True,translucentBlendOp="LerpAlpha")
        result[key]=mat
    return result

def build(source,target):
    if target.exists():raise ValueError("Choose an unused output path")
    with ZipFile(source) as src,ZipFile(target,"x",ZIP_DEFLATED,compresslevel=5) as out:
        def save(path,data):
            out.writestr(OUT+path,game_paths(data) if path.endswith((".json",".link",".dae")) else data)
        report=json.loads(src.read(LEVEL+"mapng_source/export_report.json"))
        bounds=report["terrain"]["bounds"]
        features=report["mapData"]["features"]
        terrain=src.read(LEVEL+"art/terrains/terrain.ter")
        n=struct.unpack_from("<I",terrain,1)[0]
        if terrain[0]!=9 or n!=2048:raise ValueError("Expected the 2048-sample Bussage terrain")
        ground=terrain[5:5+2*n*n]
        block=next((o for o in lines(src.read(LEVEL+"main/MissionGroup/level_objects/items.level.json")) if o.get("class")=="TerrainBlock"),None)
        if block is None:raise ValueError("Missing TerrainBlock")
        base_z=float(block["position"][2]);max_height=float(block["maxHeight"])
        def grid(p):
            return ((p["lng"]-bounds["west"])/(bounds["east"]-bounds["west"])*n,(p["lat"]-bounds["south"])/(bounds["north"]-bounds["south"])*n)
        def elev(x,y):
            i=min(n-1,max(0,int(x)));j=min(n-1,max(0,int(y)))
            return base_z+struct.unpack_from("<H",ground,2*(j*n+i))[0]*(max_height/65536)
        layer=Image.new("L",(n,n),1);draw=ImageDraw.Draw(layer)
        woodland=[]
        source=ROOT/"sources"/"natural-england-habitats.geojson"
        if source.is_file():
            for code,ring in grid_rings(json.loads(source.read_text()),bounds,n,GROUND):
                draw.polygon([(x,y) for x,y in ring],fill=GROUND[code])
                if code=="DWOOD":woodland.append(ring)
        trees=defaultdict(list);rocks=defaultdict(list);data=[]
        # The export's canopy comes from ESA WorldCover and OSM, refined for roads
        # and buildings. It stays: mapped tree points below add only where it has
        # no tree within 9 m, so the two records do not duplicate each other.
        tree_grid=defaultdict(list)
        def occupied(x,y,r=2.25):
            for i in range(int((x-r)//3),int((x+r)//3)+1):
                for j in range(int((y-r)//3),int((y+r)//3)+1):
                    for px,py in tree_grid.get((i,j),()):
                        if math.hypot(px-x,py-y)<r:return True
            return False
        for member in src.namelist():
            if not member.startswith(LEVEL+"forest/") or not member.endswith(".forest4.json"):continue
            name=member[len(LEVEL+"forest/"):-len(".forest4.json")]
            if re.search(r"rock",name,re.I):
                rocks[name]=lines(src.read(member));continue
            if re.search(r"fern|grass|bush|shrub|stump|clump|prop|vine",name,re.I):continue
            for o in lines(src.read(member)):
                x=(o["pos"][0]+4096)/4;y=(o["pos"][1]+4096)/4
                trees[name].append(o)
                tree_grid[(int(x//3),int(y//3))].append((x,y))
        species=["tree_oak_large_c","tree_beech_small_c","tree_oak_forest_a"]
        for f in features:
            geometry=f.get("geometry",[])
            if not geometry:continue
            tags=f.get("tags",{})
            geo=[{"lat":float(p["lat"]),"lng":float(p["lng"])} for p in geometry if "lat" in p and "lng" in p]
            if not geo:continue
            points=[grid(p) for p in geo]
            kind=f["type"]
            if kind in ("landuse","water","building") and len(points)>=3:
                land=tags.get("landuse","")
                value=7 if kind=="building" or land in ("industrial","commercial","retail","residential") else 8 if land in ("farmland","farmyard","meadow") else 2 if kind=="water" else 9 if land in ("grass","recreation_ground") else 1
                draw.polygon(points,fill=value)
            if kind=="vegetation":
                if tags.get("natural")!="tree" or len(points)!=1:continue
                x,y=points[0]
                if not(0<=x<n and 0<=y<n):continue
                if not occupied(x,y):
                    h=int.from_bytes(sha256(str(f["id"]).encode()).digest()[:4],"little")
                    name="mapng_tree_"+species[h%len(species)]
                    theta=h%360*math.pi/180
                    trees[name].append({"ctxid":0,"pos":[round(4*x-4096,3),round(4*y-4096,3),round(elev(x,y),3)],"rotationMatrix":[round(math.cos(theta),5),round(math.sin(theta),5),0,round(-math.sin(theta),5),round(math.cos(theta),5),0,0,0,1],"scale":round(.77+(h%63)/100,2),"type":name})
            retained={k:v for k,v in tags.items() if k in TAGS and (k!="name" or kind=="road")}
            data.append({"id":str(f["id"]),"type":kind,"geometry":geo,"tags":retained})
        # Road paint and collision classification share one OSM road-width raster.
        for f in data:
            if f["type"]!="road" or len(f["geometry"])<2:continue
            t=f["tags"];hw=t.get("highway","")
            if hw in ("path","footway","steps","bridleway","cycleway"):continue
            try:width=float(t.get("width",5.5))
            except (TypeError,ValueError):width=5.5
            draw.line([grid(p) for p in f["geometry"]],fill=5,width=max(1,min(8,round(width/4))))
        # Woodland fill: the mapped tree points above stay the base; Natural England
        # DWOOD polygons plant the canopy they record on a 14 m grid (3.5 px at
        # 4 m/px) with +/-4 m jitter, keeping 9 m from any existing tree and off
        # water, roads and buildings.
        def in_ring(ring,x,y):
            inside=False
            for i in range(len(ring)):
                a,b=ring[i-1],ring[i]
                if (a[1]>y)!=(b[1]>y) and x<a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
            return inside
        def plant(x,y):
            if not(0<=x<n-1 and 0<=y<n-1) or layer.getpixel((int(x),int(y))) in (2,5,7) or occupied(x,y):return False
            h=int.from_bytes(sha256(f"{x:.2f},{y:.2f}".encode()).digest()[:4],"little")
            name="mapng_tree_tree_oak_forest_a" if h%5 else "mapng_tree_tree_beech_small_c"
            theta=h%360*math.pi/180
            trees[name].append({"ctxid":0,"pos":[round(4*x-4096,3),round(4*y-4096,3),round(elev(x,y),3)],"rotationMatrix":[round(math.cos(theta),5),round(math.sin(theta),5),0,round(-math.sin(theta),5),round(math.cos(theta),5),0,0,0,1],"scale":round(.7+(h%1000)/1000*.3,2),"type":name})
            tree_grid[(int(x//3),int(y//3))].append((x,y))
            return True
        added_woodland=0
        for ring in woodland:
            xs=[p[0] for p in ring];ys=[p[1] for p in ring]
            for ix in range(math.ceil((min(xs)-1)/3.5),math.floor((max(xs)+1)/3.5)+1):
                for iy in range(math.ceil((min(ys)-1)/3.5),math.floor((max(ys)+1)/3.5)+1):
                    h=int.from_bytes(sha256(f"{ix},{iy}".encode()).digest()[:4],"little")
                    jx=ix*3.5+(h%2001-1000)/1000
                    jy=iy*3.5+(h>>11)%2001/1000-1
                    if in_ring(ring,jx,jy) and plant(jx,jy):added_woodland+=1
        save("data/mapped-features.json",enc({"licence":"ODbL-1.0","attribution":"© OpenStreetMap contributors, Overture Maps Foundation","terrain":report["terrain"],"features":data}))
        # Terrain holes expose the independent tunnel-floor and bridge collision meshes.
        holes=Image.frombytes("L",(n,n),terrain[5+2*n*n:5+3*n*n]).point(lambda v:255 if v==255 else 0)
        layer.paste(255,(0,0,n,n),holes)
        save("art/terrains/terrain.ter",terrain[:5]+ground+layer.tobytes()+terrain[5+3*n*n:])
        pal=Image.new("P",(1,1));pal.putpalette([v for c in PALETTE for v in c]+[0]*(768-3*len(PALETTE)))
        painted=Image.frombytes("P",layer.size,layer.tobytes());painted.putpalette(pal.getpalette())
        save("art/terrains/terrain.png",png(painted.convert("RGB").transpose(Image.Transpose.FLIP_TOP_BOTTOM)))
        height=Image.frombytes("I;16",(n,n),ground)
        save("art/terrains/terrain.terrainheightmap.png",png(height.transpose(Image.Transpose.FLIP_TOP_BOTTOM)))
        for suffix in ("","_sm"):
            for name,color in (("ao",(255,255,255)),("nm",(128,128,255)),("r",(174,174,174))):
                save("art/terrains/shared_"+name+suffix+".png",png(Image.new("RGB",(8,8),color)))
        windows=Image.new("RGB",(64,64),"#17191b");pen=ImageDraw.Draw(windows)
        for x in (9,38):
            for y in (7,36):pen.rectangle((x,y,x+12,y+15),fill="#bd9d70")
        save("map_assets/custom_assets/osm_objects/beamng_facade_e.png",png(windows))
        forest=json.loads(src.read(LEVEL+"art/forest/managedItemData.json"))
        defs={}
        for name,items in trees.items():
            f=forest[name];native=f["shapeFile"].split("_assets/levels/")[-1]
            if not native.startswith(("east_coast_usa/","italy/","west_coast_usa/","Utah/","driver_training/")):raise ValueError(native)
            items[:]=[o for o in items if layer.getpixel((int((o["pos"][0]+4096)/4),int((o["pos"][1]+4096)/4))) not in (5,7)]
            defs[name]={"name":name,"internalName":name,"class":"TSForestItemData","shapeFile":"/levels/"+native,"radius":2,"windScale":.3}
            save("forest/"+name+".forest4.json",rows(items))
        for name,items in rocks.items():
            f=forest[name];native=f["shapeFile"].split("_assets/levels/")[-1]
            if not native.startswith(("east_coast_usa/","italy/","west_coast_usa/","Utah/","driver_training/")):raise ValueError(native)
            defs[name]={"name":name,"internalName":name,"class":"TSForestItemData","shapeFile":"/levels/"+native,"radius":2,"windScale":.3}
            save("forest/"+name+".forest4.json",rows(items))
        save("art/forest/managedItemData.json",enc(defs))
        shapes=0
        for member in src.infolist():
            if not member.filename.startswith(LEVEL) or member.is_dir():continue
            rel=member.filename[len(LEVEL):]
            if rel.startswith(SIGN_DIRS) and rel.endswith((".dae",".png","main.materials.json")):
                save(rel,src.read(member));continue
            if rel.startswith("map_assets/custom_assets/terrain_backdrop/Textures/") and rel.endswith((".png",".jpg",".dds")):
                save(rel,src.read(member));continue
            if rel.startswith("map_assets/custom_assets/") and rel.endswith(".dae") and PurePosixPath(rel).parent.name in CATEGORIES:
                blob=src.read(member)
                if b"<COLLADA" not in blob[:512] or b"<init_from>data:" in blob:raise ValueError(rel)
                save(rel,blob);shapes+=1;continue
            if rel.startswith("map_assets/official_assets/") and rel.endswith(".link"):
                path=json.loads(src.read(member))["path"]
                if not path.startswith(("/levels/","/art/","/assets/","/vehicles/")) or ".." in path:raise ValueError(rel)
                save(rel,enc({"path":path,"type":"normal"}));continue
            if rel.endswith("main.materials.json") and (rel.startswith("map_assets/") or rel.startswith("art/roads/") or rel.startswith("art/decals/")):
                save(rel,enc(material_refs(json.loads(src.read(member)))));continue
            if rel.startswith("main/") and rel.endswith("items.level.json"):
                items=[]
                for obj in lines(src.read(member)):
                    shape=obj.get("shapeName","")
                    if any(s in shape for s in ("/mapng_flag/","/lamp_glow/")):continue
                    if obj.get("class")=="LevelInfo":obj.pop("globalEnviromentMap",None)
                    # The open edition uses tree instances generated above.
                    if obj.get("class")=="GroundCover":continue
                    items.append(obj)
                save(rel,rows(items));continue
            if rel in {"terrain.terrain.json","art/terrains/main.materials.json","signals.json","map.json","city.sites.json"}:
                save(rel,src.read(member))
        save("mainLevel.lua",b"return {}\n")
        preview=Image.open(ROOT/"previews"/"bussage.jpg");save("preview.png",png(preview))
        info={"title":"Bussage and Chalford | Open Edition","authors":"Bussage map contributors","description":"Gloucestershire, England. Open elevation and mapped streets, buildings and British road signs. Start on The Hawthorns.","previews":["preview.png"],"defaultSpawnPointName":"spawn_default","size":[8192,8192],"roadRules":{"rightHandDrive":True},"biome":"Gloucestershire, England"}
        local_info=json.loads(src.read(LEVEL+"info.json"))
        for key in ("spawnPoints","country","region","roadRules","supportsTraffic","supportsTimeOfDay"):
            if key in local_info:info[key]=local_info[key]
        save("info.json",enc(info))
        for name in ("ATTRIBUTION.md","LICENSE","MAPNG-LICENSE.txt"):out.writestr(META+name,(ROOT/name).read_bytes())
        out.writestr(META+"icon.jpg",(ROOT/"previews"/"bussage.jpg").read_bytes())
        out.writestr(META+"info.json",enc({"title":info["title"],"version_string":"0.4.2","category_title":"Terrains, Levels, Maps","resource_category_id":9,"authors":["Bussage map contributors"],"tag_line":"Explore Bussage and Chalford in Gloucestershire","message":info["description"],"via":"https://github.com/sdjayna/bussage-beamng"}))
    print(f"{shapes} procedural geographic meshes, {sum(map(len,trees.values()))} trees ({added_woodland} planted in DWOOD), {len(data)} mapped features")

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("target",type=Path)
    args=p.parse_args();build(args.source,args.target)
