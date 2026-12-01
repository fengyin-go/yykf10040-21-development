import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  imageIds: number[] = [],
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, image_ids: imageIds }),
  })
  return await response.json()
}

export type NearbyPhoto = EntryRow & {
  图号: string
  影像类型: '前图' | '后图' | string
  影像可用性: string
  可供新办: boolean
}

export type NearbyResult = {
  section: string
  round: number
  process: string | null
  items: NearbyPhoto[]
  前图: NearbyPhoto[]
  后图: NearbyPhoto[]
  可供新办: NearbyPhoto[]
  可组成本轮凭据: boolean
}

/** 工序附近检索：按准确区段和返工轮次找前后图，可再按工序、影像类型收窄。 */
export async function searchNearbyPhotos(params: {
  section: string
  round: number
  process?: string
  photoType?: string
}): Promise<NearbyResult> {
  const query = new URLSearchParams({ section: params.section, round: String(params.round) })
  if (params.process) query.set('process', params.process)
  if (params.photoType) query.set('type', params.photoType)
  const response = await request(`/api/photo_evidence/nearby?${query.toString()}`)
  if (!response.ok) throw new Error('工序附近影像检索失败')
  return (await response.json()) as NearbyResult
}

export type CredentialSnapshot = {
  rectify_id: number
  整改事项: string
  所用前图: string
  所用后图: string
  credential: {
    施工区段: string
    返工轮次: number
    前图: Record<string, string | number>
    后图: Record<string, string | number>
    images: Record<string, string | number>[]
  }
}

/** 调出整改签认当时实际采用的图组凭据（不可变快照）。 */
export async function loadCredential(rectifyId: number): Promise<CredentialSnapshot> {
  const response = await request(`/api/rectify/${rectifyId}/credential`)
  if (!response.ok) throw new Error('整改图组凭据读取失败')
  return (await response.json()) as CredentialSnapshot
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
