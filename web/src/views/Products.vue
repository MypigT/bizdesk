<script setup lang="ts">
import { onMounted, reactive, ref, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as echarts from 'echarts'
import { ProductApi } from '@/api'
import AiRunDialog from '@/components/AiRunDialog.vue'

const aiDialog = reactive({ show: false, scene: '', title: '', input: '' })
function openAi(scene: string, title: string, input = '') {
  aiDialog.scene = scene
  aiDialog.title = title
  aiDialog.input = input
  aiDialog.show = true
}

const list = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ keyword: '', page: 1, size: 20, low_only: false })

const dialog = reactive({ show: false, id: 0 as number | null, form: {} as any })
const stockDialog = reactive({ show: false, row: {} as any, change: 0, type: 'in', remark: '' })
const logs = ref<any[]>([])

/* 补货建议 */
const restockDialog = reactive({ show: false, loading: false, aiLoading: false })
const restockData = ref<{ items: any[]; summary: any }>({ items: [], summary: {} })
const aiText = ref('')
const restockEl = ref<HTMLDivElement>()
let restockChart: echarts.ECharts | null = null

/* 库存可视化 */
const healthEl = ref<HTMLDivElement>()
const valueEl = ref<HTMLDivElement>()
const health = ref<any>({ health: {}, top_value: [] })
let charts: echarts.ECharts[] = []
const flowEl = ref<HTMLDivElement>()
let flowChart: echarts.ECharts | null = null

const URGENCY: Record<string, { text: string; type: any }> = {
  high: { text: '紧急', type: 'danger' },
  medium: { text: '关注', type: 'warning' },
  low: { text: '可缓', type: 'info' }
}

async function openRestock() {
  restockDialog.show = true
  aiText.value = ''
  restockDialog.loading = true
  try {
    restockData.value = await ProductApi.restock()
    await nextTick()
    renderRestockChart()
  } finally {
    restockDialog.loading = false
  }
}

