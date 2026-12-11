"""Regrade ground-level carriageways on a two-metre physics grid and retain mapped hills."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from PIL import Image
from build import lines, street_name
from street_scene import sequence_signals, day_cycle

def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()
def records(objects):
    return b"".join(encoded(o)+b"\n" for o in objects)
POSITION_ARRAY=re.compile(r'(<float_array id="([^"]*position[^"]*)"[^>]*>)([^<]*)(</float_array>)')
def shift_dae(text,origin,delta,baked=False):
    """Move a DAE's position vertices to the smoothed ground at their own XY."""
    def replace(match):
        head,_,body,tail=match.groups()
        values=np.array([float(v) for v in body.split()])
        if values.size%3:return match.group(0)
        points=values.reshape(-1,3)
        if baked:wx,wy=points[:,0],points[:,1]
        else:wx,wy=origin[0]+points[:,0],origin[1]+points[:,1]
        points[:,2]=points[:,2]+delta(wx,wy)
        return head+" ".join(f"{v:.6f}" for v in points.ravel())+tail
    return POSITION_ARRAY.sub(replace,text)
def sample(field,x,y,step):
    n=len(field)
    u=np.clip((x+4096)/step,0,n-1.00001)
    v=np.clip((y+4096)/step,0,n-1.00001)
    i,j=u.astype(int),v.astype(int)
    a,b=u-i,v-j
    return (1-a)*(1-b)*field[j,i]+a*(1-b)*field[j,i+1]+(1-a)*b*field[j+1,i]+a*b*field[j+1,i+1]
def terrain_world(raw,base_z,max_height):
    """Decode the heightmap into world metres, using the level's own block."""
    return base_z+raw*(max_height/65536)
def terrain_raw(world,base_z,max_height):
    """Encode world metres into the 16-bit heightmap the block expects."""
    return (world-base_z)*(65536/max_height)
def terrain_materials(ter,n):
    """The material names stored after the terrain layer map."""
    tail=ter[5+3*n*n:]
    count=struct.unpack_from("<I",tail,0)[0]
    names=[];o=4
    for _ in range(count):
        length=tail[o];o+=1
        names.append(tail[o:o+length].decode());o+=length
    return names
def double(field):
    n=len(field);out=np.empty((2*n,2*n),np.float32)
    out[::2,::2]=field
    out[::2,1:-1:2]=.5*(field[:,:-1]+field[:,1:]);out[::2,-1]=field[:,-1]
    out[1:-1:2]=.5*(out[:-2:2]+out[2::2]);out[-1]=out[-2]
    return out
def smooth(field,sigma_m=8.,step=4.):
    """A Gaussian low-pass on the height grid, in world metres."""
    s=sigma_m/step;rad=int(np.ceil(3*s));x=np.arange(-rad,rad+1);k=np.exp(-.5*(x/s)**2);k/=k.sum()
    padded=np.pad(field,rad,mode="reflect")
    out=np.apply_along_axis(lambda row:np.convolve(row,k,"valid"),1,padded)
    out=np.apply_along_axis(lambda row:np.convolve(row,k,"valid"),0,out)
    return out.astype(np.float32)
def roughness(field):
    """Chord midpoint deviation in millimetres, median and tails."""
    mid=(field[2:-2,1:-3]+field[2:-2,3:-1]+field[1:-3,2:-2]+field[3:-1,2:-2])*.25
    error=np.abs(field[2:-2,2:-2]-mid)*1000
    return [round(float(v),1) for v in np.percentile(error,[50,95,99])]
DECK_CLEAR_M=.05
def mesh_end_weight(i,count,span=4):
    """A MeshRoad open end meets the ground; the shift fades over `span` nodes."""
    return max(0.,1.-min(i,count-1-i)/span)
def open_end_weight(i,count,span=4):
    """A MeshRoad's last node meets the ground; the fade runs inward from it."""
    return max(0.,1.-(count-1-i)/span)
def deck_ramp_start(deck_z):
    """Terrain height under a deck end: 5 cm below the deck road surface."""
    return deck_z-DECK_CLEAR_M
