import {busIcons,busStyles,type BusKind} from './networkBus';
import type {NetworkFilter} from './types';
import {AUTO_NETWORK,networkVoltageLevels} from './networkFilter';
import {networkVoltageLabel} from './data';
import TermHelp from './TermHelp';

type VoltageLevels=ReturnType<typeof networkVoltageLevels>;
const commonVoltages=new Set([110,220,330,500,660,750,800,1000,1100]);

interface NetworkControls {
  voltages:string[];
  filter:NetworkFilter;
  onChange:(filter:NetworkFilter)=>void;
}

export function NetworkActions({voltages,filter,onChange,label}:NetworkControls & {label:string}) {
  const manual=filter.mode==='manual';
  return <div className="voltage-actions" role="group" aria-label={label}>
    <button type="button" aria-pressed={!manual} onClick={()=>onChange(AUTO_NETWORK)}>自动</button>
    <button type="button" disabled={!voltages.length}
      aria-pressed={manual && voltages.length>0 && filter.voltages.length===voltages.length}
      onClick={()=>onChange({mode:'manual',voltages})}>全选</button>
    <button type="button" aria-pressed={manual && filter.voltages.length===0}
      onClick={()=>onChange({mode:'manual',voltages:[]})}>清空</button>
  </div>;
}

export default function NetworkLegend({kinds,levels,voltages,filter,visible,minimum,onChange}:NetworkControls & {
  kinds:BusKind[];
  levels:VoltageLevels;
  visible:ReadonlySet<string>;
  minimum:number;
}) {
  const common=levels.filter(level=>commonVoltages.has(level.voltage));
  const other=levels.filter(level=>!commonVoltages.has(level.voltage));
  const toggle=(voltage:string)=>{
    const next=new Set(visible);
    if(next.has(voltage)) next.delete(voltage);
    else next.add(voltage);
    onChange({mode:'manual',voltages:[...next]});
  };
  const rows=(items:VoltageLevels)=>items.map(({key,voltage,color,dc})=>{
    const label=networkVoltageLabel(voltage,dc?'DC':'AC');
    const description=`${label} ${dc?'直流':'交流'}`;
    return <div className="voltage-row" key={key}>
      <button type="button" className="voltage-name" title={description} aria-label={`仅显示 ${description}`}
        aria-pressed={filter.mode==='manual' && visible.size===1 && visible.has(key)}
        onClick={()=>onChange({mode:'manual',voltages:[key]})}>
        <i className="voltage-swatch" style={{backgroundColor:color}} aria-hidden="true"/>
        <span>{label}</span>
      </button>
      <label className="voltage-check"><input type="checkbox" aria-label={`包含 ${description}`}
        checked={visible.has(key)} onChange={()=>toggle(key)}/></label>
    </div>;
  });
  return <>
    <div className="legend-actions-row">
      <NetworkActions voltages={voltages} filter={filter} onChange={onChange} label="图例电压筛选"/>
      <TermHelp term="autoVoltage" label="电压筛选"/>
    </div>
    {kinds.length>0&&<div className="bus-legend">{kinds.map(kind=>
      <span key={kind}><img src={busIcons[kind].url} width={kind==='junction'?6:10} alt=""/>{busStyles[kind].label}</span>
    )}</div>}
    <div className="voltage-levels">{rows(common)}</div>
    {other.length>0 && <details className="more-voltages">
      <summary>更多电压（{other.length}）</summary>
      <div className="voltage-levels">{rows(other)}</div>
    </details>}
    {filter.mode==='auto' && <small className="voltage-status" role="status">
      {minimum ? `自动 · 当前 ≥ ${minimum} kV` : '自动 · 全部电压'}
    </small>}
  </>;
}
