import type { CulturalLeadership, DiffusionCohort, HomogenizationMonth, MarketMetric, Metadata, SimilarityRow } from '@/types/analytics'

const BASE = `${import.meta.env.BASE_URL}data/`
const cache = new Map<string, Promise<unknown>>()

function load<T>(file: string): Promise<T> {
  if (!cache.has(file)) {
    cache.set(file, fetch(BASE + file).then(response => {
      if (!response.ok) throw new Error(`${file} 加载失败（${response.status}）`)
      return response.json()
    }))
  }
  return cache.get(file) as Promise<T>
}

export const loadMetadata = () => load<Metadata>('metadata.json')
export const loadMarketMetrics = () => load<MarketMetric[]>('market_month_metrics.json')
export const loadSimilarities = () => load<SimilarityRow[]>('market_similarity_month.json')
export const loadDiffusion = () => load<DiffusionCohort[]>('diffusion.json')
export const loadCulturalLeadership = () => load<CulturalLeadership>('cultural_leadership.json')
export const loadHomogenization = () => load<HomogenizationMonth[]>('homogenization_month.json')
export const loadWorldMap = () => load<object>('world.json')
