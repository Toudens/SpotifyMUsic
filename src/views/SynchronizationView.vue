<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import VChart from 'vue-echarts'
import * as echarts from 'echarts'
import DateRangeSlider from '@/components/DateRangeSlider.vue'
import { loadMetadata, loadSimilarities, loadWorldMap } from '@/services/analytics'
import type { Metadata, SimilarityRow } from '@/types/analytics'
import { marketEnglishName, marketName, mean } from '@/utils/analytics'

const metadata = shallowRef<Metadata | null>(null)
const rows = shallowRef<SimilarityRow[]>([])
const loading = ref(true)
const baseMarket = ref('us')
const selectedPair = ref<[string, string] | null>(null)
const analysisMode = ref<'cluster' | 'reference'>('cluster')
const metric = ref<'jaccard' | 'spearman'>('jaccard')
const clusters = ref(4)
const topN = ref(200)
const range = ref<[number, number]>([0, 0])
const heatChart = ref<any>(null)
const heatGeometry = ref({ size: 240, left: 42, top: 8 })
const ANALYSIS_START='2020-08'
const ANALYSIS_END='2022-02'

onMounted(async () => {
  const [meta, data, world] = await Promise.all([loadMetadata(), loadSimilarities(), loadWorldMap()])
  const months=meta.months.filter(month=>month>=ANALYSIS_START&&month<=ANALYSIS_END)
  metadata.value = meta; rows.value = data; range.value = [0, months.length - 1]
  echarts.registerMap('world-sync', world as never); loading.value = false
})
const analysisMonths = computed(() => metadata.value?.months.filter(month=>month>=ANALYSIS_START&&month<=ANALYSIS_END) ?? [])
const selectedMonths = computed(() => analysisMonths.value.slice(range.value[0],range.value[1]+1))
const selectedRangeLabel = computed(() => selectedMonths.value.length?`${selectedMonths.value[0]}—${selectedMonths.value[selectedMonths.value.length-1]}`:'')
const rowsByMonth = computed(() => { const map=new Map<string,SimilarityRow[]>(); rows.value.forEach(row=>map.set(row[0],[...(map.get(row[0])??[]),row])); return map })
const stableMarkets = computed(() => (metadata.value?.markets??[]).filter(market=>analysisMonths.value.every(month=>(rowsByMonth.value.get(month)??[]).some(row=>row[1]===market||row[2]===market))))
const similarityIndex = computed(() => { const map=new Map<string,SimilarityRow>(); rows.value.forEach(row=>map.set(`${row[0]}|${row[1]<row[2]?row[1]:row[2]}|${row[1]<row[2]?row[2]:row[1]}`,row)); return map })
function findPair(a:string,b:string,month:string){return similarityIndex.value.get(`${month}|${a<b?a:b}|${a<b?b:a}`)}
const modeIndex = computed(() => 3 + ({20:0,50:1,200:2} as Record<number,number>)[topN.value])
function pairValue(row: SimilarityRow) { return metric.value === 'jaccard' ? (row[6]?.[modeIndex.value] ?? row[3]) : (row[7]?.[modeIndex.value] ?? row[4]) }
function pairCommon(row: SimilarityRow) { return row[8]?.[modeIndex.value] ?? row[5] }
function valueFor(row: SimilarityRow, key: 'jaccard' | 'spearman') { return key === 'jaccard' ? (row[6]?.[modeIndex.value] ?? row[3]) : (row[7]?.[modeIndex.value] ?? row[4]) }
const endMonth = computed(() => selectedMonths.value[selectedMonths.value.length-1]??'')
function extent(values: Array<number | null | undefined>, low = .05, high = .95) {
  const sorted = values.filter((value): value is number => value != null && Number.isFinite(value)).sort((a,b)=>a-b)
  if (!sorted.length) return [0, 1] as const
  const at = (q:number) => sorted[Math.min(sorted.length - 1, Math.round((sorted.length - 1) * q))]
  const min = at(low), max = at(high)
  return [min, max <= min ? min + .01 : max] as const
}
function aggregatePair(a:string,b:string) {
  if(a===b)return{value:1,common:200,jaccard:1,spearman:1,coverage:1}
  const found=selectedMonths.value.map(month=>findPair(a,b,month)).filter((row):row is SimilarityRow=>row!=null)
  const jaccards=found.map(row=>valueFor(row,'jaccard')).filter((value):value is number=>value!=null)
  const spearmans=found.map(row=>valueFor(row,'spearman')).filter((value):value is number=>value!=null)
  const values=metric.value==='jaccard'?jaccards:spearmans
  if(!values.length)return null
  return{value:mean(values),common:Math.round(mean(found.map(pairCommon))??0),jaccard:mean(jaccards),spearman:mean(spearmans),coverage:found.length/Math.max(1,selectedMonths.value.length)}
}
function related(market:string){return aggregatePair(baseMarket.value,market)}
const clusterPalette=['#286456','#d89636','#557eae','#b86658','#8069a2','#6f8d4e','#b07891','#438e96']
const clusterResult=computed(()=>{
  const markets=stableMarkets.value
  const pairSimilarities=new Map<string,number>()
  const observed:number[]=[]
  for(let i=0;i<markets.length;i++)for(let j=i+1;j<markets.length;j++){
    const value=aggregatePair(markets[i],markets[j])?.value
    if(value!=null){const similarity=metric.value==='jaccard'?value:(value+1)/2;pairSimilarities.set(`${markets[i]}|${markets[j]}`,similarity);observed.push(similarity)}
  }
  const sorted=[...observed].sort((a,b)=>a-b)
  const fallback=sorted.length?sorted[Math.floor(sorted.length*.25)]:0
  const similarity=(a:string,b:string)=>a===b?1:(pairSimilarities.get(a<b?`${a}|${b}`:`${b}|${a}`)??fallback)
  const profiles=markets.map(market=>markets.map(peer=>similarity(market,peer)))
  for(let column=0;column<markets.length;column++){
    const average=profiles.reduce((sum,row)=>sum+row[column],0)/Math.max(1,profiles.length)
    const deviation=Math.sqrt(profiles.reduce((sum,row)=>sum+(row[column]-average)**2,0)/Math.max(1,profiles.length))||1
    profiles.forEach(row=>{row[column]=(row[column]-average)/deviation})
  }
  const profileDistance=(left:number,right:number)=>profiles[left].reduce((sum,value,index)=>sum+(value-profiles[right][index])**2,0)
  const target=Math.max(2,Math.min(clusters.value,markets.length))
  let medoids=[markets.reduce((best,_,candidate)=>markets.reduce((sum,__,other)=>sum+profileDistance(candidate,other),0)<markets.reduce((sum,__,other)=>sum+profileDistance(best,other),0)?candidate:best,0)]
  while(medoids.length<target){
    let next=-1,bestDistance=-Infinity
    profiles.forEach((_,candidate)=>{if(medoids.includes(candidate))return;const nearest=Math.min(...medoids.map(medoid=>profileDistance(candidate,medoid)));if(nearest>bestDistance){bestDistance=nearest;next=candidate}})
    medoids.push(next)
  }
  let memberships:number[]=[]
  for(let iteration=0;iteration<30;iteration++){
    memberships=profiles.map((_,market)=>medoids.reduce((best,medoid,index)=>profileDistance(market,medoid)<profileDistance(market,medoids[best])?index:best,0))
    const nextMedoids=medoids.map((medoid,cluster)=>{
      const members=markets.map((_,index)=>index).filter(index=>memberships[index]===cluster)
      return members.reduce((best,candidate)=>members.reduce((sum,other)=>sum+profileDistance(candidate,other),0)<members.reduce((sum,other)=>sum+profileDistance(best,other),0)?candidate:best,medoid)
    })
    if(nextMedoids.every((medoid,index)=>medoid===medoids[index]))break
    medoids=nextMedoids
  }
  memberships=profiles.map((_,market)=>medoids.reduce((best,medoid,index)=>profileDistance(market,medoid)<profileDistance(market,medoids[best])?index:best,0))
  let groups=medoids.map((_,cluster)=>markets.filter((__,index)=>memberships[index]===cluster).sort())
  groups=groups.sort((a,b)=>a[0].localeCompare(b[0]))
  const assignment=new Map<string,number>()
  groups.forEach((group,index)=>group.forEach(code=>assignment.set(code,index+1)))
  const cohesion=groups.map(group=>{
    if(group.length<2)return 1
    let total=0,count=0
    for(let i=0;i<group.length;i++)for(let j=i+1;j<group.length;j++){total+=similarity(group[i],group[j]);count++}
    return count?total/count:1
  })
  return{groups,assignment,cohesion}
})
const mapOption = computed(() => {
  if(analysisMode.value==='cluster'){
    const result=clusterResult.value
    const pieces=result.groups.map((group,index)=>({value:index+1,color:clusterPalette[index%clusterPalette.length],label:`第 ${index+1} 类 · ${group.length} 个市场`}))
    return{animationDuration:250,animationDurationUpdate:200,tooltip:{trigger:'item',confine:true,formatter:({data}:{data?:{code:string;value:number}})=>{
      if(!data?.code||data.value==null)return data?.code?`<b>${marketName(data.code)}</b><br>不在 65 个持续覆盖市场中`:'暂无市场数据'
      const index=data.value-1,members=result.groups[index]??[]
      return `<b>${marketName(data.code)}</b><br>第 ${data.value} 类 · ${members.length} 个市场<br>类内平均相似度：${((result.cohesion[index]??0)*100).toFixed(1)}%<br>同类市场：${members.slice(0,6).map(marketName).join('、')}${members.length>6?'…':''}`
    }},visualMap:{type:'piecewise',pieces,left:24,bottom:10,orient:'horizontal',itemWidth:11,itemHeight:8,itemGap:8,textStyle:{fontSize:9,color:'#66736d'}},series:[{type:'map',map:'world-sync',roam:true,scaleLimit:{min:1,max:8},selectedMode:false,itemStyle:{areaColor:'#c8d0cc',borderColor:'#fff'},emphasis:{label:{show:false},itemStyle:{borderColor:'#263d34',borderWidth:1}},data:metadata.value?.markets.map(code=>({name:marketEnglishName(code),code,value:result.assignment.get(code),itemStyle:result.assignment.has(code)?undefined:{areaColor:'#c8d0cc'}}))}]}
  }
  const values = stableMarkets.value.filter(code=>code!==baseMarket.value).map(code=>related(code)?.value).filter((value):value is number=>value!=null)
  const [scaleMin, scaleMax] = extent(values, .05, .95)
  const sourceColors=metric.value==='jaccard'?['#e4ece7','#bdd1c7','#8eb29f','#5e8d78','#214f40']:['#b85f52','#e0a18c','#eee4da','#9dbdaf','#315f4f']
  const colorBins=3
  const colors=Array.from({length:colorBins},(_,index)=>sourceColors[Math.round(index*(sourceColors.length-1)/Math.max(1,colorBins-1))])
  const legendDigits=(scaleMax-scaleMin)*100<3?1:0
  const domainMin=metric.value==='spearman'?-1:0
  const pieces=colors.map((color,index)=>{const low=scaleMin+(scaleMax-scaleMin)*index/colors.length;const high=scaleMin+(scaleMax-scaleMin)*(index+1)/colors.length;const first=index===0,last=index===colors.length-1;return{min:first?domainMin:low,max:last?1:high,color,label:first?`≤ ${(high*100).toFixed(legendDigits)}%`:last?`≥ ${(low*100).toFixed(legendDigits)}%`:`${(low*100).toFixed(legendDigits)}–${(high*100).toFixed(legendDigits)}%`}})
  return {
  animationDuration: 250, animationDurationUpdate: 200,
  tooltip: { trigger: 'item', confine: true, formatter: ({ data }: { data?: { code: string; value: number; common: number; jaccard: number; spearman: number | null } }) => data ? `<b>${marketName(data.code)}</b><br>基准：${marketName(baseMarket.value)}<br>歌曲集合：${data.jaccard == null ? '样本不足' : `${(data.jaccard*100).toFixed(1)}%`}<br>排名相关：${data.spearman == null ? '共同歌曲不足 5 首' : data.spearman.toFixed(2)}<br>共同歌曲：${data.common ?? 0}<br>${data.code===baseMarket.value?'当前基准市场':'点击设为基准市场'}` : '该市场本月无有效样本' },
  visualMap: { type:'piecewise', pieces, left: 24, bottom: 10, orient: 'horizontal', itemWidth: 11, itemHeight: 8, itemGap:5, outOfRange:{color:'#c8d0cc'}, textStyle: { fontSize: 9, color: '#66736d' } },
  series: [{ type: 'map', map: 'world-sync', roam: true, scaleLimit:{min:1,max:8}, selectedMode:false, itemStyle: { areaColor: '#d8dfdc', borderColor: '#fff' }, emphasis: { label: { show: false }, itemStyle:{areaColor:'#789b8c'} }, data: metadata.value?.markets.map(code => { const found = related(code); return { name: marketEnglishName(code), code, value: code===baseMarket.value?undefined:found?.value, common: found?.common, jaccard: found?.jaccard, spearman: found?.spearman, itemStyle:code===baseMarket.value?{areaColor:'#101512',borderColor:'#fff',borderWidth:.8}:found?.value==null?{areaColor:'#c8d0cc',borderColor:'#fff'}:undefined } }) }],
}})
function onMapClick(params: any) {
  if(analysisMode.value==='cluster')return
  const code=params.data?.code as string|undefined
  if(!code||code===baseMarket.value||!stableMarkets.value.includes(code))return
  baseMarket.value=code
}
function onBaseMarketChange(){ selectedPair.value=null }
function onMetricChange(){ if(metric.value==='spearman'&&topN.value<200)topN.value=200 }

