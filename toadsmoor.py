"""Keep Knapp Lane below the A419 and Golden Valley Line at lower Toadsmoor."""
import math
from uuid import NAMESPACE_URL,uuid5
import numpy as np

def deck(name,points,width,depth,material):
    nodes=[[round(float(x),3),round(float(y),3),round(float(z),3),width,depth,0,0,1] for x,y,z in points]
    return {"class":"MeshRoad","name":name,"persistentId":str(uuid5(NAMESPACE_URL,"bussage/"+name)),
            "__parent":"level_objects","position":nodes[0][:3],"nodes":nodes,"topMaterial":material,
            "sideMaterial":"bsg_bridge_stone","bottomMaterial":"bsg_bridge_stone","breakAngle":1,"widthSubdivisions":1}
def crossing(roads,classes,fine):
    from road_surface import path_samples,sample
    lower=next(nodes for name,nodes,over in roads if name=="Knapp_Lane_3" and over)
    line=np.array(lower);a,b=line[0,:2],line[-1,:2];vec=b-a;axis=vec/np.linalg.norm(vec)
    # Reconstruct the cut from the lower lane's alignment. Oversized four-metre
    # hole cells in the old export reached into the neighbouring upper junction.
    yy,xx=np.mgrid[1280:1332,1560:1617];x=xx*2-4096;y=yy*2-4096
    u=(x-a[0])*axis[0]+(y-a[1])*axis[1];v=(y-a[1])*axis[0]-(x-a[0])*axis[1]
    length=np.linalg.norm(vec)
    zone=(u>=-23)&(u<=length+23)&(abs(v)<25)
    cut=(u>=-4)&(u<=length+4)&(abs(v)<5.3)
    old=classes[yy,xx]
    classes[yy,xx]=np.where(cut,255,np.where(zone&(old==255),1,old))
    lower_profile=path_samples(lower);lx,ly,dx,dy,_=lower_profile
    distance=np.r_[0,np.cumsum(np.hypot(*np.diff(line[:,:2],axis=0).T))]
    lz=np.interp(np.arange(len(lx)),distance,line[:,2])
    floor_points=np.c_[lx,ly,lz+.045]
    objects=[deck("knapp_lane_underpass_floor",floor_points,6.0,.20,"bsg_bridge_asphalt")]
    # Connect the tunnel floor to real terrain on both approaches. The remaining
    # portal meshes provide masonry and the original tunnel's acoustic zones.
    for i,(name,nodes,over) in enumerate(roads):
        if over:continue
        for arr in (nodes,nodes[::-1]):
            start=np.array(arr[0][:2])
            endidx=0 if np.linalg.norm(start-a)<1.5 else -1 if np.linalg.norm(start-b)<1.5 else None
            if endidx is None:continue
            ss=path_samples(arr)
            if ss is None:continue
            px,py=ss[:2];m=min(19,len(px)-1)
            if m<4:continue
            heights=sample(fine,px,py,2)-1.2
            h0=line[endidx,2]+.045;h1=heights[m]+.018
            d=np.arange(m+1);t=d/m
            sign=-1 if endidx==0 else 1
            grade=sign*(line[-1,2]-line[0,2])/length
            g1=np.clip((heights[m]-heights[m-3])/3,-.19,.19)
            z=(2*t**3-3*t*t+1)*h0+(t**3-2*t*t+t)*m*grade+(-2*t**3+3*t*t)*h1+(t**3-t*t)*m*g1
            points=np.c_[px[:m+1],py[:m+1],z]
            objects.append(deck("knapp_lane_approach_"+str(i),points,6,.2,"bsg_bridge_asphalt"))
            # Under the open approach ribbon the ground must never poke through.
            for x0,y0,z0 in points:
                ix,iy=round((x0+4096)/2),round((y0+4096)/2)
                for j in range(iy-2,iy+3):
                    for k in range(ix-2,ix+3):
                        if math.hypot(k*2-4096-x0,j*2-4096-y0)<3.8:
                            fine[j,k]=min(fine[j,k],z0+1.2-.12)
    upper=next(nodes for name,nodes,_ in roads if name=="London_Road_38")
    v=np.array(upper);dist=np.r_[0,np.cumsum(np.hypot(*np.diff(v[:,:2],axis=0).T))]
    q=np.arange(0,dist[-1]+.5,.8);xx,yy,zz=[np.interp(q,dist,v[:,i]) for i in (0,1,2)]
    xy=np.stack((xx,yy),axis=1);closest=np.argmin(np.linalg.norm(xy-((a+b)/2),axis=1));keep=abs(q-q[closest])<27
    points=np.c_[xx[keep],yy[keep],zz[keep]+.035]
    objects.append(deck("a419_knapp_lane_overbridge",points,round(float(v[:,3].mean()+1.0),2),.32,"bsg_bridge_asphalt"))
    return objects
