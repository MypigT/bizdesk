<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { AiToolApi } from '@/api'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{
  modelValue: boolean
  scene: string
  title?: string
  userInput?: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const router = useRouter()
const loading = ref(false)
const output = ref('')
const model = ref('')

watch(
  () => props.modelValue,
  (open) => {
    if (open) run()
  }
)

async function run() {
  loading.value = true
  output.value = ''
  model.value = ''
  try {
    const res: any = await AiToolApi.run({
      scene: props.scene,
      user_input: props.userInput || ''
    })
    output.value = res.output
    model.value = res.model || ''
  } catch {
    output.value = ''
  } finally {
    loading.value = false
  }
}

function close() {
  emit('update:modelValue', false)
}

async function copy() {
  if (!output.value) return
  try {
    await navigator.clipboard.writeText(output.value)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = output.value
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
  }
  ElMessage.success('已复制')
}

function goTools() {
  close()
  router.push({ path: '/ai-tools', query: { scene: props.scene } })
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="title || 'AI 生成结果'"
    width="720px"
    top="7vh"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-loading="loading" class="ai-run-body">
      <div v-if="output" class="ai-run-text" v-html="renderMarkdown(output)"></div>
      <el-empty v-else-if="!loading" description="未生成内容" :image-size="60" />
    </div>
    <template #footer>
      <span v-if="model" class="bd-muted ai-model">模型：{{ model }}</span>
      <el-button @click="close">关闭</el-button>
      <el-button :disabled="!output" @click="copy">复制结果</el-button>
      <el-button :loading="loading" @click="run">重新生成</el-button>
      <el-button type="primary" @click="goTools">打开 AI 工具箱</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.ai-run-body { min-height: 220px; max-height: 60vh; overflow: auto; }
.ai-run-text { line-height: 1.8; font-size: 13.5px; color: #364152; }
.ai-run-text :deep(h3), .ai-run-text :deep(h4) { font-size: 15px; margin: 12px 0 6px; }
.ai-run-text :deep(p) { margin: 6px 0; }
.ai-run-text :deep(ul), .ai-run-text :deep(ol) { padding-left: 22px; margin: 6px 0; }
.ai-run-text :deep(table) { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 12.5px; }
.ai-run-text :deep(th), .ai-run-text :deep(td) { border: 1px solid var(--bd-border); padding: 6px 9px; text-align: left; }
.ai-run-text :deep(th) { background: #f6f8fb; }
.ai-model { font-size: 12px; margin-right: auto; }
</style>
