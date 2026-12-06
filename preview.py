"""Draw a road atlas of the level using the embedded OpenStreetMap features."""
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile
from PIL import Image, ImageDraw
from build import LEVEL
from plates import font

def render(report):
    w,h=1440,810
    image=Image.new("RGB",(w,h),"#d3dbc4")
    pen=ImageDraw.Draw(image)
    bounds=report["terrain"]["bounds"]
    def coords(f):
        return [(round(w/2+((p["lng"]-bounds["west"])/(bounds["east"]-bounds["west"])-.5)*w*2.3),round(390-( (p["lat"]-bounds["south"])/(bounds["north"]-bounds["south"])-.5)*w*2.3)) for p in f["geometry"] if "lng" in p]
    features=report["mapData"]["features"]
    for f in features:
        tag=f.get("tags",{})
        if f["type"] not in ("landuse","water","building"):continue
        points=coords(f)
        if len(points)<3:continue
        colour="#95af89" if tag.get("natural")=="wood" or tag.get("landuse")=="forest" else "#c2ceae"
        if f["type"]=="building":colour="#abaca2"
        if f["type"]=="water":colour="#82a9b5"
        pen.polygon(points,fill=colour)
    for f in features:
        if f["type"]!="road":continue
        points=coords(f)
        if len(points)<2:continue
        major=f.get("tags",{}).get("highway") in ("primary","secondary","tertiary")
        pen.line(points,fill="#967956" if major else "#adad9b",width=6 if major else 3)
        pen.line(points,fill="#ffe5aa" if major else "#fcf8ea",width=4 if major else 2)
    pen.rounded_rectangle((46,42,689,212),radius=10,fill="#19392e")
    pen.text((76,54),"BUSSAGE",font=font(76),fill="#f8f2df")
    pen.text((80,151),"& CHALFORD  /  GLOUCESTERSHIRE",font=font(24),fill="#d1dcbc")
    pen.ellipse((w/2-9,381,w/2+9,399),fill="#a5442c",outline="white",width=3)
    pen.rectangle((0,h-40,w,h),fill="#19392e")
    pen.text((32,h-33),"Map data © OpenStreetMap contributors, Overture Maps Foundation",font=font(18),fill="#e3e9d7")
    return image

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level");parser.add_argument("output",type=Path)
    args=parser.parse_args()
    with ZipFile(args.level) as z:
        report=json.loads(z.read(LEVEL+"mapng_source/export_report.json"))
    render(report).save(args.output,quality=91)