/** 补货量前 10 的横向条形图，按紧急度着色 */
function renderRestockChart() {
  if (!restockEl.value) return
  restockChart?.dispose()
  restockChart = echarts.init(restockEl.value)
  const top = restockData.value.items.slice(0, 10).reverse()
  const colorOf = (u: string) => (u === 'high' ? '#d64545' : u === 'medium' ? '#e6a23c' : '#7aa2ff')
  restockChart.setOption({
    grid: { left: 110, right: 60, top: 6, bottom: 18 },
    tooltip: { formatter: (p: any) => `${top[p.dataIndex].name}<br/>建议补货 ${p.value} ${top[p.dataIndex].unit}` },
    xAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { color: '#8a94a6' } },
    yAxis: {
      type: 'category', data: top.map((x) => x.name), axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: '#5b6475', width: 100, overflow: 'truncate' }
    },
    series: [{
      type: 'bar', barMaxWidth: 14,
      data: top.map((x) => ({ value: x.suggest_qty, itemStyle: { color: colorOf(x.urgency), borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: 'right', formatter: (p: any) => `${p.value}`, color: '#8a94a6', fontSize: 11 }
    }]
  })
}

async function explainRestock() {
  restockDialog.aiLoading = true
  try {
    const res: any = await ProductApi.restockExplain()
    aiText.value = res.text
  } finally {
    restockDialog.aiLoading = false
  }
}

/** 按建议量直接入库 */
async function applyRestock(row: any) {
  await ProductApi.stock(row.id, { change: row.suggest_qty, type: 'in', remark: '按补货建议入库' })
  ElMessage.success(`「${row.name}」已入库 ${row.suggest_qty} ${row.unit}`)
  restockDialog.show = false
  load()
}

const emptyForm = () => ({
  sku: '', name: '', category: '', unit: '件', purchase_price: 0, sale_price: 0, stock: 0, warn_stock: 0, status: 0
})

async function load() {
  loading.value = true
  try {
    const res = await ProductApi.page({ ...query })
    list.value = res.items
    total.value = res.total
  } finally {
    loading.value = false
  }
}

function openCreate() {
  dialog.id = null
  dialog.form = emptyForm()
  dialog.show = true
}

function openEdit(row: any) {
  dialog.id = row.id
  dialog.form = { ...row }
  dialog.show = true
}

async function save() {
  if (!dialog.form.name?.trim() || !dialog.form.sku?.trim()) return ElMessage.warning('请填写 SKU 和商品名称')
  const payload = { ...dialog.form }
  delete payload.id
  if (dialog.id) await ProductApi.update(dialog.id, payload)
  else await ProductApi.create(payload)
  ElMessage.success('保存成功')
  dialog.show = false
  load()
}

async function remove(row: any) {
  await ElMessageBox.confirm(`确定删除「${row.name}」？`, '提示', { type: 'warning' })
  await ProductApi.remove(row.id)
  ElMessage.success('已删除')
  load()
  loadHealth()
}

async function openStock(row: any) {
  stockDialog.row = row
  stockDialog.change = 0
  stockDialog.type = 'in'
  stockDialog.remark = ''
  logs.value = await ProductApi.logs(row.id)
  stockDialog.show = true
  await nextTick()
  renderFlow()
}

/** 按流水倒推出每次变动后的库存，画成走势线 */
function renderFlow() {
  if (!flowEl.value) return
  flowChart?.dispose()
  flowChart = echarts.init(flowEl.value)
  const ls = [...logs.value].reverse()
  let cur = stockDialog.row.stock - ls.reduce((s, l) => s + l.change, 0)
  const points = ls.map((l) => { cur += l.change; return { t: (l.created_at || '').slice(5, 16), v: cur } })
  flowChart.setOption({
    grid: { left: 40, right: 16, top: 14, bottom: 24 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: points.map((p) => p.t), axisLabel: { color: '#8a94a6', fontSize: 10 }, axisLine: { lineStyle: { color: '#e6e9f0' } } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { color: '#8a94a6' } },
    series: [{
      type: 'line', data: points.map((p) => p.v), smooth: true, symbolSize: 5,
      lineStyle: { color: '#2b6cf6', width: 2 }, itemStyle: { color: '#2b6cf6' },
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(43,108,246,.25)' }, { offset: 1, color: 'rgba(43,108,246,0)' }]) }
    }]
  })
}

async function submitStock() {
  if (!stockDialog.change) return ElMessage.warning('请输入变动数量')
  const change = stockDialog.type === 'out' ? -Math.abs(stockDialog.change) : Math.abs(stockDialog.change)
  await ProductApi.stock(stockDialog.row.id, { change, type: stockDialog.type, remark: stockDialog.remark })
  ElMessage.success('库存已更新')
  stockDialog.show = false
  load()
}

const money = (n: number) =>
  '¥' + (n ?? 0).toLocaleString('zh-CN', { maximumFractionDigits: 2 })

/** 库存健康度 + 库存金额排行 */
async function loadHealth() {
  health.value = await ProductApi.health()
  await nextTick()
  renderHealthCharts()
}

function renderHealthCharts() {
  charts.forEach((c) => c.dispose())
  charts = []
  const h = health.value.health || {}

  if (healthEl.value) {
    const c = echarts.init(healthEl.value)
    c.setOption({
      color: ['#d64545', '#e6a23c', '#2b6cf6', '#3a9d5d'],
      tooltip: { trigger: 'item', formatter: '{b}：{c} 项（{d}%）' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#5b6475', fontSize: 12 } },
      series: [{
        type: 'pie', radius: ['46%', '68%'], center: ['50%', '44%'], label: { show: false },
        itemStyle: { borderColor: '#fff', borderWidth: 2 },
        data: [
          { name: '低于预警线', value: h.low || 0 },
          { name: '偏低（≤2 倍预警）', value: h.near || 0 },
          { name: '充足', value: h.normal || 0 }
        ]
      }]
    })
    charts.push(c)
  }

  if (valueEl.value) {
    const top = [...(health.value.top_value || [])].reverse()
    const c = echarts.init(valueEl.value)
    c.setOption({
      grid: { left: 100, right: 60, top: 8, bottom: 20 },
      tooltip: { valueFormatter: (v: number) => money(v) },
      xAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { show: false } },
      yAxis: { type: 'category', data: top.map((x: any) => x.name), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#5b6475', width: 92, overflow: 'truncate' } },
      series: [{
        type: 'bar', data: top.map((x: any) => x.value), barMaxWidth: 14,
        itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [{ offset: 0, color: '#a9c1ff' }, { offset: 1, color: '#2b6cf6' }]), borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: 'right', formatter: (p: any) => money(p.value), color: '#8a94a6', fontSize: 11 }
      }]
    })
    charts.push(c)
  }
}

onMounted(() => {
  load()
  loadHealth()
  // 静默预取，让工具栏按钮能提示「有 N 件紧急」
  ProductApi.restock().then((r: any) => (restockData.value = r)).catch(() => {})
})
</script>

<style scoped>
.badge {
  display: inline-grid;
  place-items: center;
  min-width: 17px;
  height: 17px;
  padding: 0 4px;
  margin-left: 4px;
  border-radius: 9px;
  background: #d64545;
  color: #fff;
  font-size: 11px;
  line-height: 1;
}
.restock-top { display: flex; align-items: center; gap: 24px; }
.restock-stat { display: flex; flex-direction: column; gap: 2px; }
.restock-stat .num { font-size: 20px; font-weight: 700; }
.restock-top .spacer { flex: 1; }
.ai-explain { margin-top: 12px; }
.grid-health { display: grid; grid-template-columns: 1fr 1.2fr; gap: 12px; padding: 14px 16px 4px; }
.health-chart { min-width: 0; }
</style>

