export interface Metadata {
  dataset: string
  generatedAt: string
  months: string[]
  genres: string[]
  regions: Record<string, string>
  markets: string[]
  coverageThresholds: Record<string, number>
  quality: Record<string, number>
  featureTracks: number
  sourceFiles: number
  marketRanges: Record<string, [string, string]>
  monthCoverage?: Record<string, number>
}

export interface MarketMetric {
  market: string
  month: string
  records: number
  tracks: number
  days: number
  streams: number
  turnover: number | null
  diversity: number | null
  globalSimilarity: number | null
  globalSimilarities?: Record<string, number | null>
  genres: number[]
  audio: number[]
  gaps: number
}

export type SimilarityRow = [month: string, marketA: string, marketB: string, jaccard: number, spearman: number | null, common: number, jaccards?: number[], spearmans?: Array<number | null>, commons?: number[]]

export interface DiffusionMarket {
  market: string
  delay: number
  delayP75?: number
  delayP90?: number
  arrivals?: Array<[day: number, count: number]>
  retention: number
  retentionQ1?: number
  retentionQ3?: number
  tracks: number
  ratio: number
}

export interface DiffusionCohort {
  early: string
  candidate?: number
  excludedNonLeading?: number
  cohort: number
  medianCoverage: number
  destinations: DiffusionMarket[]
  chains: Array<{ source: string; target: string; tracks: number; ratio: number }>
  paths?: Array<{ stages?: string[][]; regions: string[]; days?: number[]; daysP75?: number[]; tracks: number; ratio: number }>
  waves?: number[][]
  groups?: Record<string, Omit<DiffusionCohort, 'early' | 'groups'>>
}

export type LeadershipEvent = [day: string, market: string, score: number, tracks: number, localScore: number, localTracks: number]

export interface CulturalLeadership {
  method: 'fractional-first-appearance'
  events: LeadershipEvent[]
}

export interface RegionPair {
  a: string
  b: string
  song: number
  songVariants?: number[]
  genre: number
  audio: number
  pairs: number
}

export interface HomogenizationMonth {
  month: string
  song: number | null
  songVariants?: Array<number | null>
  genre: number | null
  audio: number | null
  markets: number
  completeMarkets?: number
  regions: RegionPair[]
  pairs?: Array<{a:string;b:string;songVariants:number[];genre:number;audio:number}>
}
