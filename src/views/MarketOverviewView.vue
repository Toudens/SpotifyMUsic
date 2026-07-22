<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import VChart from 'vue-echarts'
import * as echarts from 'echarts'
import DateRangeSlider from '@/components/DateRangeSlider.vue'
import { loadMarketMetrics, loadMetadata, loadWorldMap } from '@/services/analytics'
import type { MarketMetric, Metadata } from '@/types/analytics'
import { formatMetric, marketEnglishName, marketName, mean, metricLabels, shortNumber, type MetricKey } from '@/utils/analytics'

const metadata = shallowRef<Metadata | null>(null)
const allMetrics = shallowRef<MarketMetric[]>([])
const loading = ref(true)
const error = ref('')
const selectedMarket = ref<string | null>('us')
const metric = ref<MetricKey>('globalSimilarity')
const historyMetric = ref<MetricKey>('turnover')
const rankingExpanded = ref(false)
const topN = ref(50)
const weightMode = ref('rank')
const range = ref<[number, number]>([0, 0])

onMounted(async () => {
  try {
    const [meta, metrics, world] = await Promise.all([loadMetadata(), loadMarketMetrics(), loadWorldMap()])
    metadata.value = meta
    allMetrics.value = metrics
    range.value = [0, meta.months.length - 1]
    echarts.registerMap('world', world as never)
  } catch (reason) { error.value = reason instanceof Error ? reason.message : '数据加载失败' }
  finally { loading.value = false }
})

const activeMonths = computed(() => metadata.value?.months.slice(range.value[0], range.value[1] + 1) ?? [])
const filtered = computed(() => allMetrics.value.filter(row => activeMonths.value.includes(row.month) && row.market !== 'global'))
const analysisRows = computed(() => filtered.value.filter(row => row.days >= 20))
const marketSummary = computed(() => {
  const grouped = new Map<string, MarketMetric[]>()
  analysisRows.value.forEach(row => grouped.set(row.market, [...(grouped.get(row.market) ?? []), row]))
  return [...grouped].map(([market, rows]) => ({
    market, turnover: mean(rows.map(d => d.turnover)), diversity: mean(rows.map(d => d.diversity)),
    globalSimilarity: mean(rows.map(d => d.globalSimilarities?.[`${weightMode.value}${topN.value}`] ?? d.globalSimilarity)),
    records: rows.reduce((sum, d) => sum + d.records, 0), tracks: Math.round(mean(rows.map(d => d.tracks)) ?? 0),
  }))
})
const byMarket = computed(() => new Map(marketSummary.value.map(row => [row.market, row])))
function metricValue(row: MarketMetric, key: MetricKey) {
  return key === 'globalSimilarity' ? (row.globalSimilarities?.[`${weightMode.value}${topN.value}`] ?? row.globalSimilarity) : row[key]
}

const mapOption = computed(() => {
  const values = marketSummary.value.map(row => row[metric.value]).filter((v): v is number => v != null)
  const sorted=[...values].sort((a,b)=>a-b); const at=(q:number)=>sorted[Math.min(sorted.length-1,Math.round((sorted.length-1)*q))]??0
  const min = at(.05); const rawMax=at(.95); const max=rawMax<=min?min+.01:rawMax
  return {
    animationDuration: 250, animationDurationUpdate: 220,
    tooltip: {
      trigger: 'item', confine: true, backgroundColor: '#16231f', borderWidth: 0, padding: 0,
      formatter: ({ data }: { data?: { code: string } }) => {
        if (!data?.code) return '<div class="map-empty-tip">暂无有效榜单数据</div>'
        const row = byMarket.value.get(data.code)
        if (!row) return ''
        return `<div class="map-tooltip"><header><b>${marketName(data.code)}</b><span>${activeMonths.value[0]} — ${activeMonths.value[activeMonths.value.length - 1]}</span></header><p>${shortNumber(row.records)} 条记录 · 月均 ${shortNumber(row.tracks)} 首歌曲</p><div class="tooltip-grid"><div><small>榜单更新率</small><strong>${formatMetric('turnover', row.turnover)}</strong></div><div><small>流派多样性</small><strong>${formatMetric('diversity', row.diversity)}</strong></div><div><small>全球相似度</small><strong>${formatMetric('globalSimilarity', row.globalSimilarity)}</strong></div></div></div>`
      },
    },
    visualMap: { min, max, orient: 'horizontal', left: 24, bottom: 14, itemWidth: 8, itemHeight: 110, text: ['高', '低'], textGap: 7, precision:2, formatter:(value:number)=>`${Math.round(value*100)}%`, textStyle: { color: '#66736d', fontSize: 10 }, inRange: { color: ['#b8cec2', '#789d8b', '#244f42'] }, calculable: false },
    series: [{ type: 'map', map: 'world', roam: true, scaleLimit:{min:1,max:8}, selectedMode: 'single', selectedMap: selectedMarket.value ? { [marketEnglishName(selectedMarket.value)]: true } : {},
      itemStyle: { areaColor: '#edf0ee', borderColor: '#fff', borderWidth: .7 }, emphasis: { label: { show: false }, itemStyle: { areaColor: '#c4d6cc' } }, select: { label: { show: false }, itemStyle: { areaColor: '#101512', borderColor: '#fff', borderWidth: .7 } },
      data: marketSummary.value.map(row => ({ name: marketEnglishName(row.market), value: row[metric.value], code: row.market })) }],
  }
})