const heatMarkets = computed(() => analysisMode.value==='cluster' ? clusterResult.value.groups.flat() : stableMarkets.value)
const heatOption = computed(() => {
  const list = heatMarkets.value; const data: Array<[number,number,number,number,string,string]> = []
  list.forEach((code, i) => data.push([i,i,1,200,code,code]))
  for(let a=0;a<list.length;a++)for(let b=a+1;b<list.length;b++){const aggregate=aggregatePair(list[a],list[b]);if(aggregate?.value!=null)data.push([a,b,aggregate.value,aggregate.common,list[a],list[b]],[b,a,aggregate.value,aggregate.common,list[b],list[a]])}
  const [scaleMin,scaleMax]=extent(data.filter(d=>d[0]!==d[1]).map(d=>d[2]),.05,.95)
  const labelInterval=list.length>45?2:list.length>30?1:0
  return { animation:false, tooltip: { confine:true, formatter: ({ data: d }: { data: [number,number,number,number,string,string] }) => `${marketName(d[4])} × ${marketName(d[5])}<br>${metric.value==='jaccard'?'集合相似度':'排名相关性'}：${(d[2]*100).toFixed(1)}%<br>共同歌曲：${d[3]}` }, grid: { show:true, backgroundColor:'#e3e8e5', borderColor:'#f8faf9', left: heatGeometry.value.left, top: heatGeometry.value.top, width: heatGeometry.value.size, height: heatGeometry.value.size }, xAxis: { type:'category', data:list.map(c=>c.toUpperCase()), axisLabel:{fontSize:7,interval:labelInterval,rotate:90}, splitArea:{show:false} }, yAxis:{type:'category',data:list.map(c=>c.toUpperCase()),axisLabel:{fontSize:7,interval:labelInterval},splitArea:{show:false}}, visualMap:{dimension:2,min:scaleMin,max:scaleMax,show:true,orient:'vertical',right:3,top:'center',itemWidth:8,itemHeight:76,precision:2,text:['高','低'],formatter:(value:number)=>`${Math.round(value*100)}%`,textStyle:{fontSize:8,color:'#66736d'},inRange:{color:metric.value==='jaccard'?['#dfe8e3','#a8c4b6','#61927e','#1d493b']:['#b85f52','#f0dfd3','#c8dcd2','#315f4f']}}, dataZoom:[{type:'inside',xAxisIndex:0},{type:'inside',yAxisIndex:0}], series:[{type:'heatmap',data,progressive:0,encode:{x:0,y:1,value:2,tooltip:[2,3]},itemStyle:{borderColor:'#f9faf8',borderWidth:.45},emphasis:{itemStyle:{borderColor:'#d89b43',borderWidth:2}}}] }
})
function syncHeatGeometry(){
  const chart=heatChart.value?.chart
  if(!chart)return
  const width=chart.getWidth(),height=chart.getHeight()
  const availableWidth=Math.max(120,width-42-52),availableHeight=Math.max(120,height-8-46)
  const targetSize=Math.max(120,heatMarkets.value.length*24)
  const size=Math.floor(Math.min(availableWidth,availableHeight,targetSize))
  const left=Math.floor(42+Math.max(0,(availableWidth-size)/2)),top=Math.floor(8+Math.max(0,(availableHeight-size)/2))
  const current=heatGeometry.value
  if(current.size!==size||current.left!==left||current.top!==top)heatGeometry.value={size,left,top}
}
function onHeatClick(params: any) { if(params.data && params.data[4]!==params.data[5]) selectedPair.value=[params.data[4],params.data[5]] }

