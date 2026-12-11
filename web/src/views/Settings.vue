<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ConfigApi } from '@/api'
import { THEMES, applyTheme, currentTheme, resetTheme } from '@/utils/theme'

const themeColor = ref(currentTheme())

function chooseTheme(color: string) {
  themeColor.value = applyTheme(color)
  ElMessage.success('主题色已切换，全站即时生效')
}

function restoreTheme() {
  themeColor.value = resetTheme()
  ElMessage.success('已恢复默认主题色')
}

const config = ref<Record<string, any>>({})
const loading = ref(false)
const LABELS: Record<string, string> = {
  chat: 'AI 助手对话',
  nl2sql: '自然语言问数',
  report: '分析总结',
  extract: '单据信息抽取',
  vision: '图像识别'
}
const MODELS = ['deepseek-chat', 'deepseek-reasoner', 'qwen3.8-max-0902', 'qwen-plus']

async function load() {
  loading.value = true
  try {
    config.value = await ConfigApi.get()
  } finally {
    loading.value = false
  }
}

async function save(key: string) {
  const c = config.value[key]
  await ConfigApi.save({ feature: key, ...c })
  ElMessage.success('已保存')
  load()
}

onMounted(load)
</script>

<template>
  <div class="bd-page">
    <div class="bd-card">
      <div class="bd-card-title">
        模型通道配置
        <el-button size="small" plain style="margin-left: auto" @click="load">
          <el-icon><Refresh /></el-icon>刷新 AI 状态
        </el-button>
        <el-button size="small" type="primary" plain @click="$router.push('/ai-tools')">
          <el-icon><MagicStick /></el-icon>打开 AI 工具箱
        </el-button>
      </div>
      <p class="bd-muted" style="margin-top: -8px">
        Key 支持两种模式：<b>环境变量</b>（填变量名，从系统环境变量读取，推荐）或 <b>直接填写</b>（存到本地配置文件）。
      </p>
    </div>

    <div class="bd-card">
      <div class="bd-card-title">
        主题外观
        <el-button size="small" plain @click="restoreTheme">
          <el-icon><RefreshLeft /></el-icon>恢复默认
        </el-button>
      </div>
      <p class="bd-muted" style="margin-top: -8px">切换后所有页面按钮、侧边栏高亮、弹窗主色即时生效，设置保存在本机浏览器。</p>
      <div class="theme-grid">
        <button
          v-for="t in THEMES"
          :key="t.color"
          class="theme-item"
          :class="{ active: themeColor === t.color }"
          @click="chooseTheme(t.color)"
        >
          <span class="theme-swatch" :style="{ background: t.color }"></span>
          <span class="theme-info">
            <strong>{{ t.name }}</strong>
            <small>{{ t.desc }}</small>
          </span>
          <span v-if="themeColor === t.color" class="theme-check"><el-icon><Check /></el-icon></span>
        </button>
      </div>
    </div>

    <div class="bd-card" v-for="(c, key) in config" :key="key">
      <div class="bd-card-title">
        {{ LABELS[key] || key }}
        <el-tag :type="c.key_ready ? 'success' : 'danger'" size="small">
          {{ c.key_ready ? 'Key 已就绪' : 'Key 未配置' }}
        </el-tag>
      </div>
      <el-form label-width="90px">
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0 20px">
          <el-form-item label="模型">
            <el-select v-model="c.model" filterable allow-create style="width: 100%">
              <el-option v-for="m in MODELS" :key="m" :label="m" :value="m" />
            </el-select>
          </el-form-item>
          <el-form-item label="Key 模式">
            <el-radio-group v-model="c.key_mode">
              <el-radio value="env">环境变量</el-radio>
              <el-radio value="direct">直接填写</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item :label="c.key_mode === 'env' ? '变量名' : 'API Key'">
            <el-input
              v-model="c.key_value"
              :type="c.key_mode === 'direct' ? 'password' : 'text'"
              show-password
              :placeholder="
                c.key_mode === 'env'
                  ? 'DEEPSEEK_API_KEY'
                  : c.has_direct_key
                    ? '已保存，留空则不修改'
                    : 'sk-...'
              "
            />
          </el-form-item>
          <el-form-item label="Base URL">
            <el-input v-model="c.base_url" placeholder="留空自动匹配" />
          </el-form-item>
        </div>
        <el-button type="primary" plain size="small" @click="save(key)">保存此项</el-button>
      </el-form>
    </div>

    <div class="bd-card">
      <div class="bd-card-title">关于</div>
      <el-descriptions :column="2" size="small" border>
        <el-descriptions-item label="版本">BizDesk 0.1.0</el-descriptions-item>
        <el-descriptions-item label="数据存储">本机 SQLite（数据目录 data/bizdesk.db）</el-descriptions-item>
        <el-descriptions-item label="AI 能力">自然语言问数 · 智能体工具调用 · 单据识别 · 16 项 AI 工具箱场景</el-descriptions-item>
        <el-descriptions-item label="安全策略">表白名单 + 禁写操作 + 强制行数上限</el-descriptions-item>
      </el-descriptions>
    </div>
  </div>
</template>

<style scoped>
.theme-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }
.theme-item {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  background: #fff; border: 1px solid var(--bd-border); border-radius: 8px;
  cursor: pointer; text-align: left;
}
.theme-item:hover { border-color: var(--bd-primary); background: var(--bd-primary-softer); }
.theme-item.active { border-color: var(--bd-primary); background: var(--bd-primary-soft); }
.theme-swatch { width: 22px; height: 22px; border-radius: 6px; flex-shrink: 0; }
.theme-info { display: flex; flex-direction: column; gap: 2px; }
.theme-info strong { font-size: 13px; color: #364152; }
.theme-info small { font-size: 11px; color: var(--bd-muted); }
.theme-check { margin-left: auto; color: var(--bd-primary); }
</style>