RAMP_GAP_M=.15
def ramp_length(gap,count):
    """Ramp a ground approach up to a deck mouth over enough metres for a gentle grade."""
    return min(count-2,max(28,int(math.ceil(max(0.,gap)/.08))))
def mouth_blend(gap):
    """A deck-mouth pad blends back to the surrounding ground by this radius."""
    return max(6.,min(20.,6.+6.*max(0.,gap-RAMP_GAP_M)))
def mouth_pads(fine, roads, hard_only=False):
    """Meet every deck mouth at the deck clearance; the nearest end wins a shared cell.

    A pad is a hard clamp within 2.5 m of a deck end and a blend back to the
    surrounding ground beyond it. Two ends closer than the blend radius write
    the same cells; applying them in sequence let a later, lower end overwrite
    an earlier end's hard zone and open a lip or a drop. Every cell therefore
    takes the target of the end nearest to it. The hard radius is wider than
    the bilinear reach of a mouth sample (sqrt(2) metres on a two-metre grid),
    so every cell a mouth samples sits at the target.

    `hard_only` reasserts just the 2.5 m clamp. The tunnel cut lowers ground
    under its approach ribbons after `fit`; this call keeps that lowering out
    of the mouth without touching ground beyond the clamp.
    """
    ends = deck_ends(roads)
    if not ends:
        return fine
    n = len(fine)
    nearest = np.full((n, n), np.inf, np.float32)
    winner = np.full((n, n), -1, np.int16)
    targets = np.array([end[2] - DECK_CLEAR_M for end, _ in ends], np.float32)
    blends = np.array([mouth_blend(float(target) - float(sample(fine, end[0], end[1], 2)))
                       for target, (end, _) in zip(targets, ends)], np.float32)
    for index, (end, _) in enumerate(ends):
        ci, cj = round((end[0] + 4096) / 2), round((end[1] + 4096) / 2)
        limit = 2.5 if hard_only else float(blends[index])
        radius = int(math.ceil(limit / 2))
        for dj in range(-radius, radius + 1):
            for di in range(-radius, radius + 1):
                j, i = cj + dj, ci + di
                if i < 0 or j < 0 or i >= n or j >= n:
                    continue
                dist = math.hypot(i * 2 - 4096 - end[0], j * 2 - 4096 - end[1])
                if dist > limit or dist >= nearest[j, i]:
                    continue
                nearest[j, i] = dist
                winner[j, i] = index
    active = winner >= 0
    index = winner[active].astype(np.intp)
    target = targets[index]
    if hard_only:
        fine[active] = target
    else:
        distance = nearest[active]
        blend = blends[index]
        fade = np.where(distance <= 2.5, 1.,
                        np.clip((blend - distance) / (blend - 2.5), 0, 1))
        fine[active] = target + (fine[active] - target) * (1. - fade)
    return fine


def deck_ends(roads):
    """The outer ends of connected bridge-deck chains, with their outward slope."""
    sections=[nodes for _,nodes,deck in roads if deck and len(nodes)>=2]
    endpoints=[]
    for index,nodes in enumerate(sections):
        endpoints.append((index,nodes[0]))
        endpoints.append((index,nodes[-1]))
    ends=[]
    for index,nodes in enumerate(sections):
        for order in (nodes,nodes[::-1]):
            a=np.array(order[0]);b=np.array(order[1])
            # An end is interior when another deck section ends within 3 m.
            # This joins chains whose nodes are a few centimetres apart, not
            # only those that round to the same tenth of a metre.
            interior=any(math.hypot(a[0]-point[0],a[1]-point[1])<3
                         for other,point in endpoints if other!=index)
            if interior:continue
            dist=math.hypot(*(a[:2]-b[:2]))
            if dist>.15:ends.append((a,(a[2]-b[2])/dist))
    return ends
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
CROWN_PCT=.025
ROAD_SMOOTH_SIGMA_M=8.
REASSERT_END_M=4.
GROUND_TOL_M=.25
ASPHALT_SHOULDER_M=1.5
def is_carriageway(name):
    """A driving lane, not a footway, path, service stub or deck chain."""
    return not name.startswith(("service_", "road_", "footway_", "path_",
                                "cycleway_", "bridleway_"))
