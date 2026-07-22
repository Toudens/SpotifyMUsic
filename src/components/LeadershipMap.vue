<script setup lang="ts">
import { computed, ref } from 'vue'
import { geoNaturalEarth1, geoPath } from 'd3-geo'

interface LeadershipDatum {
  name: string
  code?: string
  score: number
  tracks?: number
  today?: number
  rank?: number
  total?: number
  lift: number
  color: string
  noData?: boolean
}

const props=defineProps<{features:any[];data:LeadershipDatum[];currentDate:string}>()
const width=1000,height=420,scale=ref(1),panX=ref(0),panY=ref(0)
const hover=ref<LeadershipDatum|null>(null),tipX=ref(0),tipY=ref(0)
const dragging=ref(false),moved=ref(false),dragX=ref(0),dragY=ref(0),pressX=ref(0),pressY=ref(0)
const datumByName=computed(()=>new Map(props.data.map(item=>[item.name,item])))
const projected=computed(()=>{
  const features=props.features.map(feature=>feature.type?feature:{...feature,type:'Feature'})
  const collection={type:'FeatureCollection',features} as any
  const projection=geoNaturalEarth1().fitExtent([[24,22],[width-24,height-28]],collection)
  const path=geoPath(projection)
  return features.map(feature=>{
    const datum=datumByName.value.get(feature.properties?.name)??({name:feature.properties?.name??'',score:0,lift:0,color:'#788681',noData:true} as LeadershipDatum)
    return{feature,path:path(feature)??'',datum}
  }).filter(item=>item.path)
})
const transform=computed(()=>`translate(${panX.value} ${panY.value}) scale(${scale.value})`)
function pointerPosition(event:PointerEvent|MouseEvent){const rect=(event.currentTarget as SVGElement).getBoundingClientRect();return{x:(event.clientX-rect.left)*width/rect.width,y:(event.clientY-rect.top)*height/rect.height,px:event.clientX-rect.left,py:event.clientY-rect.top}}
function onMove(event:PointerEvent){const point=pointerPosition(event);tipX.value=point.px;tipY.value=point.py;if(!dragging.value)return;const rect=(event.currentTarget as SVGElement).getBoundingClientRect();const dx=(event.clientX-dragX.value)*width/rect.width,dy=(event.clientY-dragY.value)*height/rect.height;if(Math.hypot(event.clientX-pressX.value,event.clientY-pressY.value)>5)moved.value=true;panX.value+=dx;panY.value+=dy;dragX.value=event.clientX;dragY.value=event.clientY}
function onDown(event:PointerEvent){dragging.value=true;moved.value=false;pressX.value=dragX.value=event.clientX;pressY.value=dragY.value=event.clientY;(event.currentTarget as SVGElement).setPointerCapture(event.pointerId)}
function onUp(event:PointerEvent){dragging.value=false;(event.currentTarget as SVGElement).releasePointerCapture(event.pointerId)}
function onWheel(event:WheelEvent){const point=pointerPosition(event);const next=Math.max(1,Math.min(3.2,scale.value*(event.deltaY<0?1.15:.87)));const ratio=next/scale.value;panX.value=point.x-(point.x-panX.value)*ratio;panY.value=point.y-(point.y-panY.value)*ratio;scale.value=next}
function zoom(factor:number){scale.value=Math.max(1,Math.min(3.2,scale.value*factor))}
function reset(){scale.value=1;panX.value=0;panY.value=0}
</script>

<template>
  <div class="leadership-svg-map">
    <svg :viewBox="`0 0 ${width} ${height}`" role="img" aria-label="各市场文化引导力得分分级地图" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="dragging=false" @wheel.prevent="onWheel">
      <g :transform="transform">
        <g v-for="item in projected" :key="item.datum.name" @mouseenter="hover=item.datum" @mouseleave="hover=null">
          <path :d="item.path" :fill="item.datum.color" class="country-base" />
        </g>
      </g>
    </svg>
    <div class="map-zoom-controls"><button type="button" aria-label="放大地图" @click="zoom(1.2)">＋</button><button type="button" aria-label="缩小地图" @click="zoom(.84)">－</button><button type="button" @click="reset">复位</button></div>
    <div v-if="hover" class="leadership-tooltip" :style="{left:`${Math.min(tipX+12,760)}px`,top:`${Math.max(8,tipY-68)}px`}">
      <b>{{ hover.name }}</b><template v-if="hover.code"><span>排名 {{ hover.rank ? `${hover.rank}/${hover.total}` : '尚无得分' }}</span><span>累计 {{ hover.score.toFixed(2) }} 分</span><span>{{ currentDate }} 新增 {{ (hover.today??0).toFixed(2) }} 分</span></template><span v-else>无区域榜单数据</span>
    </div>
  </div>
</template>

<style scoped>
.leadership-svg-map{position:relative;width:100%;height:100%;overflow:hidden;background:#fff}.leadership-svg-map svg{display:block;width:100%;height:100%;cursor:grab;touch-action:none}.leadership-svg-map svg:active{cursor:grabbing}.country-base{vector-effect:non-scaling-stroke;transition:fill .2s ease;stroke:#f2f6f4;stroke-width:.55}.map-zoom-controls{position:absolute;right:15px;top:12px;display:flex;gap:4px}.map-zoom-controls button{height:27px;min-width:28px;padding:0 7px;border:1px solid #bdcbc5;background:#fff;color:#315d4e;font-size:11px;border-radius:4px}.leadership-tooltip{position:absolute;z-index:5;display:grid;gap:2px;min-width:145px;padding:8px 10px;background:rgba(24,48,40,.94);color:#fff;border-radius:4px;pointer-events:none;font-size:10px;line-height:1.4}.leadership-tooltip b{font-size:11px}.leadership-tooltip span{color:#dce8e3}
@media(prefers-reduced-motion:reduce){.country-base{transition:none}}
</style>
