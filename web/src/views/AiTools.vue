<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { AiToolApi } from '@/api'
import { renderMarkdown } from '@/utils/markdown'

const scenes = ref<any[]>([])
const history = ref<any[]>([])
const selected = ref<any>(null)
const userInput = ref('')
const running = ref(false)
const result = ref<any>(null)
const route = useRoute()

const groups = computed(() => {
  const map = new Map<string, any[]>()
  for (const s of scenes.value) {
    if (!map.has(s.group)) map.set(s.group, [])
    map.get(s.group)!.push(s)
  }
  return [...map.entries()].map(([name, items]) => ({ name, items }))
})

async function load() {
  const [s, h] = await Promise.all([AiToolApi.scenes(), AiToolApi.history(100)])
  scenes.value = s
  history.value = h
  const wanted = (route.query.scene as string) || ''
  const found = s.find((x) => x.id === wanted)
  if (found) {
    selectScene(found)
    if (route.query.auto === '1') run()
  }
}

function selectScene(s: any) {
  selected.value = s
  userInput.value = ''
  result.value = null
  if (!s.needs_input && s.id === 'collection') {
    userInput.value = ''
  }
}

async function run() {
  if (!selected.value) return ElMessage.warning('请先选择一个 AI 场景')
  if (selected.value.needs_input && !userInput.value.trim()) {
    return ElMessage.warning('请先填写「' + selected.value.input_label + '」')
  }
  running.value = true
  try {
    result.value = await AiToolApi.run({
      scene: selected.value.id,
      user_input: userInput.value.trim()
    })
    history.value = await AiToolApi.history(100)
  } finally {
    running.value = false
  }
}

function openHistory(row: any) {
  selected.value = scenes.value.find((s) => s.id === row.scene) || { name: row.title, id: row.scene }
  userInput.value = row.user_input || ''
  result.value = { ...row, facts: null }
}

async function removeHistory(id: number) {
  await ElMessageBox.confirm('删除这条生成记录？', '提示', { type: 'warning' })
  await AiToolApi.removeHistory(id)
  history.value = history.value.filter((h) => h.id !== id)
  if (result.value?.id === id) result.value = null
}

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
  }
  ElMessage.success('已复制到剪贴板')
}