<template>
  <div class="bd-page">
    <div class="bd-card">
      <div class="bd-toolbar">
        <el-input
          v-model="query.keyword"
          placeholder="搜索商品名 / SKU / 分类"
          style="width: 250px"
          clearable
          :prefix-icon="'Search'"
          @keyup.enter="query.page = 1; load()"
          @clear="query.page = 1; load()"
        />
        <el-checkbox v-model="query.low_only" @change="query.page = 1; load()">只看库存预警</el-checkbox>
        <el-button type="primary" @click="query.page = 1; load()">查询</el-button>
        <div class="spacer" />
        <el-button size="small" plain @click="openAi('inventory_health', 'AI 库存周转分析')">
          <el-icon><PieChart /></el-icon>周转分析
        </el-button>
        <el-button size="small" plain @click="openAi('slow_moving', 'AI 滞销诊断')">
          <el-icon><DataAnalysis /></el-icon>滞销诊断
        </el-button>
        <el-button size="small" plain @click="openAi('pricing', 'AI 定价建议')">
          <el-icon><Money /></el-icon>定价建议
        </el-button>
        <el-button
          :type="restockData.summary.high > 0 ? 'warning' : 'default'"
          plain
          @click="openRestock"
        >
          <el-icon><MagicStick /></el-icon>智能补货
          <span v-if="restockData.summary.high > 0" class="badge">{{ restockData.summary.high }}</span>
        </el-button>
        <el-button type="primary" plain @click="openCreate"><el-icon><Plus /></el-icon>新增商品</el-button>
      </div>
    </div>

    <div class="bd-card" style="padding: 0">
      <div class="grid-health">
        <div class="health-chart">
          <div class="bd-card-title">库存健康度<span class="bd-muted">共 {{ health.health.total || 0 }} 个在售商品</span></div>
          <div ref="healthEl" style="height: 200px"></div>
        </div>
        <div class="health-chart">
          <div class="bd-card-title">库存金额 Top 商品</div>
          <div ref="valueEl" style="height: 200px"></div>
        </div>
      </div>
      <el-table :data="list" v-loading="loading" style="width: 100%">
        <el-table-column prop="sku" label="SKU" width="120" />
        <el-table-column prop="name" label="商品名称" min-width="180" show-overflow-tooltip />
        <el-table-column prop="category" label="分类" width="100" />
        <el-table-column prop="unit" label="单位" width="70" align="center" />
        <el-table-column label="进价" width="100" align="right">
          <template #default="{ row }">¥{{ row.purchase_price }}</template>
        </el-table-column>
        <el-table-column label="售价" width="100" align="right">
          <template #default="{ row }">¥{{ row.sale_price }}</template>
        </el-table-column>
        <el-table-column label="库存" width="110" align="right">
          <template #default="{ row }">
            <span :style="{ color: row.stock <= row.warn_stock ? '#d64545' : 'inherit', fontWeight: row.stock <= row.warn_stock ? 600 : 400 }">
              {{ row.stock }}
            </span>
            <span v-if="row.stock <= row.warn_stock" class="bd-muted"> / 预警 {{ row.warn_stock }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="86" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 0 ? 'success' : 'info'" size="small">{{ row.status === 0 ? '在售' : '停售' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openAi('product_copy', `AI 卖点 · ${row.name}`, row.name)">AI 卖点</el-button>
            <el-button link type="primary" size="small" @click="openStock(row)">出入库</el-button>
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div style="padding: 12px 16px; display: flex; justify-content: flex-end">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.size"
          :total="total"
          layout="total, prev, pager, next"
          @current-change="load"
        />
      </div>
    </div>

    <el-dialog v-model="dialog.show" :title="dialog.id ? '编辑商品' : '新增商品'" width="560px">
      <el-form label-width="86px">
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px">
          <el-form-item label="SKU" required><el-input v-model="dialog.form.sku" /></el-form-item>
          <el-form-item label="商品名称" required><el-input v-model="dialog.form.name" /></el-form-item>
          <el-form-item label="分类"><el-input v-model="dialog.form.category" /></el-form-item>
          <el-form-item label="单位"><el-input v-model="dialog.form.unit" /></el-form-item>
          <el-form-item label="进价">
            <el-input-number v-model="dialog.form.purchase_price" :min="0" :precision="2" style="width: 100%" />
          </el-form-item>
          <el-form-item label="售价">
            <el-input-number v-model="dialog.form.sale_price" :min="0" :precision="2" style="width: 100%" />
          </el-form-item>
          <el-form-item label="初始库存" v-if="!dialog.id">
            <el-input-number v-model="dialog.form.stock" :min="0" style="width: 100%" />
          </el-form-item>
          <el-form-item label="预警库存">
            <el-input-number v-model="dialog.form.warn_stock" :min="0" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="状态">
          <el-radio-group v-model="dialog.form.status">
            <el-radio :value="0">在售</el-radio>
            <el-radio :value="1">停售</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.show = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 智能补货建议 -->
    <el-dialog v-model="restockDialog.show" title="智能补货建议" width="860px" top="6vh">
      <div v-loading="restockDialog.loading">
        <div class="restock-top">
          <div class="restock-stat">
            <span class="num">{{ restockData.summary.count || 0 }}</span>
            <span class="bd-muted">件商品需要补货</span>
          </div>
          <div class="restock-stat">
            <span class="num" style="color: #d64545">{{ restockData.summary.high || 0 }}</span>
            <span class="bd-muted">件紧急</span>
          </div>
          <div class="restock-stat">
            <span class="num">{{ money(restockData.summary.total_cost || 0) }}</span>
            <span class="bd-muted">预计占用资金</span>
          </div>
          <div class="spacer" />
          <el-button :loading="restockDialog.aiLoading" @click="explainRestock">
            <el-icon><MagicStick /></el-icon>AI 解读
          </el-button>
        </div>

        <div ref="restockEl" style="height: 190px; margin-top: 10px"></div>

        <el-alert
          v-if="aiText"
          type="info"
          :closable="false"
          class="ai-explain"
        >
          <template #title><span style="font-weight: 600">AI 建议</span></template>
          <div style="white-space: pre-wrap; line-height: 1.7">{{ aiText }}</div>
        </el-alert>

        <el-table :data="restockData.items" size="small" border style="margin-top: 12px" max-height="420">
          <el-table-column prop="name" label="商品" min-width="150" show-overflow-tooltip />
          <el-table-column label="紧急度" width="80" align="center">
            <template #default="{ row }">
              <el-tag :type="URGENCY[row.urgency].type" size="small">{{ URGENCY[row.urgency].text }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="stock" label="当前库存" width="88" align="right" />
          <el-table-column label="日均销量" width="88" align="right">
            <template #default="{ row }">{{ row.daily_sales }}</template>
          </el-table-column>
          <el-table-column label="可用天数" width="88" align="right">
            <template #default="{ row }">{{ row.days_left ?? '—' }}</template>
          </el-table-column>
          <el-table-column label="建议补货" width="94" align="right">
            <template #default="{ row }">
              <strong style="color: var(--bd-primary)">{{ row.suggest_qty }}</strong> {{ row.unit }}
            </template>
          </el-table-column>
          <el-table-column label="占用资金" width="110" align="right">
            <template #default="{ row }">{{ money(row.cost) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="90" align="center">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="applyRestock(row)">一键入库</el-button>
            </template>
          </el-table-column>
        </el-table>

        <p class="bd-muted" style="margin: 10px 0 0">
          算法：近 90 天销量 → 日均销量 → 可用天数；建议量 = 日均 × (采购周期 15 天 + 安全库存 15 天) − 当前库存。
          数字由规则算出，AI 只负责解释。
        </p>
      </div>
    </el-dialog>

    <el-dialog v-model="stockDialog.show" :title="`出入库 · ${stockDialog.row.name}`" width="480px">
      <el-form label-width="86px">
        <el-form-item label="当前库存">
          <strong>{{ stockDialog.row.stock }} {{ stockDialog.row.unit }}</strong>
        </el-form-item>
        <el-form-item label="类型">
          <el-radio-group v-model="stockDialog.type">
            <el-radio value="in">入库</el-radio>
            <el-radio value="out">出库</el-radio>
            <el-radio value="adjust">盘点调整</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="数量">
          <el-input-number v-model="stockDialog.change" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="stockDialog.remark" /></el-form-item>
      </el-form>
      <div v-if="logs.length" style="margin-top: 6px">
        <div class="bd-muted" style="margin-bottom: 6px">库存走势（近 {{ logs.length }} 条流水）</div>
        <div ref="flowEl" style="height: 160px"></div>
        <div class="bd-muted" style="margin: 10px 0 6px">最近流水</div>
        <el-table :data="logs" size="small" max-height="180">
          <el-table-column prop="created_at" label="时间" width="150" />
          <el-table-column label="变动" width="80" align="right">
            <template #default="{ row }">
              <span :style="{ color: row.change > 0 ? '#3a9d5d' : '#d64545' }">{{ row.change > 0 ? '+' : '' }}{{ row.change }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="ref" label="关联单" width="100" />
          <el-table-column prop="remark" label="说明" />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="stockDialog.show = false">取消</el-button>
        <el-button type="primary" @click="submitStock">确认</el-button>
      </template>
    </el-dialog>

    <AiRunDialog v-model="aiDialog.show" :scene="aiDialog.scene" :title="aiDialog.title" :user-input="aiDialog.input" />
  </div>
</template>
