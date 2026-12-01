<template>
  <section class="page" data-module="photo_evidence">
    <header class="page-head">
      <div>
        <h2>整改图组凭据</h2>
        <p class="page-desc">
          从工序附近按准确区段与返工轮次检索前图、后图，只有本轮仍生效的一张前图加一张后图可组成新复核凭据；
          旧签认重开时调出签认当时实际采用的图像快照。
        </p>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="search">
      <label class="filter-item">
        <span>施工区段（精确）</span>
        <input v-model="section" data-testid="evidence-section" placeholder="如 B3" required />
      </label>
      <label class="filter-item">
        <span>返工轮次（精确）</span>
        <input v-model.number="round" data-testid="evidence-round" type="number" min="1" required />
      </label>
      <label class="filter-item">
        <span>关联工序（可选）</span>
        <input v-model="process" data-testid="evidence-process" placeholder="如 R5" />
      </label>
      <label class="filter-item">
        <span>影像类型（可选）</span>
        <select v-model="photoType" data-testid="evidence-type">
          <option value="">全部</option>
          <option value="前图">前图</option>
          <option value="后图">后图</option>
        </select>
      </label>
      <button class="btn primary" data-testid="evidence-search" type="submit">检索前后图</button>
    </form>

    <p v-if="nearby" class="credential-hint" :data-testid="`credential-valid-${nearby.可组成本轮凭据}`">
      <template v-if="nearby.可组成本轮凭据">
        本轮存在可供新办的前图与后图，可组成整改图组凭据；撤下影像仅留证或待清理，不能选入新复核。
      </template>
      <template v-else>
        本轮缺少可供新办的前图或后图，暂不能组成新复核凭据。
      </template>
    </p>

    <div v-if="nearby" class="evidence-columns">
      <article v-for="group in photoGroups" :key="group.type" class="evidence-group">
        <h3 class="group-title">{{ group.type }}（{{ group.photos.length }}）</h3>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>选用</th>
                <th>图号</th>
                <th>区段/轮次</th>
                <th>关联工序</th>
                <th>存储位置</th>
                <th>可用性</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="photo in group.photos" :key="String(photo.id)" :data-testid="`nearby-row-${photo.id}`">
                <td>
                  <input
                    :checked="selectedIds.has(Number(photo.id))"
                    :data-testid="`select-photo-${photo.id}`"
                    :disabled="!photo.可供新办"
                    type="checkbox"
                    @change="togglePhoto(photo)"
                  />
                </td>
                <td>{{ photo.图号 }}</td>
                <td>{{ photo.施工区段 }} / 第{{ photo.返工轮次 }}轮</td>
                <td>{{ photo.关联工序 }}</td>
                <td>{{ photo.存储位置 }}</td>
                <td>
                  <span class="availability" :class="availabilityClass(photo.影像可用性)">
                    {{ photo.影像可用性 }}
                  </span>
                </td>
              </tr>
              <tr v-if="!group.photos.length">
                <td colspan="6" class="empty-state">本类型暂无影像</td>
              </tr>
            </tbody>
          </table>
        </div>
      </article>
    </div>

    <form v-if="nearby" class="sign-bar" @submit.prevent="sign">
      <label class="filter-item">
        <span>整改记录（按本区/本轮过滤）</span>
        <select v-model="targetRectifyId" data-testid="evidence-rectify" required>
          <option value="" disabled>请选择整改记录</option>
          <option v-for="row in candidateRectifies" :key="String(row.id)" :value="Number(row.id)">
            #{{ row.id }} {{ row.整改事项 }}（{{ row.status }}
            <template v-if="row.所用前图">，原凭据 {{ row.所用前图 }}/{{ row.所用后图 }}</template>）
          </option>
        </select>
      </label>
      <div class="selected-summary" data-testid="selected-summary">
        已选 {{ selectedIds.size }} 张：
        <template v-if="selectedPhotos.length">
          <span v-for="photo in selectedPhotos" :key="String(photo.id)" class="selected-chip">
            {{ photo.影像类型 }} {{ photo.图号 }}#{{ photo.id }}
          </span>
        </template>
        <span v-else>未选择</span>
      </div>
      <button class="btn primary" data-testid="evidence-sign" type="submit" :disabled="signing">
        {{ signing ? '签认中…' : '凭图组凭据签认' }}
      </button>
    </form>

    <section class="credential-lookup">
      <h3 class="group-title">旧签认凭据重开</h3>
      <form class="filter-bar" @submit.prevent="openCredential">
        <label class="filter-item">
          <span>整改记录 ID</span>
          <input v-model.number="lookupId" data-testid="credential-lookup-id" type="number" min="1" required />
        </label>
        <button class="btn" data-testid="credential-lookup-btn" type="submit">调出签认当时图组</button>
      </form>

      <div v-if="credential" class="credential-panel" data-testid="credential-panel">
        <p>
          整改 #{{ credential.rectify_id }}「{{ credential.整改事项 }}」签认凭据：
          前图 <strong>{{ credential.所用前图 }}</strong>、后图 <strong>{{ credential.所用后图 }}</strong>
        </p>
        <div class="evidence-columns">
          <article v-for="image in credential.credential.images" :key="String(image.id)" class="evidence-group snapshot">
            <h3 class="group-title">{{ image.影像类型 }}快照（签认当时实际所见）</h3>
            <dl class="snapshot-list">
              <dt>影像行 ID</dt><dd>{{ image.id }}</dd>
              <dt>图号</dt><dd>{{ image.图号 }}</dd>
              <dt>区段 / 轮次</dt><dd>{{ image.施工区段 }} / 第{{ image.返工轮次 }}轮</dd>
              <dt>关联工序</dt><dd>{{ image.关联工序 }}</dd>
              <dt>存储位置</dt><dd>{{ image.存储位置 }}</dd>
              <dt>签认时状态</dt><dd>{{ image.签认时状态 }}</dd>
            </dl>
          </article>
        </div>
        <p class="credential-note">快照已固化：同名重拍、撤下或清理均不会顶替旧签认图像。</p>
      </div>
    </section>

    <footer class="page-foot">
      <span v-if="message" class="ok-text" data-testid="evidence-message">{{ message }}</span>
      <span v-if="errorMessage" class="error-text" data-testid="evidence-error">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  loadCredential,
  listEntries,
  runAction,
  searchNearbyPhotos,
} from '@/api/backend-service'
import type { CredentialSnapshot, NearbyPhoto, NearbyResult } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const section = ref('B3')
const round = ref(2)
const process = ref('')
const photoType = ref('')
const nearby = ref<NearbyResult | null>(null)
const selectedIds = ref<Set<number>>(new Set())
const rectifies = ref<EntryRow[]>([])
const targetRectifyId = ref<number | ''>('')
const lookupId = ref<number | null>(null)
const credential = ref<CredentialSnapshot | null>(null)
const message = ref('')
const errorMessage = ref('')
const signing = ref(false)