function onMapClick(params: any) { selectedMarket.value = params.data?.code ?? null }

const historyOption = computed(() => {
  if (!selectedMarket.value || !metadata.value) return {}
  const rows = allMetrics.value.filter(row => row.market === selectedMarket.value && row.days >= 20)
  if (historyMetric.value === 'diversity') {
    const selectedRows = rows.filter(row => activeMonths.value.includes(row.month))
    const values = metadata.value.genres.map((name, index) => ({
      name,
      value: selectedRows.reduce((sum, row) => sum + (row.genres[index] ?? 0), 0),
    })).filter(item => item.value > 0)
    const total = values.reduce((sum, item) => sum + item.value, 0)
    return {
      animation:false,
      color:['#245b4b','#4f8b75','#83aa91','#d4a34a','#c96f58','#7b78a7','#4e8d9a','#a6aaa7'],
      tooltip:{trigger:'item',formatter:({name,value,percent}:{name:string;value:number;percent:number})=>`${name}<br>排名权重 ${value.toLocaleString()} · ${percent.toFixed(1)}%`},
      legend:{type:'scroll',orient:'vertical',right:10,top:'middle',itemWidth:9,itemHeight:9,textStyle:{fontSize:10},formatter:(name:string)=>{const item=values.find(row=>row.name===name);return `${name}  ${total&&item?((item.value/total)*100).toFixed(1):'0.0'}%`}},
      series:[{type:'pie',radius:['39%','70%'],center:['34%','54%'],avoidLabelOverlap:true,minAngle:2,itemStyle:{borderColor:'#fbfcfa',borderWidth:2},label:{show:false},emphasis:{label:{show:true,fontSize:11,fontWeight:500,formatter:'{b}\n{d}%'}},data:values}],
    }
  }
  const region = metadata.value.regions[selectedMarket.value]
  const marketSet = metadata.value.markets.filter(m => metadata.value?.regions[m] === region)
  const marketValues = metadata.value.months.map(month => { const row=rows.find(d => d.month === month); return row ? metricValue(row,historyMetric.value) : null })
  const regionValues = metadata.value.months.map(month => mean(allMetrics.value.filter(d => d.month === month && d.days >= 20 && marketSet.includes(d.market)).map(d => metricValue(d,historyMetric.value))))
  const globalValues = metadata.value.months.map(month => mean(allMetrics.value.filter(d => d.month === month && d.days >= 20 && d.market !== 'global').map(d => metricValue(d,historyMetric.value))))
  return lineOption(metadata.value.months, [
    { name: marketName(selectedMarket.value), data: marketValues, color: '#244f42', width: 2.5 },
    { name: region ?? '地区平均', data: regionValues, color: '#d89b43', width: 1.5 },
    { name: '全球平均', data: globalValues, color: '#9aa39f', width: 1, dash: 'dashed' },
  ], '%')
})

function lineOption(x: string[], series: Array<{ name: string; data: Array<number | null>; color: string; width: number; dash?: string }>, unit: string) {
  return { animation:false, tooltip: { trigger: 'axis', valueFormatter: (v: number) => unit === '%' ? `${(v*100).toFixed(1)}%` : `${v.toFixed(0)}天` }, legend: { top: 0, right: 4, itemWidth: 12, textStyle: { fontSize: 10 } }, grid: { left: 42, right: 12, top: 35, bottom: 27 }, xAxis: { type: 'category', data: x, axisLabel: { fontSize: 9, interval: 11 }, axisLine: { lineStyle: { color: '#cdd4d0' } } }, yAxis: { type: 'value', scale:true, axisLabel: { fontSize: 9, formatter: (v: number) => unit === '%' ? `${Math.round(v*100)}%` : v }, splitLine: { lineStyle: { color: '#edf0ee' } } }, dataZoom: [{ type: 'inside', startValue: x[range.value[0]], endValue: x[range.value[1]] }], series: series.map(s => ({ type: 'line', name: s.name, data: s.data, symbol: 'none', connectNulls: false, lineStyle: { color: s.color, width: s.width, type: s.dash }, itemStyle: { color: s.color } })) }
}

