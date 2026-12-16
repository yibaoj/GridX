import type {GeoFeature,NetworkFilter,Summary} from './types';

export const AUTO_NETWORK:NetworkFilter={mode:'auto'};

export function automaticVoltageFloor(zoom:number) {
  if(zoom<5) return 500;
  if(zoom<7) return 110;
  return 0;
}

export function networkVoltageKey(feature:GeoFeature) {
  const {voltage_kv,current_type}=feature.properties;
  const current=String(current_type).toUpperCase()==='DC'?'DC':'AC';
  return `${Number(voltage_kv)}:${current}`;
}

// Older exports assign the same color to AC and DC at a given voltage.
const dcColors:Record<number,string>={
  35:'#16756c',50:'#ac5224',100:'#3861a6',110:'#a03672',160:'#006f80',
  220:'#ba3c49',320:'#087c67',400:'#7646a8',500:'#1263a2',660:'#008275',
  800:'#873eb5',1100:'#b02960',
};

export function branchColor(feature:GeoFeature,summary:Summary) {
  const {voltage_kv,current_type,style}=feature.properties;
  const color=summary.branch_legend?.find(item=>item.label===style)?.color||'#708880';
  if(String(current_type).toUpperCase()!=='DC')return color;
  const dc=dcColors[Number(voltage_kv)]||'#075985';
  return dc===color.toLowerCase()?'#c43159':dc;
}

export function networkVoltageLevels(features:GeoFeature[],summary:Summary) {
  const levels=new Map<string,{key:string;voltage:number;dc:boolean;color:string}>();
  for(const feature of features) {
    if(feature.properties.feature_kind==='bus'||feature.geometry.type==='Point')continue;
    const voltage=Number(feature.properties.voltage_kv);
    if(!Number.isFinite(voltage)||voltage<=0)continue;
    const key=networkVoltageKey(feature);
    if(!levels.has(key))levels.set(key,{key,voltage,dc:key.endsWith(':DC'),color:branchColor(feature,summary)});
  }
  return [...levels.values()].sort((a,b)=>a.voltage-b.voltage||Number(a.dc)-Number(b.dc));
}

export function visibleNetworkVoltages(levels:ReturnType<typeof networkVoltageLevels>,filter:NetworkFilter,automaticFloor:number) {
  if(filter.mode==='manual')return new Set(filter.voltages);
  return new Set(levels.filter(level=>level.voltage>=automaticFloor).map(level=>level.key));
}

export function filterNetworkFeatures(features:GeoFeature[],voltages:ReadonlySet<string>,busFloor?:number) {
  return features.filter(feature=>{
    if(busFloor!==undefined && feature.properties.feature_kind==='bus'){
      return Number(feature.properties.voltage_kv)>=busFloor;
    }
    return voltages.has(networkVoltageKey(feature));
  });
}