def asphalt_band(classes,roads,names,margin=ASPHALT_SHOULDER_M):
    """Lay asphalt physics under every carriageway and a shoulder margin.

    A DecalRoad is only a decal: BeamNG reads grip from the terrain
    material's groundmodel beneath it. The export paints most carriageway
    cells asphalt, but gaps at the centre and grass beyond the edge leave
    the outer tyre on GRASS at speed. This pass paints the corridor plus
    `margin` metres with the asphalt layer and preserves tunnel holes.
    """
    asphalt={index for index,name in enumerate(names)
             if name in ("asphalt","Concrete")}
    if not asphalt:
        return classes
    index=min(asphalt);n=len(classes)
    for name,nodes,deck in roads:
        if deck or not is_carriageway(name):
            continue
        pts=path_samples(nodes)
        if pts is None:
            continue
        x,y,dx,dy,width=pts
        half=np.clip(width/2,1.3,10.)
        cx=np.rint((x+4096)/2).astype(int);cy=np.rint((y+4096)/2).astype(int)
        radius=int(np.ceil((float(np.max(half))+margin+.5)/2))
        for oy in range(-radius,radius+1):
            for ox in range(-radius,radius+1):
                i,j=cx+ox,cy+oy
                rx,ry=i*2-4096-x,j*2-4096-y
                along=rx*dx+ry*dy;side=np.abs(ry*dx-rx*dy)
                w=np.maximum(0,1-np.abs(along)/2.1)
                good=(w>0)&(side<=half+margin)&(i>=0)&(i<n)&(j>=0)&(j<n)
                holes=classes[j[good],i[good]]==255
                ji=(j[good][~holes],i[good][~holes])
                classes[ji]=index
    return classes
def crown(fine, profiles):
    """Restore a 2.5% carriageway crown after the across-way solve.

    The solve pulls the surrounding hillside back into the road, and a
    symmetric crown is invisible to a left-right crossfall statistic. The
    centreline therefore rises by the crown height and the edges stay on the
    fitted surface: a triangular profile of 2.5% of half-width. The top is
    smoothed along the road so a width change does not add a longitudinal
    step. Cells near a deck mouth are later overwritten by the mouth pad.
    """
    total=np.zeros_like(fine);weights=np.zeros_like(fine);n=len(fine)
    for x,y,dx,dy,half,h,grade,cross in profiles:
        top=profile(CROWN_PCT*half)
        cx=np.rint((x+4096)/2).astype(int);cy=np.rint((y+4096)/2).astype(int)
        radius=int(np.ceil((float(np.max(half))+1.)/2))
        for oy in range(-radius,radius+1):
            for ox in range(-radius,radius+1):
                i,j=cx+ox,cy+oy
                rx,ry=i*2-4096-x,j*2-4096-y
                along=rx*dx+ry*dy;side=np.abs(ry*dx-rx*dy)
                edge=np.clip((half+.5-side)/.5,0,1)
                fade=edge*edge*(3-2*edge)
                w=np.maximum(0,1-np.abs(along)/2.1)*fade
                height=top*np.clip(1-side/np.maximum(half,1.e-6),0,1)
                good=(w>0)&(i>=0)&(i<n)&(j>=0)&(j<n)
                ji=(j[good],i[good]);weight=w[good]
                np.add.at(total,ji,weight*height[good])
                np.add.at(weights,ji,weight)
    active=weights>0
    fine[active]+=total[active]/weights[active]
    return fine
