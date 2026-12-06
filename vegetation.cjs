const fs=require('fs'),path=require('path');
const [base,out,habitats]=process.argv.slice(2);
if(!base||!out) throw Error('Usage: node vegetation.cjs extracted-level output-directory [habitats.geojson]');
const read=p=>fs.readFileSync(path.join(base,p),'utf8');
const write=(p,data)=>{const f=path.join(out,p);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,data)};
const rows=s=>s.trim()?s.trim().split(/\r?\n/).map(JSON.parse):[];
const round=(x,k=3)=>Number(x.toFixed(k));
const gridSize=20;
class Spatial {
 constructor(){this.cells=new Map()}
 key(i,j){return i*10000+j}
 insert(x0,y0,x1,y1,record){for(let i=Math.floor(x0/gridSize);i<=Math.floor(x1/gridSize);i++)for(let j=Math.floor(y0/gridSize);j<=Math.floor(y1/gridSize);j++){const key=this.key(i,j);if(!this.cells.has(key))this.cells.set(key,[]);this.cells.get(key).push(record)}}
 at(x,y){return this.cells.get(this.key(Math.floor(x/gridSize),Math.floor(y/gridSize)))||[]}
}
const rgrid=new Spatial(),bgrid=new Spatial(),tgrid=new Spatial();
function segD(x,y,x1,y1,x2,y2){let dx=x2-x1,dy=y2-y1;let a=Math.max(0,Math.min(1,((x-x1)*dx+(y-y1)*dy)/(dx*dx+dy*dy||1)));return Math.hypot(x-x1-a*dx,y-y1-a*dy)}
const roadsDir='main/MissionGroup/Decal_Roads';
function loadRoads(dir){for(const f of fs.readdirSync(path.join(base,dir),{withFileTypes:true})){const q=dir+'/'+f.name;if(f.isDirectory()){loadRoads(q);continue}for(const r of rows(read(q))){if(r.class!=='DecalRoad'||!(r.drivability>0)||!r.nodes)continue;for(let i=1;i<r.nodes.length;i++){const [x,y,,ww]=r.nodes[i-1],[u,v,,ww2]=r.nodes[i];const half=(ww+ww2)*0.25;const margin=half+2.5;rgrid.insert(Math.min(x,u)-margin,Math.min(y,v)-margin,Math.max(x,u)+margin,Math.max(y,v)+margin,[x,y,u,v,half])}}}}
loadRoads(roadsDir);
const report=JSON.parse(read('mapng_source/export_report.json'));
const features=report.mapData.features;
const bounds=report.terrain.bounds;
const xy=p=>[(p.lng-(bounds.east+bounds.west)/2)*8192/(bounds.east-bounds.west),(p.lat-(bounds.north+bounds.south)/2)*8192/(bounds.north-bounds.south)];
for(const f of features){if((f.type!=='building'&&!f.tags?.building)||f.geometry.length<3||f.tags?.building==='no')continue;const poly=f.geometry.filter(p=>Number.isFinite(p.lng)).map(xy);if(poly.length<3)continue;const px=poly.map(p=>p[0]),py=poly.map(p=>p[1]);const box=[Math.min(...px),Math.min(...py),Math.max(...px),Math.max(...py)];bgrid.insert(box[0]-1,box[1]-1,box[2]+1,box[3]+1,{poly,box})}
function inBuilding(x,y){
 for(const {poly,box} of bgrid.at(x,y)){if(x<box[0]-1||y<box[1]-1||x>box[2]+1||y>box[3]+1)continue;let inside=false;
 for(let i=0,j=poly.length-1;i<poly.length;j=i++){const [a,b]=poly[i],[c,d]=poly[j];if(segD(x,y,a,b,c,d)<.7)return true;if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)inside=!inside}if(inside)return true;}return false;
}
const inRoad=(x,y,m)=>rgrid.at(x,y).some(([a,b,c,d,h])=>segD(x,y,a,b,c,d)<h+m);
const terrain=fs.readFileSync(path.join(base,'art/terrains/terrain.ter'));
function ground(x,y){let a=(4096+x)/4,b=(4096+y)/4,i=Math.min(2046,Math.max(0,Math.floor(a))),j=Math.min(2046,Math.max(0,Math.floor(b))),u=Math.min(1,Math.max(0,a-i)),v=Math.min(1,Math.max(0,b-j));const h=(x,y)=>-1.2+terrain.readUInt16LE(5+2*(y*2048+x))*232/65535;return (1-v)*(h(i,j)*(1-u)+h(i+1,j)*u)+v*(h(i,j+1)*(1-u)+h(i+1,j+1)*u)}
function hash(x,y){let z=(Math.imul(Math.round(x*10),73856093)^Math.imul(Math.round(y*10),19349663))>>>0;z=Math.imul(z^(z>>>16),0x45d9f3b);return ((z^(z>>>16))>>>0)/4294967296}
const forestDir=path.join(base,'forest'),forest=new Map();
let removedRoad=0,removedBuilding=0,addedTrees=0,understory=0,nearMapped=0;
function nearbyTree(x,y){return tgrid.at(x,y).some(p=>Math.hypot(p[0]-x,p[1]-y)<4.5)}
function nearTree(x,y,r){for(let i=Math.floor((x-r)/gridSize);i<=Math.floor((x+r)/gridSize);i++)for(let j=Math.floor((y-r)/gridSize);j<=Math.floor((y+r)/gridSize);j++){for(const [px,py] of tgrid.cells.get(tgrid.key(i,j))||[]){if(Math.hypot(px-x,py-y)<r)return true}}return false}
function inRing(ring,x,y){let ins=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [a,b]=ring[i],[c,d]=ring[j];if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)ins=!ins}return ins}
function addTree(x,y){tgrid.insert(x-4.6,y-4.6,x+4.6,y+4.6,[x,y])}
for(const file of fs.readdirSync(forestDir)){const type=file.replace('.forest4.json','');const wood=!/fern|grass|bush|shrub|rock|stump|clump/i.test(type);
const kept=[];for(const o of rows(read('forest/'+file))){const [x,y]=o.pos;if(inRoad(x,y,wood?.65:.08)){removedRoad++;continue}if(inBuilding(x,y)){removedBuilding++;continue}if(/fern/i.test(type)&&hash(x,y)<.25){understory++;continue}if(wood)addTree(x,y);kept.push(o)}
forest.set(type,kept);}
let addedWoodland=0;
if(habitats){
 const woodland=JSON.parse(fs.readFileSync(habitats,'utf8')).features.filter(f=>f.properties?.HabCodes==='DWOOD'&&f.geometry?.type==='Polygon');
 const types=[...forest.keys()].filter(t=>/oak_forest|beech|oak_large/i.test(t));
 if(!types.length)throw Error('No woodland tree types in the export');
 for(const f of woodland){
  const ring=f.geometry.coordinates[0].map(p=>xy({lng:p[0],lat:p[1]})),xs=ring.map(p=>p[0]),ys=ring.map(p=>p[1]);
  for(let x=Math.ceil((Math.min(...xs)-4)/14)*14;x<=Math.max(...xs)+4;x+=14)for(let y=Math.ceil((Math.min(...ys)-4)/14)*14;y<=Math.max(...ys)+4;y+=14){
   const jx=x+(hash(x,y)-.5)*8,jy=y+(hash(y+53,x-17)-.5)*8;
   if(Math.max(Math.abs(jx),Math.abs(jy))>4085||!inRing(ring,jx,jy))continue;
   if(inRoad(jx,jy,.65)||inBuilding(jx,jy)||nearTree(jx,jy,9))continue;
   const type=forest.has('mapng_tree_tree_oak_forest_a')?'mapng_tree_tree_oak_forest_a':types[Math.floor(hash(jx+3,jy-9)*types.length)];
   const rot=hash(jx,jy)*Math.PI*2,c=round(Math.cos(rot),6),s=round(Math.sin(rot),6),scale=round(.7+.3*hash(jy+37,jx-52),4);
   forest.get(type).push({ctxid:0,pos:[round(jx),round(jy),round(ground(jx,jy))],rotationMatrix:[c,s,0,-s,c,0,0,0,1],scale,type});addTree(jx,jy);addedWoodland++;
  }
 }
}
for(const f of features){if(f.tags?.natural!=='tree'||f.geometry.length!==1)continue;const [x,y]=xy(f.geometry[0]);if(Math.max(Math.abs(x),Math.abs(y))>4085||inBuilding(x,y)||inRoad(x,y,.85))continue;
if(nearbyTree(x,y)){nearMapped++;continue}const h=hash(x,y);const names=(f.tags.species||'')+' '+(f.tags.genus||'');const conifer=/pinus|picea|abies|cedrus/i.test(names)||f.tags.leaf_type==='needleleaved';let type=conifer?'mapng_tree_scots_pine':/fagus/i.test(names)?'mapng_tree_tree_beech_large_b':/quercus/i.test(names)?'mapng_tree_tree_oak_sml_a':h<.45?'mapng_tree_tree_oak_sml_a':h<.78?'mapng_tree_tree_beech_small_c':'mapng_tree_tree_aspen_small_c';if(!forest.has(type))throw Error(type);
const rot=h*Math.PI*2,c=round(Math.cos(rot),6),s=round(Math.sin(rot),6);const scale=round(.72+.32*hash(y+37,x-52),4);
forest.get(type).push({ctxid:0,pos:[round(x),round(y),round(ground(x,y))],rotationMatrix:[c,s,0,-s,c,0,0,0,1],scale,type});addTree(x,y);addedTrees++}
for(const [type,rr] of forest)write('forest/'+type+'.forest4.json',rr.map(x=>JSON.stringify(x)).join('\n')+'\n');
const roads=rows(read(roadsDir+'/The_Hawthorns_2/items.level.json'));
const road=roads.find(r=>r.class==='DecalRoad'&&r.drivability>0);
const i=17,[x,y,z,width]=road.nodes[i],a=road.nodes[i-2],b=road.nodes[i+5];
let dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);dx/=l;dy/=l;
const spawnFile='main/MissionGroup/PlayerDropPoints/items.level.json';
const spawns=rows(read(spawnFile)),sp=spawns.find(r=>r.name==='spawn_default');
sp.position=[round(x-dy*width/4),round(y+dx*width/4),round(z+0.48)];
sp.rotationMatrix=[-dy,dx,0,-dx,-dy,0,0,0,1].map(n=>round(n,7));
sp.radius=1;
write(spawnFile,spawns.map(s=>JSON.stringify(s)).join('\n')+'\n');
console.log({removedRoad,removedBuilding,understory,addedTrees,addedWoodland,nearMapped,spawn:sp.position});