function download(text: string) {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${selected.value?.name || 'AI结果'}-${new Date().toISOString().slice(0, 10)}.md`
  a.click()
  URL.revokeObjectURL(url)
}

const factsText = computed(() => {
  const f = result.value?.facts
  return f ? JSON.stringify(f, null, 2) : ''
})

onMounted(load)
</script>

<template>
  <div class="tools-page">
    <div class="tools-hero">
      <div>
        <h2>AI 工具箱</h2>
        <p>把经营数据交给 AI，一键生成报告、话术、文案与风险巡检结果。</p>
      </div>
      <div class="hero-stats">
        <div class="stat"><strong>{{ scenes.length }}</strong><span>AI 场景</span></div>
        <div class="stat"><strong>{{ groups.length }}</strong><span>能力分组</span></div>
        <div class="stat"><strong>{{ history.length }}</strong><span>生成记录</span></div>
      </div>
    </div>

    <div class="tools-body">
      <aside class="scene-panel">
        <div v-for="g in groups" :key="g.name" class="scene-group">
          <div class="group-title">{{ g.name }}</div>
          <div class="scene-list">
            <button
              v-for="s in g.items"
              :key="s.id"
              class="scene-card"
              :class="{ active: selected?.id === s.id }"
              @click="selectScene(s)"
            >
              <span class="scene-icon"><el-icon><component :is="s.icon" /></el-icon></span>
              <span class="scene-text">
                <span class="scene-name">{{ s.name }}</span>
                <span class="scene-desc">{{ s.desc }}</span>
              </span>
            </button>
          </div>
        </div>
      </aside>

      <section class="work-panel">
        <div class="bd-card">
          <template v-if="selected">
            <div class="work-head">
              <div>
                <div class="work-title">
                  <el-icon><component :is="selected.icon" /></el-icon>{{ selected.name }}
                </div>
                <div class="bd-muted">{{ selected.desc }}</div>
              </div>
              <el-tag type="success" size="small" effect="light">已接入本机数据</el-tag>
            </div>

            <div v-if="selected.input_label" class="input-block">
              <div class="input-label">{{ selected.input_label }}</div>
              <el-input
                v-model="userInput"
                :placeholder="selected.input_placeholder"
                :rows="selected.id === 'meeting_notes' ? 5 : 2"
                type="textarea"
                resize="none"
              />
            </div>

            <div class="action-row">
              <el-button type="primary" :loading="running" @click="run">
                <el-icon><MagicStick /></el-icon>{{ running ? 'AI 正在生成…' : '开始生成' }}
              </el-button>
              <el-button v-if="selected.needs_input" :disabled="!userInput.trim()" @click="userInput = ''">清空输入</el-button>
              <span class="bd-muted action-hint">结果自动保存到本机，可在下方历史记录中回看</span>
            </div>
          </template>
          <el-empty v-else description="从左侧选择一个 AI 场景开始" />
        </div>

        <div v-if="result" v-loading="running" class="bd-card result-card">
          <div class="result-head">
            <div>
              <span class="result-title">{{ result.title || selected?.name }}</span>
              <span v-if="result.model" class="bd-muted result-model">模型：{{ result.model }}</span>
            </div>
            <div class="result-actions">
              <el-button size="small" @click="copyText(result.output)"><el-icon><CopyDocument /></el-icon>复制</el-button>
              <el-button size="small" @click="download(result.output)"><el-icon><Download /></el-icon>下载</el-button>
              <el-button size="small" @click="run"><el-icon><Refresh /></el-icon>重新生成</el-button>
            </div>
          </div>
          <div class="result-text" v-html="renderMarkdown(result.output)"></div>
          <el-collapse v-if="factsText" class="facts">
            <el-collapse-item title="查看本次使用的经营数据（可审计）" name="facts">
              <pre>{{ factsText }}</pre>
            </el-collapse-item>
          </el-collapse>
        </div>

        <div class="bd-card history-card">
          <div class="bd-card-title">生成历史<span class="bd-muted">最近 {{ history.length }} 条</span></div>
          <el-table :data="history" size="small" max-height="280">
            <el-table-column prop="created_at" label="时间" width="150" />
            <el-table-column prop="title" label="任务" min-width="180" show-overflow-tooltip />
            <el-table-column prop="model" label="模型" width="140" show-overflow-tooltip />
            <el-table-column label="操作" width="140" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openHistory(row)">查看</el-button>
                <el-button link type="danger" size="small" @click="removeHistory(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!history.length" description="还没有生成记录" :image-size="50" />
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.tools-page { padding: 16px; }
.tools-hero {
  display: flex; align-items: center; justify-content: space-between; gap: 20px;
  padding: 18px 22px; border-radius: 12px; margin-bottom: 14px;
  background: linear-gradient(110deg, var(--bd-primary-soft) 0%, var(--bd-primary-softer) 60%, var(--bd-bg) 100%);
  border: 1px solid var(--bd-border);
}
.tools-hero h2 { margin: 0 0 6px; font-size: 20px; }
.tools-hero p { margin: 0; color: var(--bd-muted); font-size: 13px; }
.hero-stats { display: flex; gap: 26px; flex-shrink: 0; }
.stat { display: flex; flex-direction: column; align-items: center; }
.stat strong { font-size: 22px; color: var(--bd-primary); line-height: 1.2; }
.stat span { font-size: 12px; color: var(--bd-muted); }
.tools-body { display: grid; grid-template-columns: 330px 1fr; gap: 14px; align-items: start; }
.scene-panel, .work-panel { min-width: 0; }
.scene-panel {
  background: #fff; border: 1px solid var(--bd-border); border-radius: 10px;
  padding: 6px 12px 12px; max-height: calc(100vh - 180px); overflow: auto;
}
.group-title { font-size: 12px; color: var(--bd-muted); padding: 14px 2px 7px; font-weight: 600; }
.scene-list { display: flex; flex-direction: column; gap: 6px; }
.scene-card {
  display: flex; gap: 10px; align-items: flex-start; width: 100%;
  text-align: left; padding: 10px; background: #fff; cursor: pointer;
  border: 1px solid var(--bd-border); border-radius: 8px;
  transition: border-color .15s, background .15s;
}
.scene-card:hover { border-color: var(--bd-primary); background: var(--bd-primary-softer); }
.scene-card.active { border-color: var(--bd-primary); background: var(--bd-primary-soft); }
.scene-icon {
  width: 30px; height: 30px; border-radius: 8px; flex-shrink: 0;
  display: grid; place-items: center; background: var(--bd-primary-soft); color: var(--bd-primary); font-size: 16px;
}
.scene-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.scene-name { font-size: 13.5px; font-weight: 600; color: #2f3848; }
.scene-desc { font-size: 11.5px; color: var(--bd-muted); line-height: 1.45; }
.work-panel { display: flex; flex-direction: column; gap: 14px; }
.work-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.work-title { display: flex; align-items: center; gap: 7px; font-size: 16px; font-weight: 600; margin-bottom: 5px; }
.input-block { margin-top: 16px; }
.input-label { font-size: 13px; color: #5b6475; margin-bottom: 7px; }
.action-row { display: flex; align-items: center; gap: 10px; margin-top: 14px; }
.action-hint { font-size: 12px; }
.result-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }
.result-title { font-weight: 600; font-size: 14.5px; }
.result-model { font-size: 12px; margin-left: 10px; }
.result-actions { display: flex; gap: 6px; }
.result-text { line-height: 1.8; font-size: 13.5px; color: #364152; }
.result-text :deep(h3), .result-text :deep(h4) { font-size: 15px; margin: 14px 0 6px; }
.result-text :deep(p) { margin: 6px 0; }
.result-text :deep(ul), .result-text :deep(ol) { padding-left: 22px; margin: 6px 0; }
.result-text :deep(table) { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 12.5px; }
.result-text :deep(th), .result-text :deep(td) { border: 1px solid var(--bd-border); padding: 6px 9px; text-align: left; }
.result-text :deep(th) { background: #f6f8fb; }
.facts { margin-top: 14px; }
.facts pre {
  background: #1f2a44; color: #c9d6f2; padding: 12px; border-radius: 6px;
  font-size: 11.5px; line-height: 1.6; max-height: 260px; overflow: auto;
  font-family: Consolas, Monaco, monospace; margin: 0;
}
</style>