def road_smoothing(fine, roads, sigma_m=ROAD_SMOOTH_SIGMA_M):
    """Low-pass each ground carriageway along its length after the crown.

    The exported DecalRoad nodes sample this field, so smoothing the corridor
    smooths the spline the car drives on. A Gaussian of sigma 8 m removes the
    one- and two-node kinks the lidar fit leaves without flattening a hill:
    a steady grade passes through unchanged. Deck mouths are reasserted later
    by the ramp and pad passes, so this pass never decides a bridge height.
    """
    total=np.zeros_like(fine);weights=np.zeros_like(fine);n=len(fine)
    for name,nodes,deck in roads:
        if deck:
            continue
        pts=path_samples(nodes)
        if pts is None:
            continue
        x,y,dx,dy,width=pts
        s=sigma_m;rad=int(np.ceil(3*s))
        k=np.exp(-.5*(np.arange(-rad,rad+1)/s)**2);k/=k.sum()
        # Extend the sampled path beyond both ends along its tangents, so the
        # Gaussian sees the real continuation of the road rather than a
        # mirrored end. A dip 2.6 m from a junction would otherwise keep half
        # its depth; the delta is still applied only inside the corridor.
        back_x=x[0]-dx[0]*np.arange(rad,0,-1)
        back_y=y[0]-dy[0]*np.arange(rad,0,-1)
        fore_x=x[-1]+dx[-1]*np.arange(1,rad+1)
        fore_y=y[-1]+dy[-1]*np.arange(1,rad+1)
        ex=np.r_[back_x,x,fore_x];ey=np.r_[back_y,y,fore_y]
        h=sample(fine,ex,ey,2)
        # Detrend on the road itself. A steady grade must pass through
        # unchanged; the residual is then smoothed with reflection at the
        # extended boundary, which is now real terrain, not an extrapolation.
        idx=np.arange(len(x),dtype=float)
        if len(x)>=2:
            grade,offset=np.polyfit(idx,h[rad:rad+len(x)],1)
        else:
            grade=0.;offset=float(h[rad])
        trend=grade*(np.arange(len(ex),dtype=float)-rad)+offset
        residual=h-trend
        padded=np.pad(residual,rad,mode="reflect")
        delta=np.convolve(padded,k,"valid")+trend-h
        # Cumulative distance along the extended path, so each cell can take
        # the longitudinal delta at its own along-road position. Averaging the
        # deltas of neighbouring samples would only partly cancel a short
        # bump; this cancels it exactly and keeps the lateral crown profile.
        dist=np.r_[0,np.cumsum(np.hypot(np.diff(ex),np.diff(ey)))]
        half=np.clip(width/2,1.3,10.)
        cx=np.rint((x+4096)/2).astype(int);cy=np.rint((y+4096)/2).astype(int)
        radius=int(np.ceil((float(np.max(half))+.5)/2))
        for oy in range(-radius,radius+1):
            for ox in range(-radius,radius+1):
                i,j=cx+ox,cy+oy
                rx,ry=i*2-4096-x,j*2-4096-y
                along=rx*dx+ry*dy;side=np.abs(ry*dx-rx*dy)
                edge=np.clip((half+.5-side)/.5,0,1)
                fade=edge*edge*(3-2*edge)
                alongw=np.maximum(0,1-np.abs(along)/2.1)
                w=alongw*fade
                good=(w>0)&(i>=0)&(i<n)&(j>=0)&(j<n)
                ji=(j[good],i[good]);weight=w[good]
                dcell=np.interp(dist[rad:rad+len(x)][good]+along[good],
                                dist,delta)
                np.add.at(total,ji,weight*dcell)
                np.add.at(weights,ji,weight)
    active=weights>0
    fine[active]+=total[active]/weights[active]
    return fine
def node_heights(fine, old, nodes):
    """Ground nodes take the fitted field; elevated nodes keep their source.

    The old code added `fitted - source` to every node, which preserved
    MapNG's own coarse elevation error. A ground node therefore sat up to
    metres off the field the audit measured, and the car drove that residual.
    A node within GROUND_TOL_M of the source terrain is ground-level and takes
    the field height exactly. A node further away is a structure (embankment,
    retaining wall or deck approach) and keeps its source height plus the
    terrain shift.
    """
    v=np.array(nodes,dtype=float)
    fitted=sample(fine,v[:,0],v[:,1],2)
    source=sample(old,v[:,0],v[:,1],4)
    ground=np.abs(v[:,2]-source)<=GROUND_TOL_M
    return np.where(ground,fitted,v[:,2]+(fitted-source))
