<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import VChart from 'vue-echarts'
import LeadershipMap from '@/components/LeadershipMap.vue'
import { loadCulturalLeadership, loadDiffusion, loadMetadata, loadWorldMap } from '@/services/analytics'
import type { CulturalLeadership, DiffusionCohort, Metadata } from '@/types/analytics'
import { marketEnglishName, marketName, regionColors } from '@/utils/analytics'

const metadata=shallowRef<Metadata|null>(null), cohorts=shallowRef<DiffusionCohort[]>([]), leadership=shallowRef<CulturalLeadership|null>(null), worldFeatures=shallowRef<any[]>([])
const early=ref('us'), range=ref<[number,number]>([0,0]), day=ref(0), playing=ref(false), speed=ref(1)
const leadershipMode=ref<'local'|'net'|'total'>('total')
const leadershipModeLabels={local:'独占',net:'净引导力',total:'总引导力'} as const
let frame=0, previous=0
onMounted(async()=>{ const [m,d,l,w]=await Promise.all([loadMetadata(),loadDiffusion(),loadCulturalLeadership(),loadWorldMap()]); metadata.value=m; cohorts.value=d.sort((a,b)=>b.cohort-a.cohort); leadership.value=l; worldFeatures.value=(w as {features?:any[]}).features??[]; early.value=cohorts.value.find(c=>c.early==='us')?.early??cohorts.value[0]?.early??''; const start=m.months.indexOf('2021-09'),end=m.months.indexOf('2022-02');range.value=[start,end];day.value=Math.max(0,Math.round((monthStart(m.months[end+1])-monthStart(m.months[start]))/DAY)-1) })
onBeforeUnmount(()=>cancelAnimationFrame(frame))
watch(range,()=>{day.value=maxDay.value;playing.value=false;cancelAnimationFrame(frame)},{deep:true})
const DAY=86_400_000
const utc=(value:string)=>new Date(`${value}T00:00:00Z`).getTime()
const monthStart=(month:string)=>utc(`${month}-01`)
const rangeStart=computed(()=>metadata.value?monthStart(metadata.value.months[range.value[0]]):0)
const rangeEnd=computed(()=>{if(!metadata.value)return 0;const value=new Date(monthStart(metadata.value.months[range.value[1]]));value.setUTCMonth(value.getUTCMonth()+1);return value.getTime()})
const maxDay=computed(()=>Math.max(0,Math.round((rangeEnd.value-rangeStart.value)/DAY)-1))
const currentTime=computed(()=>rangeStart.value+Math.min(day.value,maxDay.value)*DAY)
const isoDay=(value:number)=>new Date(value).toISOString().slice(0,10)
const currentDate=computed(()=>isoDay(currentTime.value))
function tick(now:number){ if(!playing.value)return; if(now-previous>260/speed.value){ day.value=day.value>=maxDay.value?0:Math.min(maxDay.value,day.value+1); previous=now } frame=requestAnimationFrame(tick) }
function play(){if(playing.value)return;if(day.value>=maxDay.value)day.value=0;playing.value=true;previous=performance.now();frame=requestAnimationFrame(tick)}
function pause(){playing.value=false;cancelAnimationFrame(frame)}
const rangeEvents=computed(()=>(leadership.value?.events??[]).filter(([date])=>{const value=utc(date);return value>=rangeStart.value&&value<rangeEnd.value}))
function aggregateLeadership(until:number){
  const rows=new Map<string,{score:number;tracks:number;today:number;localScore:number;localTracks:number}>()
  for(const [date,market,score,tracks,localScore=0,localTracks=0] of rangeEvents.value){const time=utc(date);if(time>until)continue;const row=rows.get(market)??{score:0,tracks:0,today:0,localScore:0,localTracks:0};row.score+=score;row.tracks+=tracks;row.localScore+=localScore;row.localTracks+=localTracks;if(time===until)row.today+=score;rows.set(market,row)}
  return rows
}
const leadershipNow=computed(()=>aggregateLeadership(currentTime.value))
const leadershipFinal=computed(()=>aggregateLeadership(rangeEnd.value-1))
const maxLeadership=computed(()=>Math.max(1,...[...leadershipFinal.value.values()].map(row=>row.score)))
const marketLeadership=computed(()=>(metadata.value?.markets??[]).map(market=>{const row=leadershipNow.value.get(market)??{score:0,tracks:0,today:0,localScore:0,localTracks:0};return{market,...row,spreadScore:Math.max(0,row.score-row.localScore),spreadTracks:Math.max(0,row.tracks-row.localTracks)}}))
const rankedLeadership=computed(()=>[...marketLeadership.value].filter(row=>row.score>0).sort((a,b)=>b.score-a.score))
const leadershipRanks=computed(()=>new Map(rankedLeadership.value.map((row,index)=>[row.market,index+1])))
function rankColor(rank:number,total:number){const t=total<=1?1:1-(rank-1)/(total-1),low=[178,207,196],high=[17,76,60];const rgb=low.map((value,index)=>Math.round(value+(high[index]-value)*t));return `rgb(${rgb.join(',')})`}
function scoreColor(value:number,min:number,max:number){const t=max<=min?1:(value-min)/(max-min),low=[151,192,176],high=[17,76,60];const rgb=low.map((channel,index)=>Math.round(channel+(high[index]-channel)*t));return `rgb(${rgb.join(',')})`}
const mapLeadershipData=computed(()=>{const rows=new Map(marketLeadership.value.map(row=>[marketEnglishName(row.market),row]));const total=rankedLeadership.value.length;return worldFeatures.value.map(feature=>feature.properties?.name??'').filter(Boolean).map(name=>{const row=rows.get(name);if(!row)return{name,score:0,lift:0,color:'#87948f',noData:true};const rank=leadershipRanks.value.get(row.market)??0;return{name,code:row.market,score:row.score,tracks:row.tracks,today:row.today,rank,total,lift:5+Math.sqrt(row.score/maxLeadership.value)*55,color:rank?rankColor(rank,total):'#b8cec5'}})})
const leadershipTop10Option=computed(()=>{
  const mode=leadershipMode.value
  const scoreOf=(row:typeof marketLeadership.value[number])=>mode==='local'?row.localScore:mode==='net'?row.spreadScore:row.score
  const ranked=[...marketLeadership.value].filter(row=>scoreOf(row)>0).sort((a,b)=>scoreOf(b)-scoreOf(a))
  const rows=ranked.slice(0,10),total=ranked.length
  const scores=rows.map(scoreOf),min=Math.min(...scores),max=Math.max(...scores)
  const datum=(row:typeof rows[number],index:number,value:number)=>({name:marketName(row.market),value:Number(value.toFixed(2)),rank:index+1,displayScore:scoreOf(row),totalScore:row.score,localScore:row.localScore,spreadScore:row.spreadScore,localTracks:row.localTracks,spreadTracks:row.spreadTracks})
  const label=(row:typeof rows[number])=>({show:true,position:'right',formatter:()=>scoreOf(row).toFixed(1),fontSize:9,color:'#405149'})
  const series=mode==='total'?[{id:'local-only',name:'本地独占',type:'bar',stack:'leadership',barWidth:'56%',itemStyle:{color:'#aeb7b3'},data:rows.map((row,index)=>({...datum(row,index,row.localScore),itemStyle:{color:'#aeb7b3',borderRadius:row.spreadScore?0:[0,3,3,0]},label:{...label(row),show:row.spreadScore===0}}))},{id:'cross-market',name:'跨市场外溢',type:'bar',stack:'leadership',barWidth:'56%',itemStyle:{color:'#2d7a64'},data:rows.map((row,index)=>({...datum(row,index,row.spreadScore),itemStyle:{color:scoreColor(row.score,min,max),borderRadius:[0,3,3,0]},label:{...label(row),show:row.spreadScore>0}}))}]:[{id:mode,name:leadershipModeLabels[mode],type:'bar',barWidth:'56%',itemStyle:{color:mode==='local'?'#aeb7b3':'#2d7a64'},data:rows.map((row,index)=>({...datum(row,index,scoreOf(row)),itemStyle:{color:mode==='local'?'#aeb7b3':scoreColor(scoreOf(row),min,max),borderRadius:[0,3,3,0]},label:label(row)}))}]
  return{animationDuration:0,animationDurationUpdate:240,tooltip:{trigger:'axis',axisPointer:{type:'shadow'},confine:true,formatter:(items:any[])=>{const data=items.find(item=>item.data)?.data;if(!data)return'';const localShare=data.totalScore?data.localScore/data.totalScore*100:0;return`${data.name}<br><b>${leadershipModeLabels[mode]} ${data.displayScore.toFixed(1)} 分</b> · 当前排名 ${data.rank}/${total}<br><span style="color:#8f9995">本地独占</span> ${data.localScore.toFixed(1)} 分 · ${data.localTracks} 首（${localShare.toFixed(1)}%）<br><span style="color:#1b6a55">跨市场外溢</span> ${data.spreadScore.toFixed(1)} 分 · ${data.spreadTracks} 首<br>总引导力 ${data.totalScore.toFixed(1)} 分`}},legend:{show:mode==='total',top:2,right:8,itemWidth:10,itemHeight:7,textStyle:{fontSize:9,color:'#64736c'}},grid:{left:76,right:52,top:mode==='total'?35:18,bottom:35},xAxis:{type:'value',name:'得分',nameLocation:'middle',nameGap:25,nameTextStyle:{fontSize:10,color:'#6a7771'},axisLabel:{fontSize:9,color:'#78847e'},axisLine:{lineStyle:{color:'#cbd4cf'}},axisTick:{show:false},splitLine:{lineStyle:{color:'#edf1ee'}}},yAxis:{type:'category',inverse:true,data:rows.map(row=>marketName(row.market)),axisLabel:{fontSize:10,color:'#46564f',width:62,overflow:'truncate'},axisLine:{show:false},axisTick:{show:false}},series}
})
const todayGain=computed(()=>marketLeadership.value.reduce((sum,row)=>sum+row.today,0))
const totalScore=computed(()=>marketLeadership.value.reduce((sum,row)=>sum+row.score,0))
const cohort=computed(()=>cohorts.value.find(item=>item.early===early.value))
const diffusionRegions=['North America','Latin America','Europe','East Asia','Southeast Asia','Oceania','Middle East & Africa','South Asia']
const regionLabels:Record<string,string>={'North America':'北美','Latin America':'拉美',Europe:'欧洲','East Asia':'东亚','Southeast Asia':'东南亚',Oceania:'大洋洲','Middle East & Africa':'中东非','South Asia':'南亚'}
const delayScatterOption=computed(()=>{const destinations=(cohort.value?.destinations??[]).filter(item=>item.market!==early.value);const grouped=new Map(diffusionRegions.map(region=>[region,[] as any[]]));for(const item of destinations){const region=metadata.value?.regions[item.market]??'Other';if(!grouped.has(region))grouped.set(region,[]);grouped.get(region)?.push({name:marketName(item.market),value:[item.delay,Number((item.ratio*100).toFixed(1)),item.tracks],delayP75:item.delayP75,delayP90:item.delayP90,region})}return{animationDuration:0,tooltip:{trigger:'item',confine:true,formatter:({data}:{data:any})=>`${data.name} · ${regionLabels[data.region]??data.region}<br>中位延迟 <b>${data.value[0]} 天</b><br>P75 ${data.delayP75??'—'} 天 · P90 ${data.delayP90??'—'} 天<br>覆盖 ${data.value[1]}% · ${data.value[2]} 首`},legend:{top:3,left:12,itemWidth:8,itemHeight:8,textStyle:{fontSize:8,color:'#607068'}},grid:{left:56,right:24,top:48,bottom:42},xAxis:{type:'value',name:'中位延迟（天）',nameLocation:'middle',nameGap:28,nameTextStyle:{fontSize:9,color:'#6a7771'},axisLabel:{fontSize:9,color:'#78847e'},axisLine:{lineStyle:{color:'#cbd4cf'}},axisTick:{show:false},splitLine:{lineStyle:{color:'#edf1ee'}}},yAxis:{type:'value',name:'覆盖比例',axisLabel:{formatter:'{value}%',fontSize:9,color:'#78847e'},nameTextStyle:{fontSize:9,color:'#6a7771'},axisLine:{show:false},axisTick:{show:false},splitLine:{lineStyle:{color:'#edf1ee'}}},series:[...grouped.entries()].filter(([,rows])=>rows.length).map(([region,rows])=>({name:regionLabels[region]??region,type:'scatter',data:rows,symbolSize:(value:number[])=>Math.max(6,Math.min(22,4+Math.sqrt(value[2])*2.2)),itemStyle:{color:regionColors[region]??regionColors.Other,opacity:.78},emphasis:{focus:'series'}}))} })
const delayBins=[{label:'0日',min:0,max:0},{label:'1–3日',min:1,max:3},{label:'4–7日',min:4,max:7},{label:'8–14日',min:8,max:14},{label:'15–30日',min:15,max:30},{label:'31–60日',min:31,max:60},{label:'61–90日',min:61,max:90},{label:'91–180日',min:91,max:180}]
const arrivalWaveOption=computed(()=>{const values=diffusionRegions.map(()=>delayBins.map(()=>0));for(const row of cohort.value?.waves??[]){const day=row[0];const bin=delayBins.findIndex(item=>day>=item.min&&day<=item.max);if(bin<0)continue;diffusionRegions.forEach((_,index)=>{values[index][bin]+=row[index+1]??0})}return{animationDuration:0,tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},legend:{top:3,left:12,itemWidth:9,itemHeight:7,textStyle:{fontSize:8,color:'#607068'}},grid:{left:48,right:20,top:48,bottom:38},xAxis:{type:'category',data:delayBins.map(item=>item.label),axisTick:{show:false},axisLine:{lineStyle:{color:'#cbd4cf'}},axisLabel:{fontSize:9,color:'#78847e'}},yAxis:{type:'value',name:'到达记录',nameTextStyle:{fontSize:9,color:'#6a7771'},axisLabel:{fontSize:9,color:'#78847e'},axisLine:{show:false},axisTick:{show:false},splitLine:{lineStyle:{color:'#edf1ee'}}},series:diffusionRegions.map((region,index)=>({name:regionLabels[region]??region,type:'bar',stack:'arrivals',barMaxWidth:36,data:values[index],itemStyle:{color:regionColors[region]??regionColors.Other}}))} })
</script>

