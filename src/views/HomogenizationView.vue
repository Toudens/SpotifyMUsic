<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import VChart from 'vue-echarts'
import DateRangeSlider from '@/components/DateRangeSlider.vue'
import { loadHomogenization, loadMetadata } from '@/services/analytics'
import type { HomogenizationMonth, Metadata } from '@/types/analytics'
import { marketName, regionColors } from '@/utils/analytics'

type Layer = 'song' | 'genre' | 'audio'
type SongMode = 'rank20' | 'rank50' | 'rank200' | 'equal20' | 'equal50' | 'equal200'
interface PairDatum { a:string; b:string; song:number|null; genre:number|null; audio:number|null }

const ANALYSIS_START='2020-08', ANALYSIS_END='2022-02'
const layers:Layer[]=['song','genre','audio']
const layerLabels:Record<Layer,string>={song:'歌曲集合',genre:'流派结构',audio:'音频特征'}
const regionLabels:Record<string,string>={'North America':'北美','Latin America':'拉美',Europe:'欧洲','East Asia':'东亚','Southeast Asia':'东南亚',Oceania:'大洋洲','Middle East & Africa':'中东非洲','South Asia':'南亚',Other:'其他'}
const metadata=shallowRef<Metadata|null>(null), trends=shallowRef<HomogenizationMonth[]>([])
const range=ref<[number,number]>([0,0]), layer=ref<Layer>('song'), songMode=ref<SongMode>('rank50'), selectedMarket=ref<string|null>(null)

onMounted(async()=>{
  const [m,t]=await Promise.all([loadMetadata(),loadHomogenization()])
  metadata.value=m;trends.value=t
  range.value=[0,Math.max(0,m.months.filter(month=>month>=ANALYSIS_START&&month<=ANALYSIS_END).length-1)]
})

const analysisMonths=computed(()=>metadata.value?.months.filter(month=>month>=ANALYSIS_START&&month<=ANALYSIS_END)??[])
const selectedMonths=computed(()=>analysisMonths.value.slice(range.value[0],range.value[1]+1))
const startWindow=computed(()=>selectedMonths.value.slice(0,Math.min(3,selectedMonths.value.length)))
const endWindow=computed(()=>selectedMonths.value.slice(Math.max(0,selectedMonths.value.length-3)))
const trendByMonth=computed(()=>new Map(trends.value.map(row=>[row.month,row])))
const stableMarkets=computed(()=>(metadata.value?.markets??[]).filter(market=>analysisMonths.value.every(month=>(trendByMonth.value.get(month)?.pairs??[]).some(row=>row.a===market||row.b===market))))
const songModeIndex=computed(()=>({rank20:0,rank50:1,rank200:2,equal20:3,equal50:4,equal200:5})[songMode.value])

function average(values:Array<number|null|undefined>){const valid=values.filter((value):value is number=>typeof value==='number'&&Number.isFinite(value));return valid.length?valid.reduce((sum,value)=>sum+value,0)/valid.length:null}
function quantile(values:Array<number|null|undefined>,q:number){const sorted=values.filter((value):value is number=>typeof value==='number'&&Number.isFinite(value)).sort((a,b)=>a-b);if(!sorted.length)return null;const position=(sorted.length-1)*q,base=Math.floor(position),rest=position-base;return sorted[base]+((sorted[base+1]??sorted[base])-sorted[base])*rest}

const pairsByMonth=computed(()=>{
  const output=new Map<string,PairDatum[]>()
  for(const month of analysisMonths.value){
    const stable=new Set(stableMarkets.value)
    const pairs:PairDatum[]=(trendByMonth.value.get(month)?.pairs??[]).filter(row=>stable.has(row.a)&&stable.has(row.b)).map(row=>({a:row.a,b:row.b,song:row.songVariants[songModeIndex.value]??null,genre:row.genre,audio:row.audio}))
    output.set(month,pairs)
  }
  return output
})