def fit(old,roads):
    # Heights are in world metres, decoded from the TerrainBlock's own frame, including across-grade edges.
    fine=double(old);n=len(fine)
    total=np.zeros_like(fine);weights=np.zeros_like(fine);blend=np.zeros_like(fine)
    profiles=[];carriageways=[];tapers=[];protected=[]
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
        if is_carriageway(name):
            carriageways.append(profiles[-1])
            dist=np.r_[0,np.cumsum(np.hypot(np.diff(x),np.diff(y)))]
            fade=np.clip(np.minimum(dist,dist[-1]-dist)/REASSERT_END_M,0,1)
            tapers.append(fade*fade*(3-2*fade))
    if not profiles:raise ValueError("No drivable roads")
    def paint(batch,taper=None):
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
                alongw=np.maximum(0,1-abs(along)/2.1)
                w=alongw*shoulder
                good=(w>0)&(i>=0)&(i<n)&(j>=0)&(j<n)
                ji=(j[good],i[good]);weight=w[good]
                z=h[good]+along[good]*grade[good]+side[good]*cross[good]
                np.add.at(total,ji,weight*z)
                np.add.at(weights,ji,weight)
                np.maximum.at(blend,ji,shoulder[good])
                if taper is not None:
                    # Weight the end fade by the along-road kernel, so a cell
                    # near a full-strength sample does not inherit its taper.
                    np.add.at(taper_total,ji,alongw[good]*taper[good])
                    np.add.at(taper_weight,ji,alongw[good])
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
    # The across-way solve diffuses a hillside through the shoulder fade and
    # tilts a narrow lane up to 44% across, which spends tyre grip before the
    # car can turn. Reassert the carriageway plane after the solve; the
    # shoulder fade still blends to the surrounding ground, so a hillside
    # lane becomes a cut or fill rather than a banked surface.
    if carriageways:
        total=np.zeros_like(fine);weights=np.zeros_like(fine);blend=np.zeros_like(fine)
        taper_total=np.zeros_like(fine);taper_weight=np.zeros_like(fine)
        cw=np.concatenate(carriageways,axis=1);tw=np.concatenate(tapers)
        for start in range(0,cw.shape[1],45000):
            paint(cw[:,start:start+45000],tw[start:start+45000])
        active=weights>0
        fade=taper_total/np.maximum(taper_weight,1.e-5)
        fine[active]+=blend[active]*fade[active]*(total[active]/weights[active]-fine[active])
    # Restore the crown after the solve, so the hillside cannot flatten it.
    fine=crown(fine,profiles)
    # Smooth each carriageway along its length before any node samples it.
    fine=road_smoothing(fine,roads)
    # A bare-earth survey can see the valley underneath a bridge. Join each
    # ground approach to the actual deck elevation with a tangent ramp. A deck
    # split into several sections is one bridge: ramp only its outer ends, not
    # every join between sections.
    ends=deck_ends(roads)
    for _,nodes,deck in roads:
        if deck or len(nodes)<2:continue
        for order in (nodes,nodes[::-1]):
            first=order[0]
            # (a decal road's node z may sit metres under or over the ground; the
            # mouth gap that matters is between the terrain and the deck itself)
            hits=[(math.hypot(first[0]-end[0],first[1]-end[1]),end,slope,deck_ramp_start(end[2])-float(sample(fine,end[0],end[1],2))) for end,slope in ends
                  if abs(first[0]-end[0])<3 and abs(first[1]-end[1])<3 and deck_ramp_start(end[2])-float(sample(fine,end[0],end[1],2))>RAMP_GAP_M]
            if not hits:continue
            _,end,g0,gap=min(hits,key=lambda item:item[0])
            pts=path_samples(order)
            if pts is None:continue
            x,y,dx,dy,width=pts
            length=ramp_length(gap,len(x))
            # A short stub still joins the deck; skipping it left a lip.
            if length<2:continue
            z=sample(fine,x,y,2)
            # The deck mesh's top is its road surface; keep terrain 5 cm
            # under it, as BeamNG.Earth does, so a car rolls on without a lip.
            h0=deck_ramp_start(end[2]);h1=z[length]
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
    # The ramp samples between grid cells, so the mouth itself can keep a lip.
    # Open a pad at every deck end: terrain within 2.5 m meets the deck
    # clearance and blends back to the surrounding ground. A bridge with no
    # road approach (Stanton's Bridge, Bismore Bridge) needs its abutment
    # ground raised, not just a hill levelled.
    return mouth_pads(fine, roads)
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
        objects=root+"main/MissionGroup/level_objects/items.level.json"
        objs=lines(z.read(objects))
        block=next((o for o in objs if o.get("class")=="TerrainBlock"),None)
        if block is None:raise ValueError("Missing TerrainBlock")
        base_z=float(block["position"][2]);max_height=float(block["maxHeight"])
        old=terrain_world(np.frombuffer(ter,"<u2",n*n,5).reshape(n,n).astype(np.float32),
                          base_z,max_height)
        base=smooth(old,8.,4.)
        roads=[];road_files=[]
        for k in paths:
            if "/Decal_Roads/" not in k or not k.endswith("items.level.json"):continue
            road_files.append(k)
            for o in lines(z.read(k)):
                if o.get("class")=="DecalRoad" and o.get("drivability",0)>0 and len(o.get("nodes",[]))>=2:
                    roads.append((o["__parent"],o["nodes"],bool(o.get("overObjects",False)) or o["__parent"]=="London_Road_38"))
        fine=fit(base,roads)
        diagnostics={"roads":len(roads),"protected_deck_sections":sum(deck for _,_,deck in roads),"deck_ramp_ends":len(deck_ends(roads)),"deck_ramp_clearance_m":DECK_CLEAR_M,"terrain_smoothing_sigma_m":8.0,"road_smoothing_sigma_m":ROAD_SMOOTH_SIGMA_M,"reassert_end_m":REASSERT_END_M,"asphalt_shoulder_m":ASPHALT_SHOULDER_M,"terrain_midpoint_mm_before":roughness(old),"terrain_midpoint_mm_after":roughness(base),"four_metre_midpoint_mm_before":measure(roads,old,4),"four_metre_midpoint_mm_after":measure(roads,fine,2)}
        classes=np.frombuffer(ter,np.uint8,n*n,5+2*n*n).reshape(n,n).repeat(2,0).repeat(2,1)
        from toadsmoor import crossing
        crossing_parts=crossing(roads,classes,fine)
        # The tunnel cut lowers ground under its approach ribbons; keep that
        # lowering out of the 2.5 m hard zone at every deck mouth.
        mouth_pads(fine,roads,hard_only=True)
        # Only the open ends meet terrain. The floor portals join the approach
        # starts at the same height, so tapering those would pull the tunnel
        # floor away from its approaches. The overbridge is a deck above ground
        # and needs a longer ramp at each end.
        tapered=0
        for o in crossing_parts:
            if o.get("class")!="MeshRoad" or len(o.get("nodes",[]))<2:continue
            name=o.get("name","")
            ends="last" if "_approach_" in name else "both" if "overbridge" in name else "none"
            if ends=="none":continue
            span=12 if "overbridge" in name else 4
            nodes=o["nodes"];count=len(nodes)
            for i,node in enumerate(nodes):
                if ends=="last" and i==0:continue
                w=open_end_weight(i,count,span) if ends=="last" else mesh_end_weight(i,count,span)
                if w>0:
                    node[2]=round(node[2]+float(sample(fine,node[0],node[1],2)-node[2])*w,3)
                    if w==1.:tapered+=1
        classes=asphalt_band(classes,roads,terrain_materials(ter,n))
        raw=np.rint(np.clip(terrain_raw(fine,base_z,max_height),0,65535)).astype("<u2")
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
                heights=node_heights(fine,old,o["nodes"])
                for node,height in zip(o["nodes"],heights):node[2]=round(float(height),3)
                if "position" in o:o["position"][2]=round(float(heights[0]),3)
            changes[k]=records(out)
        objects=root+"main/MissionGroup/level_objects/items.level.json";objs=lines(z.read(objects))
        diagnostics["designed_objects_kept_at_source_elevation"]=sum(1 for o in objs if o.get("class")=="TSStatic" and o.get("name","").startswith(("bridge_","terrain_backdrop")))
        diagnostics["meshroad_ends_regrounded"]=tapered
        for o in objs:
            if o["class"]=="TerrainBlock":o["squareSize"]=2
        # Three kinds of placement. MapNG bakes sidewalk and wire meshes in
        # world coordinates at an identity transform; buildings and railways
        # keep world tile origins with local vertices; props carry world
        # positions and local meshes. Only the last group can move as a whole.
        placed=[];baked=0;local=0
        for o in objs:
            if o.get("class")!="TSStatic" or not o.get("position"):continue
            name=o.get("name","");shape=o.get("shapeName","")
            if name.startswith(("bridge_","terrain_backdrop")):continue
            path=shape.lstrip("/")
            if name.startswith(("sidewalks_","power_wire")):
                if path in paths:
                    changes[path]=shift_dae(z.read(path).decode("utf-8"),[0,0],dz,baked=True).encode("utf-8");baked+=1
                o["position"][2]=0.0
            elif "/osm_objects/" in shape or "/custom_assets/railways/" in shape:
                if path in paths:
                    changes[path]=shift_dae(z.read(path).decode("utf-8"),o["position"],dz).encode("utf-8");local+=1
            else:
                placed.append(o)
        if placed:
            pts=np.array([o["position"] for o in placed]);delta=dz(pts[:,0],pts[:,1])
            for obj,shift in zip(placed,delta):obj["position"][2]=round(obj["position"][2]+float(shift),3)
        diagnostics["world_baked_meshes_regrounded"]=baked
        diagnostics["tile_local_meshes_regrounded"]=local
        diagnostics["placed_objects_regrounded"]=len(placed)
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
        for group in ("signs","traffic_calming","street_furniture","traffic_signals","PlayerDropPoints","parking_stops","barriers","gasStations","tunnels"):
            k=root+"main/MissionGroup/"+group+"/items.level.json"
            if k not in paths:continue
            objs=lines(z.read(k))
            relevant=[o for o in objs if o.get("position")]
            if relevant:
                pts=np.array([o["position"] for o in relevant]);delta=dz(pts[:,0],pts[:,1])
                for obj,shift in zip(relevant,delta):obj["position"][2]=round(obj["position"][2]+float(shift),3)
            changes[k]=records(objs)
        # The canopy sits on the surveyed surface; smoothing moves that surface
        # under every trunk, so every forest placement follows it.
        for k in paths:
            if k.startswith(root+"forest/") and k.endswith(".forest4.json"):
                objs=lines(z.read(k))
                if not objs:continue
                pts=np.array([o["pos"] for o in objs]);delta=dz(pts[:,0],pts[:,1])
                for obj,shift in zip(objs,delta):obj["pos"][2]=round(obj["pos"][2]+float(shift),3)
                changes[k]=records(objs)
        # BeamNG's parked traffic fills these bays, so they follow the ground too.
        sites=root+"city.sites.json"
        if sites in paths:
            data=json.loads(z.read(sites))
            for spot in data.get("parkingSpots",[]):
                spot["pos"][2]=round(spot["pos"][2]+float(dz(spot["pos"][0],spot["pos"][1])),3)
            changes[sites]=encoded(data)
        # One sequence per junction, with UK timings and pedestrian gaps.
        signals=root+"signals.json"
        if signals in paths:
            data,signal_diag=sequence_signals(json.loads(z.read(signals)),roads)
            changes[signals]=encoded(data);diagnostics.update(signal_diag)
        sky=root+"main/MissionGroup/sky_and_sun/items.level.json"
        if sky in paths:
            data=lines(z.read(sky));day_cycle(data);changes[sky]=records(data)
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
                info=json.loads(z.read(k));info["version_string"]="0.4.3";info["message"]=f"Smooth lidar terrain, flush bridge mouths, two-metre road surface, 8 cm kerbs, {sum(counts.values())} street plates on {len(counts)} named streets.";changes[k]=encoded(info)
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