const pairTrendOptions=computed(()=>{
  if(!metadata.value||!selectedPair.value)return[]
  const months=selectedMonths.value
  const jaccard=months.map(month=>{const row=findPair(selectedPair.value![0],selectedPair.value![1],month);return row?valueFor(row,'jaccard'):null})
  const spearman=months.map(month=>{const row=findPair(selectedPair.value![0],selectedPair.value![1],month);return row?valueFor(row,'spearman'):null})
  const [jLow,jHigh]=extent(jaccard,0,1),[sLow,sHigh]=extent(spearman,0,1)
  const jPad=Math.max(.02,(jHigh-jLow)*.12),sPad=Math.max(.08,(sHigh-sLow)*.12)
  const tickInterval=Math.max(0,Math.ceil(months.length/6)-1)
  return[{animation:false,tooltip:{trigger:'axis',confine:true,formatter:(params:any[])=>`<b>${params[0]?.axisValue??''}</b><br>${params.filter(item=>item.data!=null).map(item=>`${item.marker}${item.seriesName}：${(Number(item.data)*100).toFixed(1)}%`).join('<br>')}`},legend:{top:4,right:12,itemWidth:16,textStyle:{fontSize:9}},grid:{left:43,right:43,top:38,bottom:27},xAxis:{type:'category',data:months,axisLabel:{fontSize:8,interval:tickInterval},axisLine:{lineStyle:{color:'#cdd4d0'}}},yAxis:[{type:'value',min:Math.max(0,jLow-jPad),max:Math.min(1,jHigh+jPad),axisLabel:{fontSize:8,color:'#64736c',formatter:(v:number)=>`${Math.round(v*100)}%`},splitLine:{lineStyle:{color:'#edf0ee'}}},{type:'value',min:Math.max(-1,sLow-sPad),max:Math.min(1,sHigh+sPad),axisLabel:{fontSize:8,color:'#8d7147',formatter:(v:number)=>`${Math.round(v*100)}%`},splitLine:{show:false}}],series:[{type:'line',name:'集合 Jaccard',data:jaccard,yAxisIndex:0,showSymbol:false,connectNulls:false,lineStyle:{width:2,color:'#244f42',type:'solid'},itemStyle:{color:'#244f42'}},{type:'line',name:'排名 Spearman',data:spearman,yAxisIndex:1,showSymbol:false,connectNulls:false,lineStyle:{width:2,color:'#d89b43',type:'solid'},itemStyle:{color:'#d89b43'}}]}]
})
function relatedAt(a:string,b:string,month:string){ const row=findPair(a,b,month); return row?pairValue(row):null }
const analysis = computed(() => {
  const months=selectedMonths.value
  if(selectedPair.value){
    const vals=months.map(m=>relatedAt(selectedPair.value![0],selectedPair.value![1],m)).filter((v):v is number=>v!=null)
    const current=findPair(selectedPair.value[0],selectedPair.value[1],endMonth.value)
    const change=vals.length>1?vals[vals.length-1]-vals[0]:null
    const direction=change==null?'缺少可比端点':change>=0?`上升 ${(change*100).toFixed(1)} 分`:`下降 ${(Math.abs(change)*100).toFixed(1)} 分`
    return `${marketName(selectedPair.value[0])}与${marketName(selectedPair.value[1])}窗口平均同步度 ${((mean(vals)??0)*100).toFixed(1)}%，端点相比${direction}；最新共同歌曲 ${current?pairCommon(current):0} 首。${vals.length<6?'有效月份较少，结论需谨慎。':'点击其他单元格可比较不同市场对。'}`
  }
  const relations=stableMarkets.value.filter(code=>code!==baseMarket.value).map(code=>({code,found:related(code)})).filter(item=>item.found?.value!=null).sort((a,b)=>(b.found?.value??-Infinity)-(a.found?.value??-Infinity))
  const strongest=relations[0],weakest=relations[relations.length-1]
  return `以${marketName(baseMarket.value)}为基准，${endMonth.value} 最同步的是${strongest?marketName(strongest.code):'—'}（${strongest?.found?.value!=null?(strongest.found.value*100).toFixed(1):'—'}%），差异最大的是${weakest?marketName(weakest.code):'—'}。${metric.value==='spearman'?'Spearman 趋势在样本不足月份断开。':'颜色分组用于发现区域集群。'}共同歌曲少于 10 首时不计算排名相关性。`
})
</script>

