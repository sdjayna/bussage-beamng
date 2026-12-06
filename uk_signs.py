"""Fit UK faces to equivalent mapped traffic signs in a street-plated Bussage export."""
import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image, ImageDraw, ImageOps
from build import LEVEL, SIGNS, dump, lines
from plates import model, png

ART = LEVEL + "art/uk_traffic_signs/"
DIAGRAMS = {
    "stop":"601.1", "give_way":"602", "noentry":"616", "one_way":"652",
    "warn_bend_l":"512L", "warn_bend_r":"512", "warn_doublebend_l":"513",
    "warn_doublebend_r":"513R", "roundabout":"510", "warn_humps":"557.1",
    "arrow_right":"chevron_right", "arrow_left":"chevron_left",
}

def artwork(folder):
    result = {}
    wanted = set(DIAGRAMS.values())
    for archive in folder.glob("*-jpg.zip"):
        with ZipFile(archive) as source:
            for member in source.namelist():
                path = Path(member)
                if path.suffix.lower() != ".jpg" or path.stem not in wanted:
                    continue
                im = Image.open(BytesIO(source.read(member))).convert("RGBA")
                im.thumbnail((768,768), Image.Resampling.LANCZOS)
                # Peel the connected white paper. Closed white regions belong to the sign.
                im = ImageOps.expand(im, 2, (255,255,255,255))
                ImageDraw.floodfill(im,(0,0),(0,0,0,0),thresh=60)
                box=im.getchannel("A").getbbox()
                if not box: raise ValueError("Empty diagram "+path.stem)
                result[path.stem] = im.crop(box)
    chevron = Image.new("RGBA",(720,240),"black")
    pen = ImageDraw.Draw(chevron)
    for left in (28,253,478):
        pen.polygon([(left,14),(left+79,14),(left+181,120),(left+79,226),(left,226),(left+102,120)],fill="white")
    result["chevron_right"] = chevron
    result["chevron_left"] = ImageOps.mirror(chevron)
    if wanted-result.keys(): raise ValueError("Missing DfT diagrams: "+str(wanted-result.keys()))
    return result

def convert(source, destination, pictures):
    if destination.exists(): raise ValueError("Choose an unused output filename")
    images=artwork(pictures)
    changes, counts={}, Counter()
    with TemporaryDirectory(dir=destination.parent) as temp, ZipFile(source) as old:
        materials=json.loads(old.read(ART+"main.materials.json")) if ART+"main.materials.json" in old.NameToInfo else {}
        rows=[]
        for obj in lines(old.read(SIGNS)):
            shape = Path(obj.get("shapeName","")).stem
            if not shape.startswith("italy_traf_sign_"):
                rows.append(obj)
                continue
            role=shape.removeprefix("italy_traf_sign_")
            if role in ("priorityroad","speed_60"):
                counts["omitted_"+role]+=1
                continue
            diagram=DIAGRAMS[role]
            key="bsg_traffic_"+diagram.lower().replace(".","_")
            obj["shapeName"]="/"+ART+key+".dae"
            rows.append(obj)
            counts[diagram]+=1
            if key in materials: continue
            pic=images[diagram]
            changes[ART+key+".dae"]=model(key,pic.width/pic.height,traffic=True).encode()
            back=Image.new("RGBA",pic.size,(112,122,117,255))
            back.putalpha(ImageOps.mirror(pic.getchannel("A")))
            for material, image in ((key,pic),(key+"_back",back)):
                path=ART+material+".png"
                changes[path]=png(image)
                materials[material]={"class":"Material","name":material,"mapTo":material,"version":1.5,
                    "alphaTest":True,"alphaRef":110,"Stages":[{"baseColorMap":"/"+path,"roughnessFactor":.72},{},{},{}]}
        changes[ART+"main.materials.json"]=dump(materials)
        changes[SIGNS]=b"\n".join(json.dumps(obj,ensure_ascii=False).encode() for obj in rows)+b"\n"
        info=json.loads(old.read(LEVEL+"info.json"))
        info.update(biome="Gloucestershire, England",features="British road signs, local street names, left-hand traffic, mapped buildings and trees")
        changes[LEVEL+"info.json"]=dump(info)
        changes["mod_info/bussage_and_chalford/ATTRIBUTION.md"]=(Path(__file__).parent/"ATTRIBUTION.md").read_bytes()
        changes["mod_info/bussage_and_chalford/LICENSE"]=(Path(__file__).parent/"LICENSE").read_bytes()
        packed=Path(temp)/"map.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=2) as new:
            for member in old.infolist():
                if member.filename not in changes:new.writestr(member,old.read(member))
            for name,data in changes.items():new.writestr(name,data)
        with ZipFile(packed) as new:
            if new.testzip():raise ValueError("ZIP failed integrity check")
        packed.rename(destination)
    print(dict(counts))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("pictures",type=Path,help="Folder with the UK DfT traffic-sign JPG archives")
    a=p.parse_args()
    convert(a.source,a.destination,a.pictures)

