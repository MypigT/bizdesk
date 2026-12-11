<script setup lang="ts">
import { onMounted, reactive, ref, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { DashboardApi } from '@/api'
import AiRunDialog from '@/components/AiRunDialog.vue'

const aiDialog = reactive({ show: false, scene: '', title: '', input: '' })
function openAi(scene: string, title: string) {
  aiDialog.scene = scene
  aiDialog.title = title
  aiDialog.input = ''
  aiDialog.show = true
}

const data = ref<any>({ kpi: {}, trend: [], top_customers: [], top_products: [], receivables: [], low_stock: [], category_share: [], margin_trend: [] })
const loading = ref(false)
const trendEl = ref<HTMLDivElement>()
const custEl = ref<HTMLDivElement>()
const marginEl = ref<HTMLDivElement>()
const cateEl = ref<HTMLDivElement>()
const pickEl = ref<HTMLDivElement>()
let charts: echarts.ECharts[] = []

const fmt = (n: number) => (n ?? 0).toLocaleString('zh-CN', { maximumFractionDigits: 0 })

async function load() {
  loading.value = true
  try {
    data.value = await DashboardApi.overview(8)
    await nextTick()
    renderCharts()
  } finally {
    loading.value = false
  }
}

function renderCharts() {
  charts.forEach((c) => c.dispose())
  charts = []

  if (trendEl.value) {
    const c = echarts.init(trendEl.value)
    c.setOption({
      grid: { left: 50, right: 20, top: 24, bottom: 30 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => `¥${fmt(v)}` },
      xAxis: { type: 'category', data: data.value.trend.map((t: any) => t.month), axisLine: { lineStyle: { color: '#e6e9f0' } }, axisLabel: { color: '#8a94a6' } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { color: '#8a94a6', formatter: (v: number) => (v >= 10000 ? `${v / 10000}万` : v) } },
      series: [{
        type: 'bar', data: data.value.trend.map((t: any) => t.amount), barMaxWidth: 34,
        itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#5b8cff' }, { offset: 1, color: '#2b6cf6' }]), borderRadius: [5, 5, 0, 0] }
      }]
    })
    charts.push(c)
  }

  if (custEl.value) {
    const top = [...data.value.top_customers].reverse()
    const c = echarts.init(custEl.value)
    c.setOption({
      grid: { left: 90, right: 50, top: 10, bottom: 20 },
      tooltip: { valueFormatter: (v: number) => `¥${fmt(v)}` },
      xAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { show: false } },
      yAxis: { type: 'category', data: top.map((x: any) => x.name), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#5b6475', width: 80, overflow: 'truncate' } },
      series: [{ type: 'bar', data: top.map((x: any) => x.amount), barMaxWidth: 16, itemStyle: { color: '#7aa2ff', borderRadius: [0, 4, 4, 0] }, label: { show: true, position: 'right', formatter: (p: any) => fmt(p.value), color: '#8a94a6', fontSize: 11 } }]
    })
    charts.push(c)
  }

  // 销售与毛利：柱子看规模，折线看毛利（独立轴，避免被销售额压平）
  if (marginEl.value) {
    const m = data.value.margin_trend || []
    const c = echarts.init(marginEl.value)
    c.setOption({
      grid: { left: 46, right: 46, top: 34, bottom: 28 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => `¥${fmt(v)}` },
      legend: { top: 0, right: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: '#5b6475', fontSize: 12 } },
      xAxis: { type: 'category', data: m.map((t: any) => t.month), axisLine: { lineStyle: { color: '#e6e9f0' } }, axisLabel: { color: '#8a94a6' } },
      yAxis: [
        { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { color: '#8a94a6', formatter: (v: number) => (v >= 10000 ? `${v / 10000}万` : v) } },
        { type: 'value', show: false }
      ],
      series: [
        { name: '销售额', type: 'bar', data: m.map((t: any) => t.amount), barMaxWidth: 22, itemStyle: { color: '#7aa2ff', borderRadius: [4, 4, 0, 0] } },
        { name: '毛利', type: 'line', yAxisIndex: 1, data: m.map((t: any) => t.profit), smooth: true, symbolSize: 6, lineStyle: { color: '#3a9d5d', width: 2 }, itemStyle: { color: '#3a9d5d' } }
      ]
    })
    charts.push(c)
  }

  // 品类销售占比
  if (cateEl.value) {
    const c = echarts.init(cateEl.value)
    c.setOption({
      color: ['#2b6cf6', '#5b8cff', '#7aa2ff', '#a9c1ff', '#3a9d5d', '#e6a23c', '#d64545', '#909399'],
      tooltip: { trigger: 'item', formatter: (p: any) => `${p.name}<br/>¥${fmt(p.value)}（${p.percent}%）` },
      legend: { bottom: 0, type: 'scroll', icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#5b6475', fontSize: 12 } },
      series: [{
        type: 'pie', radius: ['50%', '70%'], center: ['50%', '44%'], label: { show: false },
        itemStyle: { borderColor: '#fff', borderWidth: 2 },
        data: (data.value.category_share || []).map((x: any) => ({ name: x.name, value: x.amount }))
      }]
    })
    charts.push(c)
  }

  // 收款进度
  if (pickEl.value) {
    const kpi = data.value.kpi || {}
    const total = kpi.sales_total || 0
    const received = kpi.received_total || 0
    const pct = total ? Math.round((received / total) * 100) : 0
    const c = echarts.init(pickEl.value)
    c.setOption({
      color: ['#2b6cf6', '#eef2fb'],
      title: {
        text: `${pct}%`, subtext: '回款率', left: 'center', top: '37%',
        textStyle: { fontSize: 26, fontWeight: 700, color: '#1f2937' },
        subtextStyle: { fontSize: 12, color: '#8a94a6' }
      },
      tooltip: { trigger: 'item', formatter: (p: any) => `${p.name}<br/>¥${fmt(p.value)}（${p.percent}%）` },
      legend: { bottom: 4, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { color: '#5b6475', fontSize: 12 } },
      series: [{
        type: 'pie', radius: ['58%', '76%'], center: ['50%', '45%'], label: { show: false },
        itemStyle: { borderColor: '#fff', borderWidth: 2 },
        data: [
          { name: '已收', value: received },
          { name: '未收', value: Math.max(0, kpi.unreceived ?? total - received) }
        ]
      }]
    })
    charts.push(c)
  }
}

onMounted(load)
</script>

<template>
  <div class="bd-page" v-loading="loading">
    <div class="bd-card ai-bar">
      <span class="ai-bar-label"><el-icon><MagicStick /></el-icon>AI 一键分析</span>
      <el-button size="small" type="primary" plain @click="openAi('diagnosis', 'AI 经营体检')">经营体检</el-button>
      <el-button size="small" plain @click="openAi('weekly_report', 'AI 周报生成')">生成周报</el-button>
      <el-button size="small" plain @click="openAi('monthly_report', 'AI 月报生成')">生成月报</el-button>
      <el-button size="small" plain @click="openAi('sales_forecast', 'AI 销售预测')">销售预测</el-button>
      <el-button size="small" plain @click="openAi('anomaly', 'AI 异常巡检')">异常巡检</el-button>
      <div class="spacer" />
      <span class="bd-muted ai-bar-hint">结论基于本机经营数据，不直接修改业务单据</span>
    </div>

    <div class="kpi-grid">
      <div class="kpi"><div class="label">本月销售额</div><div class="value">¥{{ fmt(data.kpi.month_sales) }}</div></div>
      <div class="kpi"><div class="label">累计销售额</div><div class="value">¥{{ fmt(data.kpi.sales_total) }}</div></div>
      <div class="kpi"><div class="label">未收款</div><div class="value danger">¥{{ fmt(data.kpi.unreceived) }}</div></div>
      <div class="kpi"><div class="label">库存金额</div><div class="value">¥{{ fmt(data.kpi.stock_value) }}</div></div>
      <div class="kpi"><div class="label">客户 / 商品</div><div class="value">{{ data.kpi.customers }} / {{ data.kpi.products }}</div></div>
      <div class="kpi"><div class="label">库存预警</div><div class="value" :class="{ warn: data.kpi.low_stock > 0 }">{{ data.kpi.low_stock }} 项</div></div>
    </div>

    <div class="grid2">
      <div class="bd-card">
        <div class="bd-card-title">月度销售趋势</div>
        <div ref="trendEl" style="height: 250px"></div>
      </div>
      <div class="bd-card">
        <div class="bd-card-title">客户销售排行</div>
        <div ref="custEl" style="height: 250px"></div>
      </div>
    </div>

    <div class="grid3">
      <div class="bd-card">
        <div class="bd-card-title">销售与毛利趋势<span class="bd-muted">毛利按当前进价估算</span></div>
        <div ref="marginEl" style="height: 230px"></div>
      </div>
      <div class="bd-card">
        <div class="bd-card-title">品类销售占比</div>
        <div ref="cateEl" style="height: 230px"></div>
      </div>
      <div class="bd-card">
        <div class="bd-card-title">收款进度</div>
        <div ref="pickEl" style="height: 230px"></div>
      </div>
    </div>

    <div class="grid2">
      <div class="bd-card">
        <div class="bd-card-title">待收款订单<span class="bd-muted">共 {{ data.receivables.length }} 笔</span></div>
        <el-table :data="data.receivables" size="small" height="240">
          <el-table-column prop="order_no" label="单号" width="150" />
          <el-table-column prop="customer_name" label="客户" show-overflow-tooltip />
          <el-table-column prop="order_date" label="日期" width="100" />
          <el-table-column label="未收" width="110" align="right">
            <template #default="{ row }"><span style="color: #d64545">¥{{ fmt(row.unreceived) }}</span></template>
          </el-table-column>
        </el-table>
      </div>
      <div class="bd-card">
        <div class="bd-card-title">热销商品</div>
        <el-table :data="data.top_products" size="small" height="240">
          <el-table-column prop="name" label="商品" show-overflow-tooltip />
          <el-table-column prop="qty" label="销量" width="80" align="right" />
          <el-table-column label="销售额" width="120" align="right">
            <template #default="{ row }">¥{{ fmt(row.amount) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <AiRunDialog v-model="aiDialog.show" :scene="aiDialog.scene" :title="aiDialog.title" :user-input="aiDialog.input" />
  </div>
</template>

<style scoped>
.grid2 { display: grid; grid-template-columns: 1.25fr 1fr; gap: 14px; }
.grid3 { display: grid; grid-template-columns: 1.3fr 1fr 0.8fr; gap: 14px; }
.ai-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.ai-bar-label { display: inline-flex; align-items: center; gap: 5px; font-weight: 600; font-size: 13.5px; margin-right: 4px; }
.ai-bar-hint { font-size: 12px; }
</style>