const photoGroups = computed(() => [
  { type: '前图', photos: nearby.value?.前图 ?? [] },
  { type: '后图', photos: nearby.value?.后图 ?? [] },
])

const selectedPhotos = computed<NearbyPhoto[]>(() =>
  (nearby.value?.items ?? []).filter((photo) => selectedIds.value.has(Number(photo.id))),
)

const candidateRectifies = computed(() =>
  rectifies.value.filter(
    (row) => String(row.施工区段) === section.value && Number(row.返工轮次) === round.value,
  ),
)

function availabilityClass(availability: string): string {
  if (availability === '可供新办') return 'badge-available'
  if (availability === '撤下且留证') return 'badge-kept'
  if (availability === '撤下可清理') return 'badge-cleanable'
  return 'badge-muted'
}

async function search() {
  errorMessage.value = ''
  message.value = ''
  try {
    nearby.value = await searchNearbyPhotos({
      section: section.value.trim(),
      round: Number(round.value),
      process: process.value.trim() || undefined,
      photoType: photoType.value || undefined,
    })
    selectedIds.value = new Set()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '影像检索失败'
  }
}

function togglePhoto(photo: NearbyPhoto) {
  if (!photo.可供新办) return
  const next = new Set(selectedIds.value)
  const id = Number(photo.id)
  // 同一类型只保留一张，保证凭据是一前图一后图。
  if (next.has(id)) {
    next.delete(id)
  } else {
    for (const selected of selectedPhotos.value) {
      if (selected.影像类型 === photo.影像类型) next.delete(Number(selected.id))
    }
    next.add(id)
  }
  selectedIds.value = next
}

async function loadRectifies() {
  const page = await listEntries('rectify')
  rectifies.value = page.items
}

async function sign() {
  errorMessage.value = ''
  message.value = ''
  if (!targetRectifyId.value) {
    errorMessage.value = '请选择要签认的整改记录'
    return
  }
  if (selectedIds.value.size !== 2) {
    errorMessage.value = '整改图组凭据必须包含本轮一张前图和一张后图'
    return
  }
  signing.value = true
  try {
    const result = await runAction(
      'rectify',
      Number(targetRectifyId.value),
      '确认整改',
      [...selectedIds.value],
    )
    if (!result.ok) throw new Error(result.message)
    message.value = result.message
    await Promise.all([search(), loadRectifies()])
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '签认失败'
  } finally {
    signing.value = false
  }
}

async function openCredential() {
  errorMessage.value = ''
  message.value = ''
  credential.value = null
  if (!lookupId.value) {
    errorMessage.value = '请输入整改记录 ID'
    return
  }
  try {
    credential.value = await loadCredential(Number(lookupId.value))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '凭据调取失败'
  }
}

onMounted(async () => {
  await Promise.all([search(), loadRectifies()])
})
</script>

<style scoped>
.credential-hint {
  background: #fff;
  border: 1px solid var(--border);
  border-left: 4px solid var(--brand);
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 13px;
}
.evidence-columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 14px;
  margin: 14px 0;
}
.evidence-group {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
}
.group-title {
  font-size: 15px;
  margin: 0 0 10px;
}
.availability {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
}
.badge-available {
  background: #dce9cc;
  color: #163e32;
}
.badge-kept {
  background: #f4e4c8;
  color: #8a5a17;
}
.badge-cleanable {
  background: #f6d7d2;
  color: #9c3428;
}
.badge-muted {
  background: #e6ede7;
  color: var(--muted);
}
.sign-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  align-items: flex-end;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px;
  margin-bottom: 18px;
}
.selected-summary {
  font-size: 13px;
  color: var(--muted);
  flex: 1 1 240px;
}
.selected-chip {
  display: inline-block;
  background: #e6ede7;
  border-radius: 6px;
  padding: 2px 8px;
  margin-left: 6px;
  color: #192e27;
}
.credential-lookup {
  margin-top: 8px;
}
.credential-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px;
  margin-top: 10px;
}
.snapshot-list {
  display: grid;
  grid-template-columns: 96px 1fr;
  gap: 6px 10px;
  margin: 0;
  font-size: 13px;
}
.snapshot-list dt {
  color: var(--muted);
}
.snapshot-list dd {
  margin: 0;
  word-break: break-all;
}
.snapshot {
  background: #fafbf8;
}
.credential-note {
  color: var(--muted);
  font-size: 12px;
  margin-bottom: 0;
}
.ok-text {
  color: #175849;
}
</style>
