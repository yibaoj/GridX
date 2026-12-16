import {expect,it} from 'vitest';
import {AUTO_NETWORK,automaticVoltageFloor,filterNetworkFeatures,networkVoltageLevels,visibleNetworkVoltages} from './networkFilter';
import type {GeoFeature,NetworkFilter} from './types';
import {networkVoltageLabel} from './data';

it('uses exact manual voltages at national zoom and restores the automatic floor',()=>{
  const voltages=[35,110,220,500,800];
  const features=voltages.map((voltage):GeoFeature=>({
    type:'Feature',geometry:{type:'LineString',coordinates:[[100,30],[101,30]]},
    properties:{voltage_kv:voltage},
  }));
  const levels=networkVoltageLevels(features,{count:features.length});
  const display=(filter:NetworkFilter,zoom=4)=>filterNetworkFeatures(features,
    visibleNetworkVoltages(levels,filter,automaticVoltageFloor(zoom))).map(feature=>feature.properties.voltage_kv);

  expect(display({mode:'manual',voltages:['500:AC']})).toEqual([500]);
  expect(display({mode:'manual',voltages:['110:AC','220:AC']})).toEqual([110,220]);
  expect(display({mode:'manual',voltages:levels.map(level=>level.key)})).toEqual(voltages);
  expect(display({mode:'manual',voltages:[]})).toEqual([]);
  expect(display(AUTO_NETWORK)).toEqual([500,800]);
  expect(display(AUTO_NETWORK,5)).toEqual([110,220,500,800]);
  expect(display(AUTO_NETWORK,7)).toEqual(voltages);
});

it('separates AC and DC branches at a shared voltage without creating bus-only entries',()=>{
  const features=['AC','DC'].map((current_type):GeoFeature=>({
    type:'Feature',geometry:{type:'LineString',coordinates:[[100,30],[101,30]]},
    properties:{voltage_kv:800,current_type,style:'800 kV '+current_type},
  }));
  const summary={count:2,branch_legend:[
    {label:'800 kV AC',color:'#abcdef',dash:false},
    {label:'800 kV DC',color:'#abcdef',dash:true},
  ]};
  const levels=networkVoltageLevels(features,summary);
  expect(levels.map(level=>level.key)).toEqual(['800:AC','800:DC']);
  expect(levels[0].color).not.toBe(levels[1].color);
  for(const [index,level] of levels.entries()){
    expect(filterNetworkFeatures(features,new Set([level.key]))).toEqual([features[index]]);
  }
  const bus:GeoFeature={type:'Feature',geometry:{type:'Point',coordinates:[100,30]},
    properties:{feature_kind:'bus',voltage_kv:800,current_type:'AC'}};
  expect(networkVoltageLevels([bus,features[1]],summary)).toEqual([levels[1]]);
  expect(networkVoltageLabel(800,'DC')).toBe('±800 kV');
  expect(networkVoltageLabel(660,'DC')).toBe('±660 kV');
  expect(networkVoltageLabel(800,'AC')).toBe('800 kV');
  expect(filterNetworkFeatures(features,visibleNetworkVoltages(levels,AUTO_NETWORK,500))).toHaveLength(2);
});