const trendStats=computed(()=>Object.fromEntries(layers.map(type=>[type,analysisMonths.value.map(month=>{
  const values=(pairsByMonth.value.get(month)??[]).map(row=>row[type])
  return{month,q1:quantile(values,.25),median:quantile(values,.5),q3:quantile(values,.75)}
})])) as Record<Layer,Array<{month:string;q1:number|null;median:number|null;q3:number|null}>>)

const marketAverages=computed(()=>{
  const output=new Map<string,Map<string,number>>()
  for(const month of analysisMonths.value){
    for(const type of layers){
      const buckets=new Map<string,number[]>()
      for(const row of pairsByMonth.value.get(month)??[]){const value=row[type];if(value==null)continue;if(!buckets.has(row.a))buckets.set(row.a,[]);if(!buckets.has(row.b))buckets.set(row.b,[]);buckets.get(row.a)?.push(value);buckets.get(row.b)?.push(value)}
      output.set(`${month}|${type}`,new Map([...buckets].map(([market,values])=>[market,average(values)??0])))
    }
  }
  return output
})

function trendOption(type:Layer){
  const stats=trendStats.value[type],selected=selectedMarket.value?analysisMonths.value.map(month=>marketAverages.value.get(`${month}|${type}`)?.get(selectedMarket.value!)??null):[]
  const all=stats.flatMap(row=>[row.q1,row.q3]).concat(selected).filter((value):value is number=>value!=null),low=Math.min(...all),high=Math.max(...all),pad=Math.max(.005,(high-low)*.12)
  const last=stats.length-1,delta=last>=0&&stats[0]?.median!=null&&stats[last]?.median!=null?(stats[last].median!-stats[0].median!)*100:null
  return{animationDuration:260,tooltip:{trigger:'axis',confine:true,formatter:(params:any[])=>{const index=params[0]?.dataIndex??0,row=stats[index];return`${row.month}<br>市场对中位数 <b>${((row.median??0)*100).toFixed(1)}%</b><br>中间 50%：${((row.q1??0)*100).toFixed(1)}%—${((row.q3??0)*100).toFixed(1)}%${selectedMarket.value&&selected[index]!=null?`<br>${marketName(selectedMarket.value)}：${(selected[index]! *100).toFixed(1)}%`:''}`}},grid:{left:52,right:88,top:12,bottom:type==='audio'?30:10},xAxis:{type:'category',data:analysisMonths.value,axisLabel:{show:type==='audio',fontSize:9,interval:5,color:'#7c8883'},axisTick:{show:false},axisLine:{show:type==='audio',lineStyle:{color:'#ccd5d0'}}},yAxis:{type:'value',min:Math.max(0,low-pad),max:Math.min(1,high+pad),axisLabel:{fontSize:9,color:'#718078',formatter:(value:number)=>`${Math.round(value*100)}%`},axisTick:{show:false},axisLine:{show:false},splitLine:{lineStyle:{color:'#edf1ef'}}},series:[
    {type:'line',data:stats.map(row=>row.q1),stack:`band-${type}`,symbol:'none',lineStyle:{opacity:0},areaStyle:{opacity:0},tooltip:{show:false}},
    {type:'line',data:stats.map(row=>row.q1!=null&&row.q3!=null?row.q3-row.q1:null),stack:`band-${type}`,symbol:'none',lineStyle:{opacity:0},areaStyle:{color:'rgba(46,143,133,.20)'},tooltip:{show:false}},
    {name:'市场对中位数',type:'line',data:stats.map(row=>row.median),symbol:'none',lineStyle:{color:'#236556',width:2.4},itemStyle:{color:'#236556'},endLabel:{show:true,formatter:()=>delta==null?'':`${delta>=0?'+':''}${delta.toFixed(1)} pt`,color:delta!=null&&delta<0?'#a96348':'#236556',fontWeight:600,fontSize:10},labelLayout:{moveOverlap:'shiftY'}},
    ...(selectedMarket.value?[{name:marketName(selectedMarket.value),type:'line',data:selected,symbol:'none',connectNulls:false,lineStyle:{color:'#d5963c',width:2},itemStyle:{color:'#d5963c'},endLabel:{show:true,formatter:()=>marketName(selectedMarket.value!),color:'#9a6d2c',fontSize:9}}]:[])
  ]}
}