<template><section class="page"><header class="page-header"><div><span class="eyebrow">CULTURAL LEADERSHIP / 03</span><h1>文化引导与传播</h1></div></header>
  <div v-if="!metadata" class="state">正在构建歌曲群体视图…</div><div v-else class="diffusion-layout">
    <section class="panel diffusion-map"><div class="panel-head"><div><span class="panel-index">A</span><b>市场文化引导力</b></div><div class="controls"><strong class="relative-day">{{ currentDate }} · 新增 {{ todayGain.toFixed(1) }} 分 · 累计 {{ totalScore.toFixed(0) }} 分</strong><button class="play-button" :disabled="playing" @click="play">播放</button><button class="pause-button" :disabled="!playing" @click="pause">暂停</button><label>速度<select v-model.number="speed"><option :value=".5">0.5×</option><option :value="1">1×</option><option :value="2">2×</option></select></label><label>分析市场<select v-model="early"><option v-for="item in cohorts" :key="item.early" :value="item.early">{{ marketName(item.early) }}</option></select></label></div></div>
      <div class="leadership-split">
        <div class="leadership-map-pane"><LeadershipMap :features="worldFeatures" :data="mapLeadershipData" :current-date="currentDate" /><div class="leadership-legend"><span>无数据</span><i class="no-data"></i><span>低排名</span><i class="rank-scale"></i><span>高排名</span></div></div>
        <div class="leadership-ranking-pane"><div class="leadership-ranking-head"><b>文化引导力 Top 10</b><div class="leadership-mode-tabs"><button v-for="(label,key) in leadershipModeLabels" :key="key" :class="{active:leadershipMode===key}" @click="leadershipMode=key">{{ label }}</button></div></div><v-chart class="leadership-ranking-chart" :option="leadershipTop10Option" :update-options="{notMerge:true}" autoresize /></div>
      </div>
      <div class="day-control"><span>{{ metadata.months[range[0]] }}</span><input v-model.number="day" type="range" min="0" :max="maxDay" aria-label="当前统计日期"><span>{{ metadata.months[range[1]] }}</span></div>
    </section>
    <section class="panel chain-panel"><div class="panel-head"><div><span class="panel-index">B</span><b>市场首现延迟与覆盖</b></div></div><v-chart class="chart" :option="delayScatterOption" autoresize /></section>
    <section class="panel retention-panel"><div class="panel-head"><div><span class="panel-index">C</span><b>地区到达波次</b></div></div><v-chart class="chart" :option="arrivalWaveOption" autoresize /></section>
  </div></section></template>
