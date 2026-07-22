export const metricLabels = {
  turnover: '榜单更新率',
  diversity: '流派多样性',
  globalSimilarity: '与全球榜单相似度',
} as const

export type MetricKey = keyof typeof metricLabels

const displayNames = new Intl.DisplayNames(['zh-CN'], { type: 'region' })
const englishNames = new Intl.DisplayNames(['en'], { type: 'region' })

export function marketName(code: string) {
  if (code === 'global') return '全球榜单'
  return displayNames.of(code.toUpperCase()) ?? code.toUpperCase()
}

export function marketEnglishName(code: string) {
  return englishNames.of(code.toUpperCase()) ?? code.toUpperCase()
}

export function shortNumber(value: number) {
  return new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 }).format(value)
}

export function mean(values: Array<number | null | undefined>) {
  const valid = values.filter((value): value is number => typeof value === 'number' && Number.isFinite(value))
  return valid.length ? valid.reduce((sum, value) => sum + value, 0) / valid.length : null
}

export function formatMetric(key: MetricKey, value: number | null | undefined) {
  if (value == null) return '无数据'
  return `${(value * 100).toFixed(1)}%`
}

export const regionColors: Record<string, string> = {
  'North America': '#3468c0', 'Latin America': '#e07a46', Europe: '#527f68',
  'East Asia': '#9a6ab0', 'Southeast Asia': '#d2a13c', Oceania: '#4e9ba6',
  'Middle East & Africa': '#b66161', 'South Asia': '#7d8bb7', Other: '#8a9099',
}

export const marketCoordinates: Record<string, [number, number]> = {
  us:[-99,38],ca:[-107,57],mx:[-102,23],ar:[-64,-34],bo:[-64,-17],br:[-52,-10],cl:[-71,-33],co:[-74,4],cr:[-84,10],do:[-70,19],ec:[-78,-2],gt:[-90,15],hn:[-87,15],ni:[-85,13],pa:[-80,9],pe:[-76,-10],py:[-58,-23],sv:[-89,14],uy:[-56,-33],
  at:[14,47],be:[4,51],bg:[25,43],ch:[8,47],cy:[33,35],cz:[15,50],de:[10,51],dk:[10,56],ee:[26,59],es:[-4,40],fi:[26,64],fr:[2,46],gb:[-3,55],gr:[22,39],hu:[19,47],ie:[-8,53],is:[-19,65],it:[12,42],lt:[24,56],lu:[6,50],lv:[25,57],nl:[5,52],no:[9,62],pl:[19,52],pt:[-8,39],ro:[25,46],ru:[96,61],se:[16,62],sk:[20,49],tr:[35,39],ua:[31,49],
  hk:[114,22],jp:[138,37],kr:[128,36],tw:[121,24],id:[118,-2],my:[102,4],ph:[122,13],sg:[104,1],th:[101,15],vn:[108,16],au:[134,-25],nz:[172,-41],ae:[54,24],eg:[30,27],il:[35,31],ma:[-7,32],sa:[45,24],za:[24,-29],in:[79,22]
}