const positionRows=computed(()=>{
  const windowValue=(market:string,months:string[])=>quantile(months.map(month=>marketAverages.value.get(`${month}|${layer.value}`)?.get(market)),.5)
  return stableMarkets.value.map(market=>({market,start:windowValue(market,startWindow.value),end:windowValue(market,endWindow.value)})).filter((row):row is {market:string;start:number;end:number}=>row.start!=null&&row.end!=null).map(row=>({...row,change:row.end-row.start,region:metadata.value?.regions[row.market]??'Other'}))
})

const positionOption=computed(()=>{
  const groups=new Map<string,typeof positionRows.value>();for(const row of positionRows.value){if(!groups.has(row.region))groups.set(row.region,[]);groups.get(row.region)?.push(row)}
  const changes=positionRows.value.map(row=>Math.abs(row.change)),bound=Math.max(.01,...changes)*1.14
  return{animationDuration:260,tooltip:{trigger:'item',confine:true,formatter:({data}:{data:any})=>`<b>${marketName(data.market)}</b><br>起点三月中位数 ${(data.value[0]*100).toFixed(1)}%<br>终点三月中位数 ${(data.end*100).toFixed(1)}%<br>变化 ${data.value[1]>=0?'+':''}${(data.value[1]*100).toFixed(1)} pt`},legend:{top:4,left:12,itemWidth:8,itemHeight:8,textStyle:{fontSize:8,color:'#63716b'}},grid:{left:58,right:24,top:44,bottom:42},xAxis:{type:'value',scale:true,name:'起点三月中位数',nameLocation:'middle',nameGap:28,axisLabel:{fontSize:9,formatter:(value:number)=>`${Math.round(value*100)}%`},axisTick:{show:false},axisLine:{lineStyle:{color:'#cbd4cf'}},splitLine:{lineStyle:{color:'#edf1ef'}}},yAxis:{type:'value',min:-bound,max:bound,name:'区间变化',nameLocation:'middle',nameGap:38,axisLabel:{fontSize:9,formatter:(value:number)=>`${value>0?'+':''}${Math.round(value*100)} pt`},axisTick:{show:false},axisLine:{show:false},splitLine:{lineStyle:{color:'#edf1ef'}}},series:[...groups.entries()].map(([region,rows])=>({name:regionLabels[region]??region,type:'scatter',data:rows.map(row=>({value:[row.start,row.change],end:row.end,market:row.market,symbolSize:row.market===selectedMarket.value?13:8,itemStyle:{color:regionColors[region]??regionColors.Other,opacity:row.market===selectedMarket.value?1:.72,borderColor:row.market===selectedMarket.value?'#17251f':'#fff',borderWidth:row.market===selectedMarket.value?2.5:1}})),symbolSize:(value:number[],params:any)=>params.data.symbolSize,markLine:{silent:true,symbol:'none',lineStyle:{color:'#9ca9a3',width:1.2},label:{show:false},data:[{yAxis:0}]}}))}
})

function onPositionClick({data}:any){if(data?.market)selectedMarket.value=selectedMarket.value===data.market?null:data.market}

const regionalRows=computed(()=>layers.map(type=>{
  const split=(months:string[],inside:boolean)=>months.flatMap(month=>(pairsByMonth.value.get(month)??[]).filter(row=>{const same=metadata.value?.regions[row.a]===metadata.value?.regions[row.b];return same===inside}).map(row=>row[type]))
  const withinStart=quantile(split(startWindow.value,true),.5),withinEnd=quantile(split(endWindow.value,true),.5),crossStart=quantile(split(startWindow.value,false),.5),crossEnd=quantile(split(endWindow.value,false),.5)
  return{type,within:withinStart!=null&&withinEnd!=null?withinEnd-withinStart:0,cross:crossStart!=null&&crossEnd!=null?crossEnd-crossStart:0}
}))