<template><section class="page"><header class="page-header"><div><span class="eyebrow">MARKET SYNCHRONIZATION / 02</span><h1>市场同步关系</h1></div><DateRangeSlider v-if="metadata" v-model="range" :months="analysisMonths" /></header>
  <div v-if="loading" class="state">正在载入市场对聚合数据…</div><div v-else class="sync-layout">
    <section class="panel sync-map"><div class="panel-head"><div><span class="panel-index">A</span><b>{{ analysisMode==='cluster' ? '市场聚类地图' : '市场相似度地图' }}</b></div><div class="controls"><label>分析<select v-model="analysisMode"><option value="cluster">市场聚类</option><option value="reference">基准相似度</option></select></label><label v-if="analysisMode==='cluster'">聚类数<select v-model.number="clusters"><option v-for="count in [3,4,5,6]" :key="count" :value="count">{{ count }} 类</option></select></label><label v-else>基准<select v-model="baseMarket" @change="onBaseMarketChange"><option v-for="code in stableMarkets" :key="code" :value="code">{{ marketName(code) }}</option></select></label><label>相似度<select v-model="metric" @change="onMetricChange"><option value="jaccard">歌曲集合 Jaccard</option><option value="spearman">排名 Spearman</option></select></label><label>Top N<select v-model.number="topN"><option :value="20">20</option><option :value="50">50</option><option :value="200">200</option></select></label></div></div><v-chart class="chart" :option="mapOption" autoresize @click="onMapClick" /></section>
    <section class="panel heat-panel"><div class="panel-head"><div><span class="panel-index">B</span><b>市场同步热力图</b></div></div><v-chart ref="heatChart" class="chart" :option="heatOption" autoresize @finished="syncHeatGeometry" @click="onHeatClick" /></section>
    <section class="panel trend-panel"><div class="panel-head"><div><span class="panel-index">C</span><b>市场对变化趋势</b></div></div><template v-if="selectedPair"><div class="pair-trends"><v-chart v-for="(option,index) in pairTrendOptions" :key="index" :option="option" autoresize /></div><div class="analysis-copy"><span>READING</span>{{ analysis }}</div></template><div v-else class="empty sync-empty">点击热力图中的非对角单元格，查看对应两国的 Jaccard 与 Spearman 对比曲线</div></section>
  </div></section></template>
