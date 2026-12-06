"""Replace inferred bend-board clutter and install sourced British signs in either edition."""
import argparse
from collections import Counter
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from build import lines
from plates import font, model, png
from road_surface import encoded, records, sample

HERE = Path(__file__).parent
INVENTORY = HERE / "sign_locations.json"

def face_rotation(east, north):
    return [round(-north, 7), round(east, 7), 0, round(-east, 7), round(-north, 7), 0, 0, 0, 1]

def paper_cutout(folder, category, code):
    with ZipFile(folder / (category + "-jpg.zip")) as archive:
        name = next(n for n in archive.namelist() if Path(n).name == code + ".jpg")
        im = Image.open(BytesIO(archive.read(name))).convert("RGBA")
    im = ImageOps.expand(im, 3, "white")
    ImageDraw.floodfill(im, (0,0), (0,0,0,0), thresh=48)
    return im.crop(im.getchannel("A").getbbox())

def stacked(one_way, supplementary):
    width = 576
    first = one_way.resize((width, round(width / (one_way.width / one_way.height))), Image.Resampling.LANCZOS)
    second = supplementary.resize((width, round(width / (supplementary.width / supplementary.height))), Image.Resampling.LANCZOS)
    result = Image.new("RGBA", (width, first.height + 14 + second.height))
    result.paste(first, (0,0))
    result.paste(second, (0, first.height + 14))
    return result

def bridge_warning():
    # Original diagram 530A illustration with a locally reconstructed height legend.
    im = Image.new("RGBA", (1024, 896))
    d = ImageDraw.Draw(im)
    d.polygon([(512,15),(1012,878),(12,878)], fill=(227,24,55))
    d.polygon([(512,131),(909,815),(115,815)], fill="white")
    d.polygon([(444,317),(580,317),(512,411)], fill="black")
    d.text((512,526),"3.5 m",font=font(114),fill="black",anchor="mm")
    d.text((512,664),"11′-9″",font=font(114),fill="black",anchor="mm")
    return im

def sign_rows(root, archive, folder):
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    source = root + "mapng_source/export_report.json"
    if source not in archive.NameToInfo:
        source = root + "data/mapped-features.json"
    bounds = json.loads(archive.read(source))["terrain"]["bounds"]
    terrain = archive.read(root + "art/terrains/terrain.ter")
    n = int.from_bytes(terrain[1:5], "little")
    height = np.frombuffer(terrain, "<u2", n*n, 5).reshape(n,n) * (232 / 65535) - 1.2
    # sample() consumes absolute elevations supplied by the caller.
    art = root + "art/uk_traffic_signs/"
    materials = json.loads(archive.read(art + "main.materials.json"))
    assets = {}
    one_way = paper_cutout(folder, "regulatory-signs", "652")
    pictures = {"652_820":stacked(one_way, paper_cutout(folder, "information-signs", "820")),
                "671":paper_cutout(folder, "speed-limit-signs", "671"), "knapp_530a":bridge_warning()}
    for suffix, pic in pictures.items():
        key = "bsg_traffic_" + suffix
        assets[art + key + ".dae"] = model(key, pic.width / pic.height, traffic=True).encode()
        back = Image.new("RGBA", pic.size, (116,122,119))
        back.putalpha(ImageOps.mirror(pic.getchannel("A")))
        for material, image in ((key,pic),(key+"_back",back)):
            path = art + material + ".png"
            assets[path] = png(image)
            materials[material] = {"class":"Material","name":material,"mapTo":material,"version":1.5,
                                   "alphaTest":True,"alphaRef":96,"Stages":[{"baseColorMap":"/"+path,"roughnessFactor":0.68},{},{},{}]}
    assets[art + "main.materials.json"] = encoded(materials)
    placed = []
    def add(name, suffix, x, y, h, east, north):
        placed.append({"__parent":"signs","class":"TSStatic","name":name,
                       "persistentId":str(uuid5(NAMESPACE_URL,"bussage/signs/"+name)),
                       "position":[round(float(q),3) for q in (x,y,h)],
                       "rotationMatrix":face_rotation(east,north),
                       "shapeName":"/"+art+"bsg_traffic_"+suffix+".dae","collisionType":"None",
                       "useInstanceRenderData":True})
    for point in inventory["points"]:
        x = (point["lon"]-bounds["west"])/(bounds["east"]-bounds["west"])*8192-4096
        y = (point["lat"]-bounds["south"])/(bounds["north"]-bounds["south"])*8192-4096
        bearing = math.radians(point["face_degrees"])
        add("bsg_osm_sign_"+str(point["node"]), "_".join(point["diagrams"]), x, y,
            sample(height, np.array(x), np.array(y), 8192/n), math.sin(bearing), math.cos(bearing))
    for name, reverse in (("Knapp_Lane",True),("Knapp_Lane_4",False)):
        path = root + "main/MissionGroup/Decal_Roads/" + name + "/items.level.json"
        nodes = next(np.array(o["nodes"]) for o in lines(archive.read(path)) if o.get("drivability",0)>0)
        if reverse:
            nodes = nodes[::-1]
        lengths = np.r_[0,np.cumsum(np.linalg.norm(np.diff(nodes[:,:2],axis=0),axis=1))]
        def at(distance):
            return np.array([np.interp(distance,lengths,nodes[:,i]) for i in range(4)])
        centre = at(14)
        away = (at(15)-at(13))[:2]
        away /= np.linalg.norm(away)
        x,y = centre[:2] + np.array([away[1],-away[0]])*(centre[3]/2+0.85)
        add("bsg_warning_"+name.lower(), "knapp_530a", x,y,centre[2],*away)
    return placed, assets

def build(source, destination, folder):
    if destination.exists():
        raise ValueError("Choose a new destination")
    with TemporaryDirectory(dir=destination.parent) as tmp, ZipFile(source) as archive:
        root = next(n[:-9] for n in archive.namelist() if n.startswith("levels/") and n.count("/")==2 and n.endswith("/info.json"))
        placed, changes = sign_rows(root, archive, folder)
        scene = root + "main/MissionGroup/signs/items.level.json"
        kept = []
        removed = Counter()
        for obj in lines(archive.read(scene)):
            face = Path(obj.get("shapeName","")).stem
            if face in ("bsg_traffic_chevron_right","bsg_traffic_chevron_left"):
                removed["inferred_chevron_boards"] += 1
                continue
            if any(obj.get("name") == p["name"] or
                   (face=="bsg_traffic_652" and "_652" in p["shapeName"] and
                    math.dist(obj["position"][:2],p["position"][:2])<6) for p in placed):
                removed["replaced_signs"] += 1
                continue
            kept.append(obj)
        changes[scene] = records(kept + placed)
        changes[root+"data/sign-locations.json"] = INVENTORY.read_bytes()
        for name in archive.namelist():
            if name.startswith("mod_info/") and name.endswith("/ATTRIBUTION.md"):
                changes[name] = (HERE/"ATTRIBUTION.md").read_bytes()
        packed = Path(tmp)/"signs.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=4) as out:
            for member in archive.infolist():
                if member.filename not in changes:
                    out.writestr(member,archive.read(member))
            for name,data in changes.items():
                out.writestr(name,data)
        with ZipFile(packed) as check:
            if check.testzip():raise ValueError("Bad archive")
        packed.rename(destination)
    print(dict(removed),"placed",len(placed))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("dft_images",type=Path)
    args=parser.parse_args()
    build(args.source,args.destination,args.dft_images)