const regionalOption=computed(()=>{
  const values=regionalRows.value.flatMap(row=>[row.within,row.cross]),bound=Math.max(.01,...values.map(Math.abs))*1.25
  return{animationDuration:260,tooltip:{trigger:'item',confine:true,valueFormatter:(value:number)=>`${value>=0?'+':''}${(value*100).toFixed(1)} pt`},legend:{top:8,right:12,itemWidth:11,itemHeight:8,textStyle:{fontSize:10,color:'#5f6f68'}},grid:{left:82,right:28,top:46,bottom:40},xAxis:{type:'value',min:-bound,max:bound,name:'相似度变化（百分点）',nameLocation:'middle',nameGap:28,axisLabel:{fontSize:9,formatter:(value:number)=>`${value>0?'+':''}${Math.round(value*100)}`},axisTick:{show:false},axisLine:{lineStyle:{color:'#aebbb5'}},splitLine:{lineStyle:{color:'#edf1ef'}}},yAxis:{type:'category',data:layers.map(type=>layerLabels[type]),axisTick:{show:false},axisLine:{show:false},axisLabel:{fontSize:11,color:'#40534b'}},series:[
    {type:'custom',silent:true,data:regionalRows.value.map((row,index)=>[row.within,row.cross,index]),renderItem:(_params:any,api:any)=>{const left=api.coord([api.value(0),api.value(2)]),right=api.coord([api.value(1),api.value(2)]);return{type:'line',shape:{x1:left[0],y1:left[1],x2:right[0],y2:right[1]},style:{stroke:'#b9c4bf',lineWidth:2}}}},
    {name:'区域内部',type:'scatter',symbol:'circle',symbolSize:13,data:regionalRows.value.map((row,index)=>({value:[row.within,index],itemStyle:{color:'#246656',borderColor:'#fff',borderWidth:1.5}})),markLine:{silent:true,symbol:'none',lineStyle:{color:'#7e8d86',width:1.2},label:{show:false},data:[{xAxis:0}]}},
    {name:'跨区域',type:'scatter',symbol:'diamond',symbolSize:14,data:regionalRows.value.map((row,index)=>({value:[row.cross,index],itemStyle:{color:'#d5963c',borderColor:'#fff',borderWidth:1.5}}))}
  ]}
})
</script>

<template>
  <section class="page">
    <header class="page-header"><div><span class="eyebrow">HOMOGENIZATION / 04</span><h1>同质化趋势</h1></div><DateRangeSlider v-if="metadata" v-model="range" :months="analysisMonths" /></header>
    <div v-if="!metadata" class="state">正在载入同质化指标…</div>
    <div v-else class="homo-layout homo-redesign">
      <section class="panel homo-trends-panel">
        <div class="panel-head"><div><span class="panel-index">A</span><b>三层同质化演变</b></div><div class="controls"><button v-if="selectedMarket" class="selected-market-button" @click="selectedMarket=null">{{ marketName(selectedMarket) }} ×</button><label>榜单口径<select v-model="songMode"><option value="rank20">Top 20 · 排名加权</option><option value="rank50">Top 50 · 排名加权</option><option value="rank200">Top 200 · 排名加权</option><option value="equal20">Top 20 · 等权</option><option value="equal50">Top 50 · 等权</option><option value="equal200">Top 200 · 等权</option></select></label></div></div>
        <div class="homo-trend-row"><b>歌曲集合</b><v-chart :option="trendOption('song')" autoresize /></div>
        <div class="homo-trend-row"><b>流派结构</b><v-chart :option="trendOption('genre')" autoresize /></div>
        <div class="homo-trend-row"><b>音频特征</b><v-chart :option="trendOption('audio')" autoresize /></div>
      </section>
      <section class="panel market-position-panel">
        <div class="panel-head"><div><span class="panel-index">B</span><b>市场趋同位置</b></div><div class="subtabs"><button v-for="type in layers" :key="type" :class="{active:layer===type}" @click="layer=type">{{ layerLabels[type] }}</button></div></div>
        <v-chart class="chart" :option="positionOption" autoresize @click="onPositionClick" />
      </section>
      <section class="panel regional-contrast-panel">
        <div class="panel-head"><div><span class="panel-index">C</span><b>区域化还是全球化</b></div></div>
        <v-chart class="chart" :option="regionalOption" autoresize />
      </section>
    </div>
  </section>
</template>
