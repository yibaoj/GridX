import type {GeoFeature} from './types';

const ac='#d1495b';
const dc='#2464b4';
export const busStyles={
  junction:{label:'连接母线',color:'#596267',shape:'circle'},
  station_ac:{label:'交流站点母线',color:ac,shape:'circle'},
  station_dc:{label:'直流站点母线',color:dc,shape:'diamond'},
  equivalent_ac:{label:'交流等值母线',color:ac,shape:'circle'},
  equivalent_dc:{label:'直流等值母线',color:dc,shape:'diamond'},
  virtual_ac:{label:'虚拟交流母线',color:ac,shape:'ring'},
} as const;
export type BusKind=keyof typeof busStyles;

export function busKind(feature:GeoFeature):BusKind {
  const {uid,node_type,current_type}=feature.properties;
  if(String(uid).startsWith('uhv:bus:hub:'))return 'virtual_ac';
  if(Object.hasOwn(busStyles,node_type))return node_type;
  return String(current_type).toUpperCase()==='DC'?'station_dc':'station_ac';
}

export function busSize(feature:GeoFeature,zoom:number) {
  const kind=busKind(feature);
  if(kind==='junction')return zoom<6?2:4;
  if(kind.startsWith('equivalent')||kind==='virtual_ac'||String(feature.properties.uid).startsWith('uhv:'))return 9;
  return zoom<5?4:zoom<7?6:8;
}

export function busOffset(feature:GeoFeature):[number,number] {
  return feature.properties.__busOffset??[0,0];
}

// Group only visible points. Keep the geographic geometry and source records intact.
export function layoutBuses(features:GeoFeature[]) {
  const groups=new Map<string,GeoFeature[]>();
  const kinds=new Set<BusKind>();
  for(const feature of features){
    if(feature.geometry.type!=='Point')continue;
    kinds.add(busKind(feature));
    const [x,y]=feature.geometry.coordinates;
    const key=`${x},${y}`;
    const group=groups.get(key);
    if(group)group.push(feature);
    else groups.set(key,[feature]);
  }
  const shifted=new Map<GeoFeature,GeoFeature>();
  for(const group of groups.values()){
    if(group.length<2)continue;
    const radius=Math.max(8,group.length*1.8);
    group.sort((a,b)=>String(a.properties.uid).localeCompare(String(b.properties.uid)));
    group.forEach((feature,index)=>{
      const angle=index*2*Math.PI/group.length;
      const offset=[radius*Math.cos(angle),-radius*Math.sin(angle)];
      shifted.set(feature,{...feature,properties:{...feature.properties,__busOffset:offset}});
    });
  }
  return {features:shifted.size?features.map(f=>shifted.get(f)??f):features,kinds:[...kinds].sort()};
}

function makeIcon(kind:BusKind) {
  const {shape,color}=busStyles[kind];
  const symbol=shape==='diamond'?'<path d="M12 1 23 12 12 23 1 12Z"/>':'<circle cx="12" cy="12" r="10"/>';
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" fill="${shape==='ring'?'none':color}" stroke="${shape==='ring'?color:'white'}" stroke-width="${shape==='ring'?3:1}">${symbol}</svg>`;
  return {url:'data:image/svg+xml,'+encodeURIComponent(svg),width:24,height:24};
}
export const busIcons=Object.fromEntries((Object.keys(busStyles) as BusKind[]).map(kind=>[kind,makeIcon(kind)]));
