"""Regrade ground-level carriageways on a two-metre physics grid and retain mapped hills."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from PIL import Image
from build import lines, street_name

def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()
def records(objects):
    return b"".join(encoded(o)+b"\n" for o in objects)
def sample(field,x,y,step):
    n=len(field)
    u=np.clip((x+4096)/step,0,n-1.00001)
    v=np.clip((y+4096)/step,0,n-1.00001)
    i,j=u.astype(int),v.astype(int)
    a,b=u-i,v-j
    return (1-a)*(1-b)*field[j,i]+a*(1-b)*field[j,i+1]+(1-a)*b*field[j+1,i]+a*b*field[j+1,i+1]
def double(field):
    n=len(field);out=np.empty((2*n,2*n),np.float32)
    out[::2,::2]=field
    out[::2,1:-1:2]=.5*(field[:,:-1]+field[:,1:]);out[::2,-1]=field[:,-1]
    out[1:-1:2]=.5*(out[:-2:2]+out[2::2]);out[-1]=out[-2]
    return out
def profile(values):
    # Continue the local gradient at either end so smoothing a ramp preserves its slope.
    rad=18;k=min(8,len(values)-1)
    start=np.clip((values[k]-values[0])/k,-.22,.22)
    end=np.clip((values[-1]-values[-1-k])/k,-.22,.22)
    padded=np.r_[values[0]+np.arange(-rad,0)*start,values,values[-1]+np.arange(1,rad+1)*end]
    kernel=np.exp(-.5*(np.arange(-rad,rad+1)/6.5)**2)
    return np.convolve(padded,kernel/kernel.sum(),"valid")
def path_samples(nodes):
    v=np.array(nodes,dtype=float)
    distances=np.r_[0,np.cumsum(np.hypot(*np.diff(v[:,:2],axis=0).T))]
    dist=np.arange(0,distances[-1],1.)
    if len(dist)<3:return None
    x,y,width=[np.interp(dist,distances,v[:,i]) for i in (0,1,3)]
    dx,dy=np.gradient(x),np.gradient(y)
    norm=np.maximum(.0001,np.hypot(dx,dy))
    return x,y,dx/norm,dy/norm,width
def fit(old,roads):
    # Heights are in metres relative to the TerrainBlock, including across-grade edges.
    fine=double(old);n=len(fine)
    total=np.zeros_like(fine);weights=np.zeros_like(fine);blend=np.zeros_like(fine)
    profiles=[];protected=[]
    for name,nodes,deck in roads:
        pts=path_samples(nodes)
        if pts is None:continue
        x,y,dx,dy,width=pts
        if deck:
            protected.extend([(x[0],y[0]),(x[-1],y[-1])]);continue
        half=np.clip(width/2,1.3,10.)
        span=np.minimum(half*.55,2.)
        left=sample(old,x-dy*span,y+dx*span,4)
        right=sample(old,x+dy*span,y-dx*span,4)
        h=np.median(np.stack((left,right,sample(old,x,y,4))),axis=0)
        h=profile(h)
        cross=np.clip(profile((left-right)/(2*span)),-.022,.022)
        profiles.append(np.stack((x,y,dx,dy,half,h,np.gradient(h),cross)))
    if not profiles:raise ValueError("No drivable roads")
    def paint(batch):
        x,y,dx,dy,half,h,grade,cross=batch
        cx=np.rint((x+4096)/2).astype(int);cy=np.rint((y+4096)/2).astype(int)
        radius=int(np.ceil((max(half)+5)/2))
        for oy in range(-radius,radius+1):
            for ox in range(-radius,radius+1):
                i,j=cx+ox,cy+oy
                rx,ry=i*2-4096-x,j*2-4096-y
                along=rx*dx+ry*dy;side=ry*dx-rx*dy
                shoulder=np.clip((half+4-abs(side))/3.2,0,1)
                shoulder=shoulder*shoulder*(3-2*shoulder)
                w=np.maximum(0,1-abs(along)/2.1)*shoulder
                good=(w>0)&(i>=0)&(i<n)&(j>=0)&(j<n)
                ji=(j[good],i[good]);weight=w[good]
                z=h[good]+along[good]*grade[good]+side[good]*cross[good]
                np.add.at(total,ji,weight*z)
                np.add.at(weights,ji,weight)
                np.maximum.at(blend,ji,shoulder[good])
    batch=np.concatenate(profiles,axis=1)
    for start in range(0,batch.shape[1],45000):paint(batch[:,start:start+45000])
    # Keep bridge and tunnel abutments at their original elevation and blend the approaches.
    for x,y in protected:
        i,j=round((x+4096)/2),round((y+4096)/2)
        l,r=max(0,i-5),min(n,i+6);b,t=max(0,j-5),min(n,j+6)
        if l>=r or b>=t:continue
        yy,xx=np.ogrid[b:t,l:r]
        fade=np.clip((np.hypot(xx-i,yy-j)*2-2)/6,0,1)
        np.minimum(blend[b:t,l:r],fade,out=blend[b:t,l:r])
    active=weights>0
    fine[active]+=blend[active]*(total[active]/weights[active]-fine[active])
    # Solve across adjoining ways as one surface. Symmetric pairs preserve a steady
    # grade even where a driveway ends or the road mask runs beside a steep bank.
    jj,ii=np.nonzero(blend>.02)
    interior=(jj>0)&(ii>0)&(jj<n-1)&(ii<n-1)
    jj,ii=jj[interior],ii[interior]
    neighbours=[]
    denom=np.zeros(len(jj),np.float32)
    for a,b in ((0,1),(1,0),(1,1),(1,-1)):
        weight=np.minimum(blend[jj-a,ii-b],blend[jj+a,ii+b])/(a*a+b*b)
        neighbours.append((a,b,weight))
        denom+=weight
    rate=.88*blend[jj,ii]/np.maximum(denom,1.e-5)
    for _ in range(20):
        center=fine[jj,ii]
        change=np.zeros_like(center)
        for a,b,weight in neighbours:
            change+=weight*((fine[jj-a,ii-b]+fine[jj+a,ii+b])*.5-center)
        fine[jj,ii]=center+rate*change
    # A bare-earth survey can see the valley underneath a bridge. Join each
    # connected ground approach to the actual deck elevation with a tangent ramp.
    ends=[]
    for _,nodes,deck in roads:
        if not deck or len(nodes)<2:continue
        for order in (nodes,nodes[::-1]):
            a,b=np.array(order[:2])
            dist=np.hypot(*(a[:2]-b[:2]))
            if dist>.15:ends.append((a,(a[2]-b[2])/dist))
    for _,nodes,deck in roads:
        if deck or len(nodes)<2:continue
        for order in (nodes,nodes[::-1]):
            first=order[0]
            hits=[(math.hypot(first[0]-end[0],first[1]-end[1]),end,slope) for end,slope in ends
                  if abs(first[0]-end[0])<3 and abs(first[1]-end[1])<3 and abs(first[2]-end[2])<1.5]
            if not hits:continue
            _,end,g0=min(hits,key=lambda item:item[0])
            pts=path_samples(order)
            if pts is None:continue
            x,y,dx,dy,width=pts
            length=min(28,len(x)-2)
            if length<5:continue
            z=sample(fine,x,y,2)
            h0=end[2]+1.2;h1=z[length]
            g1=np.clip((z[length+1]-z[length-2])/3,-.25,.25)
            g0=np.clip(g0,-.22,.22)
            for j in range(max(0,int((min(y[:length+1])+4096)/2)-6),min(n,int((max(y[:length+1])+4096)/2)+7)):
                for i in range(max(0,int((min(x[:length+1])+4096)/2)-6),min(n,int((max(x[:length+1])+4096)/2)+7)):
                    rx=i*2-4096-x[:length+1];ry=j*2-4096-y[:length+1]
                    k=np.argmin(rx*rx+ry*ry)
                    advance=rx[k]*dx[k]+ry[k]*dy[k];s=k+advance
                    if s < -2 or s>length:continue
                    side=abs(ry[k]*dx[k]-rx[k]*dy[k])
                    w=np.clip((width[k]/2+4-side)/3,0,1)
                    if w<=0:continue
                    t=np.clip(s/length,0,1)
                    target=(2*t**3-3*t*t+1)*h0+(t**3-2*t*t+t)*length*g0+(-2*t**3+3*t*t)*h1+(t**3-t*t)*length*g1
                    tail=min(1,(length-s)/5)
                    fine[j,i]+=(target-fine[j,i])*w*w*(3-2*w)*tail
    return fine
def measure(roads,terrain,step):
    errors={"network":[],"school":[]}
    for name,nodes,deck in roads:
        if deck:continue
        p=path_samples(nodes)
        if p is None:continue
        x,y=p[:2]
        if len(x)<6:continue
        h=sample(terrain,x,y,step)
        e=abs(h[2:-2]-(h[:-4]+h[4:])*.5)*1000
        errors["network"].append(e)
        near=(x[2:-2]+3010)**2+(y[2:-2]+3480)**2<600**2
        if np.any(near):errors["school"].append(e[near])
    return {k:[round(float(v),1) for v in np.percentile(np.concatenate(rows),[95,99,100])] for k,rows in errors.items() if rows}
def build(source,target):
    if target.exists():raise ValueError("Choose an unused output filename")
    with TemporaryDirectory(dir=target.parent) as temp, ZipFile(source) as z:
        paths=z.namelist();root=next(p[:-9] for p in paths if p.startswith("levels/") and p.count("/")==2 and p.endswith("/info.json"))
        terrain_path=root+"art/terrains/terrain.ter";ter=z.read(terrain_path)
        n=struct.unpack_from("<I",ter,1)[0]
        if n!=2048 or ter[0]!=9:raise ValueError("This pass expects the original four-metre Bussage export")
        scale=232/65535
        old=np.frombuffer(ter,"<u2",n*n,5).reshape(n,n).astype(np.float32)*scale
        roads=[];road_files=[]
        for k in paths:
            if "/Decal_Roads/" not in k or not k.endswith("items.level.json"):continue
            road_files.append(k)
            for o in lines(z.read(k)):
                if o.get("class")=="DecalRoad" and o.get("drivability",0)>0 and len(o.get("nodes",[]))>=2:
                    roads.append((o["__parent"],o["nodes"],bool(o.get("overObjects",False))))
        fine=fit(old,roads)
        diagnostics={"roads":len(roads),"protected_deck_sections":sum(deck for _,_,deck in roads),"four_metre_midpoint_mm_before":measure(roads,old,4),"four_metre_midpoint_mm_after":measure(roads,fine,2)}
        classes=np.frombuffer(ter,np.uint8,n*n,5+2*n*n).reshape(n,n).repeat(2,0).repeat(2,1)
        from toadsmoor import crossing
        crossing_parts=crossing(roads,classes,fine)
        raw=np.rint(np.clip(fine/scale,0,65535)).astype("<u2")
        changes={terrain_path:bytes([9])+struct.pack("<I",2*n)+raw.tobytes()+classes.tobytes()+ter[5+3*n*n:]}
        for k in paths:
            if k.endswith("/terrain.terrain.json"):
                data=json.loads(z.read(k));data.update(size=2*n,heightMapSize=4*n*n,layerMapSize=4*n*n);changes[k]=encoded(data)
            if k.endswith("terrain.terrainheightmap.png"):
                buf=BytesIO();Image.fromarray(raw[::-1]).save(buf,format="PNG");changes[k]=buf.getvalue()
        def dz(x,y):
            xx=np.array(x);yy=np.array(y)
            return sample(fine,xx,yy,2)-sample(old,xx,yy,4)
        for k in road_files:
            out=lines(z.read(k))
            for o in out:
                if o.get("class")=="DecalRoad" and o.get("__parent")=="London_Road_38":
                    o["overObjects"]=True
                if o.get("class")!="DecalRoad" or not o.get("nodes") or o.get("overObjects"):continue
                pts=np.array(o["nodes"]);delta=dz(pts[:,0],pts[:,1])
                for node,shift in zip(o["nodes"],delta):node[2]=round(node[2]+float(shift),3)
                if "position" in o:o["position"][2]=round(o["position"][2]+float(delta[0]),3)
            changes[k]=records(out)
        objects=root+"main/MissionGroup/level_objects/items.level.json";objs=lines(z.read(objects))
        for o in objs:
            if o["class"]=="TerrainBlock":o["squareSize"]=2
        changes[objects]=records(objs+crossing_parts)
        from open_edition import simple_material
        matkey=root+"art/roads/main.materials.json"
        road_mats=json.loads(z.read(matkey))
        road_mats["bsg_bridge_asphalt"]=simple_material("bsg_bridge_asphalt",{"baseColorFactor":[.13,.13,.125,1],"roughnessFactor":.92})
        road_mats["bsg_bridge_stone"]=simple_material("bsg_bridge_stone",{"baseColorFactor":[.28,.26,.23,1],"roughnessFactor":.93})
        changes[matkey]=encoded(road_mats)
        for name in paths:
            if "/tunnels/" in name and name.endswith("items.level.json"):
                group=lines(z.read(name))
                for o in group:
                    if "tunnel_t001_apron_" in o.get("shapeName",""):o["collisionType"]="None"
                changes[name]=records(group)
        # Keep grounded objects with the new road. Retain designed speed tables and crossings.
        for group in ("signs","traffic_calming","street_furniture","traffic_signals","PlayerDropPoints","parking_stops"):
            k=root+"main/MissionGroup/"+group+"/items.level.json"
            if k not in paths:continue
            objs=lines(z.read(k))
            relevant=[o for o in objs if o.get("position")]
            if relevant:
                pts=np.array([o["position"] for o in relevant]);delta=dz(pts[:,0],pts[:,1])
                for obj,shift in zip(relevant,delta):obj["position"][2]=round(obj["position"][2]+float(shift),3)
            changes[k]=records(objs)
        src_report=root+"mapng_source/export_report.json"
        features=json.loads(z.read(src_report))["mapData"]["features"] if src_report in paths else json.loads(z.read(root+"data/mapped-features.json"))["features"]
        bad={"bsg_plate_"+sha256(name.encode()).hexdigest()[:14] for f in features if (name:=f.get("tags",{}).get("name","").strip()) and not street_name(name)}
        signs=root+"main/MissionGroup/signs/items.level.json"
        objs=lines(changes[signs]);clean=[o for o in objs if Path(o.get("shapeName","")).stem not in bad]
        diagnostics["route_caption_plates_removed"]=len(objs)-len(clean)
        counts=Counter(Path(o.get("shapeName","")).stem for o in clean if o.get("name","").startswith("bsg_plate_"))
        diagnostics.update(street_plates=sum(counts.values()),street_names=len(counts))
        changes[signs]=records(clean)
        mat=root+"art/street_name_plates/main.materials.json";changes[mat]=encoded({k:v for k,v in json.loads(z.read(mat)).items() if k not in bad})
        for k in paths:
            if k.startswith("mod_info/") and k.endswith("/info.json"):
                info=json.loads(z.read(k));info["version_string"]="0.4.0";info["message"]=f"Lidar terrain, two-metre road surface, {sum(counts.values())} street plates on {len(counts)} named streets.";changes[k]=encoded(info)
            if k.startswith("mod_info/") and k.endswith("/ATTRIBUTION.md"):
                changes[k]=(Path(__file__).parent/"ATTRIBUTION.md").read_bytes()
        packed=Path(temp)/"finished.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=4) as out:
            for member in z.infolist():
                k=member.filename
                if Path(k).stem in bad and "/art/street_name_plates/" in k:continue
                out.writestr(member,changes.pop(k) if k in changes else z.read(member))
        with ZipFile(packed) as check:
            if check.testzip():raise ValueError("Terrain ZIP integrity check failed")
        packed.rename(target)
    print(json.dumps(diagnostics,indent=2))
    return diagnostics
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("target",type=Path)
    args=p.parse_args();build(args.source,args.target)