const rankingOption = computed(() => {
  const key = historyMetric.value
  const sorted = [...marketSummary.value].filter(d => d[key] != null).sort((a, b) => (b[key] ?? 0) - (a[key] ?? 0))
  const formatValue = (value:number) => `${(value*100).toFixed(1)}%`
  const topRows = sorted.slice(0,8)
  const bottomRows = sorted.slice(-5)
  const compact: Array<(typeof sorted)[number] | null> = [...topRows]
  const selected = selectedMarket.value ? sorted.find(row=>row.market===selectedMarket.value) : undefined
  const selectedOutsideEnds = selected && !topRows.some(row=>row.market===selected.market) && !bottomRows.some(row=>row.market===selected.market)
  if(selectedOutsideEnds) compact.push(null, selected, null)
  compact.push(...bottomRows)
  const rows: Array<{row:(typeof sorted)[number] | null;rank:number | null}> = (rankingExpanded.value?sorted:compact).map(row=>({row,rank:row?sorted.findIndex(item=>item.market===row.market)+1:null}))
  const baseBarWidth=rankingExpanded.value?4:10
  const selectedBarWidth=rankingExpanded.value?5:12
  return {
    animationDuration: 0, animationDurationUpdate: 260,
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (items:any[]) => { const item=items?.[0]?.data; return item ? `<b>${item.rank}. ${marketName(item.market)}</b><br>${metricLabels[key]}：${formatValue(item.value)}<br>${metadata.value?.regions[item.market]??'—'}` : '' } },
    grid: rankingExpanded.value ? { left: 104, right: 54, top: 6, bottom: 6 } : { left: 116, right: 50, top: 8, bottom: 8 },
    xAxis: { type: 'value', show: false },
    yAxis: { type: 'category', inverse: true, data: rows.map(({row})=>row?marketName(row.market):'⋮'), axisLabel: {show:true,fontSize:rankingExpanded.value?8:10,color:(_value:string,index:number)=>rows[index]?.row?.market===selectedMarket.value?'#165f56':'#6f7b76'}, axisTick: { show: false }, axisLine: { show: false } },
    series: [
      {type:'bar',barWidth:baseBarWidth,data:rows.map(({row,rank})=>row?({market:row.market,rank,value:row[key],itemStyle:{color:'#c2cbc7',borderRadius:[0,2,2,0]},label:{show:row.market!==selectedMarket.value,position:'right',color:'#5f6b66',fontSize:rankingExpanded.value?8:9,formatter:({value}:{value:number})=>formatValue(value)}}):null)},
      {type:'bar',barWidth:selectedBarWidth,barGap:'-100%',z:3,silent:true,data:rows.map(({row,rank})=>row?.market===selectedMarket.value?({market:row.market,rank,value:row[key],itemStyle:{color:'#165f56',borderRadius:[0,2,2,0]},label:{show:true,position:'right',color:'#124e47',fontSize:rankingExpanded.value?8:9,formatter:({value}:{value:number})=>formatValue(value)}}):null)},
    ],
  }
})
</script>

<template>
  <section class="page" @click.self="selectedMarket = null">
    <header class="page-header">
      <div><span class="eyebrow">GLOBAL MARKET ECOLOGY / 01</span><h1>全球市场生态</h1></div>
    </header>
    <div v-if="loading" class="state">正在载入全量聚合数据…</div><div v-else-if="error" class="state error">{{ error }}</div>
    <div v-else class="market-layout">
      <section class="panel map-panel">
        <div class="panel-head"><div><span class="panel-index">A</span><b>全球市场分布</b></div><div class="controls">
          <label>指标<select v-model="metric"><option v-for="(label, key) in metricLabels" :key="key" :value="key">{{ label }}</option></select></label>
          <label :title="metric==='globalSimilarity'?'切换集合相似度口径':'该指标不使用歌曲集合 Top N'">Top N<select v-model.number="topN" :disabled="metric!=='globalSimilarity'"><option :value="20">20</option><option :value="50">50</option><option :value="200">200</option></select></label>
          <DateRangeSlider v-if="metadata" v-model="range" :months="metadata.months" />
        </div></div>
        <v-chart class="chart map-chart" :option="mapOption" autoresize @click="onMapClick" />
        <footer class="map-source"><div><span>DATA SOURCE</span><b>{{ metadata?.dataset }}</b></div><div class="source-stat"><b>{{ marketSummary.length }}</b><span>有效市场</span><b>{{ shortNumber(filtered.reduce((s,d)=>s+d.records,0)) }}</b><span>榜单记录</span><b>{{ shortNumber(metadata?.featureTracks ?? 0) }}</b><span>特征歌曲</span></div></footer>
      </section>
      <section v-if="!rankingExpanded" class="panel history-panel"><div class="panel-head"><div><span class="panel-index">B</span><b>{{ historyMetric==='diversity'?'区间流派构成':'历史比较' }}</b></div></div><div class="history-switch" aria-label="历史比较指标"><button v-for="(label,key) in metricLabels" :key="key" :class="{active:historyMetric===key}" @click="historyMetric=key">{{ {turnover:'更新率',diversity:'流派构成',globalSimilarity:'全球相似'}[key] }}</button></div><v-chart v-if="selectedMarket" class="chart" :option="historyOption" autoresize /><div v-else class="empty">请在地图中点击一个市场查看历史比较</div></section>
      <section class="panel ranking-panel" :class="{expanded:rankingExpanded}"><div class="panel-head"><div><span class="panel-index">C</span><b>横向比较</b></div><button class="rank-all-button" :class="{active:rankingExpanded}" @click="rankingExpanded=!rankingExpanded">{{ rankingExpanded?'收起':'全部' }}</button></div><v-chart class="chart" :option="rankingOption" autoresize /></section>
    </div>
  </section>
</template>
