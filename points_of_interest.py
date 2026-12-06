"""Place named local Free Roam starts and remove postcode text from level metadata."""
import argparse
from io import BytesIO
import json
import math
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
from uuid import uuid5,NAMESPACE_URL
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from PIL import Image,ImageDraw
from build import lines
from road_surface import sample,path_samples,records,encoded
from plates import font

LANDMARKS=[
    ("Bussage Village Hall",51.729053,-2.169497),
    ("Bussage Park",51.727427,-2.168575),
    ("The Ridgeway, Bussage",51.731040,-2.165809),
    ("Chalford Parish Centre",51.729617,-2.160349),
    ("Chalford Village Shop",51.721668,-2.149163),
    ("Chalford Round House",51.720875,-2.158240),
    ("Chalford Hill",51.724756,-2.148739),
    ("France Lynch Pleasure Ground",51.728721,-2.146582),
    ("Beaudesert Park School",51.700455,-2.211727),
    ("Stroud High School",51.746119,-2.232581),
]
POSTCODE=re.compile(rb"\b[A-Z]{1,2}\d[A-Z0-9]?\s+\d[A-Z]{2}\b",re.I)
def build(src,dest):
    if dest.exists():raise ValueError("Choose an unused destination")
    with TemporaryDirectory(dir=dest.parent) as scratch, ZipFile(src) as z:
        paths=z.namelist();root=next(p[:-9] for p in paths if p.startswith("levels/") and p.count("/")==2 and p.endswith("/info.json"))
        prefix=root+"main/MissionGroup/";src_report=root+"mapng_source/export_report.json"
        if src_report in paths: data=json.loads(z.read(src_report))
        else:data=json.loads(z.read(root+"data/mapped-features.json"))
        bounds=data["terrain"]["bounds"]
        to_xy=lambda lat,lon:((lon-bounds["west"])/(bounds["east"]-bounds["west"])*8192-4096,(lat-bounds["south"])/(bounds["north"]-bounds["south"])*8192-4096)
        ter=z.read(root+"art/terrains/terrain.ter");n=struct.unpack_from("<I",ter,1)[0]
        h=np.frombuffer(ter,"<u2",n*n,5).reshape(n,n).astype(float)*(232/65535)-1.2
        strokes=[];choices=[]
        for k in paths:
            if "/Decal_Roads/" not in k or not k.endswith("items.level.json"):continue
            for o in lines(z.read(k)):
                if o.get("drivability",0)<=0 or len(o.get("nodes",[]))<2:continue
                nodes=o["nodes"];strokes.append(np.array(nodes)[:,:2]);pts=path_samples(nodes)
                if pts is None or o.get("drivability",0)<.7 or o.get("overObjects") or len(pts[0])<20:continue
                x,y,dx,dy,width=pts
                for j in range(8,len(x)-8,5):
                    if width[j]>=4.0:choices.append([x[j],y[j],dx[j],dy[j],width[j]])
        all_pts=np.asarray(choices)
        spfile=prefix+"PlayerDropPoints/items.level.json";spheres=lines(z.read(spfile))
        default=next(o for o in spheres if o.get("name")=="spawn_default")
        info=json.loads(z.read(root+"info.json"))
        info["defaultSpawnPointName"]="spawn_default"
        info["description"]="Explore Bussage, Chalford Hill, Chalford and France Lynch in Gloucestershire. Begin in the left lane on The Hawthorns or choose a local landmark."
        info["spawnPoints"]=[]
        updates={}
        cover=Image.open(Path(__file__).parent/"previews"/"bussage.jpg")
        buf=BytesIO();cover.save(buf,"PNG");updates[root+"preview.png"]=buf.getvalue()
        picked=[("The Hawthorns, Bussage",default)]
        for title,lat,lon in LANDMARKS:
            u,v=to_xy(lat,lon)
            x,y,dx,dy,width=all_pts[np.argmin((all_pts[:,0]-u)**2+(all_pts[:,1]-v)**2)]
            if math.hypot(x-u,y-v)>160:raise ValueError("No public road by "+title)
            x-=dy*width/4;y+=dx*width/4
            name="spawn_"+re.sub("[^a-z0-9]+","_",title.lower()).strip("_")
            spawn={**default,"name":name,"persistentId":str(uuid5(NAMESPACE_URL,"bussage/spawn/"+name)),"position":[round(x,3),round(y,3),round(float(sample(h,np.array(x),np.array(y),8192/n))+.48,3)],"rotationMatrix":[round(-dy,7),round(dx,7),0,round(-dx,7),round(-dy,7),0,0,0,1]}
            picked.append((title,spawn))
        for title,spawn in picked:
            x,y=spawn["position"][:2];im=Image.new("RGB",(640,360),"#c9d5bb");d=ImageDraw.Draw(im)
            for points in strokes:
                if np.max(points[:,0])<x-650 or np.min(points[:,0])>x+650 or np.max(points[:,1])<y-390 or np.min(points[:,1])>y+390:continue
                xy=[(round(320+(a-x)*.53),round(170-(b-y)*.53)) for a,b in points]
                d.line(xy,fill="#898c78",width=4);d.line(xy,fill="#fff7df",width=2)
            d.ellipse((311,161,329,179),fill="#b5492d",outline="white",width=3)
            d.rectangle((0,291,640,360),fill="#1e3b30");d.text((22,309),title,font=font(27),fill="#fff7df")
            buf=BytesIO();im.save(buf,"JPEG",quality=88)
            photo="art/points_of_interest/"+spawn["name"]+".jpg";updates[root+photo]=buf.getvalue()
            info["spawnPoints"].append({"name":title,"translationId":title,"description":"Free Roam starting point near "+title,"objectname":spawn["name"],"preview":photo,"previews":[]})
        updates[spfile]=records([s for _,s in picked]);updates[root+"info.json"]=encoded(info)
        for k in paths:
            if k.startswith("mod_info/") and k.endswith("/icon.jpg"):updates[k]=(Path(__file__).parent/"previews"/"bussage.jpg").read_bytes()
        packed=Path(scratch)/"complete.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=4) as out:
            for member in z.infolist():
                k=member.filename
                if k in updates:continue
                b=z.read(member)
                if k.endswith((".json",".md",".txt",".lua")):b=POSTCODE.sub(b"",b)
                out.writestr(member,b)
            for k,b in updates.items():out.writestr(k,b)
        with ZipFile(packed) as check:
            if check.testzip():raise ValueError("Invalid ZIP")
        packed.rename(dest)
    print("Free Roam starts:",", ".join(t for t,_ in picked))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args();build(args.source,args.output)
