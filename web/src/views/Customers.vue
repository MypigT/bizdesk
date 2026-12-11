<script setup lang="ts">
import { onMounted, reactive, ref, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as echarts from 'echarts'
import { CustomerApi } from '@/api'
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
const query = reactive({ keyword: '', page: 1, size: 20 })

const oweEl = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

const dialog = reactive({ show: false, id: 0 as number | null, form: {} as any })

const emptyForm = () => ({
  name: '', contact: '', phone: '', region: '', credit_limit: 0, status: 0, remark: ''
})

async function load() {
  loading.value = true
  try {
    const res = await CustomerApi.page({ ...query })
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
  if (!dialog.form.name?.trim()) return ElMessage.warning('请填写客户名称')
  const payload = { ...dialog.form }
  delete payload.id
  delete payload.owe
  if (dialog.id) await CustomerApi.update(dialog.id, payload)
  else await CustomerApi.create(payload)
  ElMessage.success('保存成功')
  dialog.show = false
  load()
}

async function remove(row: any) {
  await ElMessageBox.confirm(`确定删除客户「${row.name}」？`, '提示', { type: 'warning' })
  await CustomerApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

async function loadStats() {
  const rows = (await CustomerApi.stats()) as any[]
  await nextTick()
  if (!oweEl.value) return
  chart?.dispose()
  chart = echarts.init(oweEl.value)
  const top = [...rows].reverse()
  chart.setOption({
    grid: { left: 100, right: 60, top: 10, bottom: 20 },
    tooltip: {
      formatter: (p: any) => {
        const r = top[p.dataIndex]
        return `${r.name}<br/>欠款 ¥${fmt(r.owe)}<br/>授信 ¥${fmt(r.credit_limit)}<br/>累计销售 ¥${fmt(r.total_sales)}`
      }
    },
    xAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { show: false } },
    yAxis: { type: 'category', data: top.map((x) => x.name), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#5b6475', width: 92, overflow: 'truncate' } },
    series: [{
      type: 'bar', data: top.map((x) => x.owe), barMaxWidth: 14,
      itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [{ offset: 0, color: '#f2a6a6' }, { offset: 1, color: '#d64545' }]), borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: 'right', formatter: (p: any) => `¥${fmt(p.value)}`, color: '#8a94a6', fontSize: 11 }
    }]
  })
}

const fmt = (n: number) => (n ?? 0).toLocaleString('zh-CN', { maximumFractionDigits: 0 })

const useRate = (row: any) =>
  row.credit_limit > 0 ? Math.min(100, Math.round((row.owe / row.credit_limit) * 100)) : 0

onMounted(() => {
  load()
  loadStats()
})
</script>

<template>
  <div class="bd-page">
    <div class="bd-card">
      <div class="bd-toolbar">
        <el-input
          v-model="query.keyword"
          placeholder="搜索客户名称 / 联系人 / 电话"
          style="width: 260px"
          clearable
          :prefix-icon="'Search'"
          @keyup.enter="query.page = 1; load()"
          @clear="query.page = 1; load()"
        />
        <el-button type="primary" @click="query.page = 1; load()">查询</el-button>
        <div class="spacer" />
        <el-button size="small" plain @click="openAi('collection', 'AI 欠款催收话术')">
          <el-icon><Phone /></el-icon>批量催款
        </el-button>
        <el-button size="small" plain @click="openAi('customer_profile', 'AI 客户价值分析')">
          <el-icon><UserFilled /></el-icon>客户分层
        </el-button>
        <el-button type="primary" plain @click="openCreate">
          <el-icon><Plus /></el-icon>新增客户
        </el-button>
      </div>
    </div>

    <div class="bd-card">
      <div class="bd-card-title">客户欠款排行<span class="bd-muted">悬停查看授信与累计销售</span></div>
      <div ref="oweEl" style="height: 230px"></div>
    </div>

    <div class="bd-card" style="padding: 0">
      <el-table :data="list" v-loading="loading" style="width: 100%">
        <el-table-column prop="name" label="客户名称" min-width="200" show-overflow-tooltip />
        <el-table-column prop="contact" label="联系人" width="110" />
        <el-table-column prop="phone" label="电话" width="130" />
        <el-table-column prop="region" label="地区" width="110" />
        <el-table-column label="授信额度" width="120" align="right">
          <template #default="{ row }">¥{{ row.credit_limit.toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="欠款" width="120" align="right">
          <template #default="{ row }">
            <span :style="{ color: row.owe > 0 ? '#d64545' : 'inherit' }">¥{{ row.owe.toLocaleString() }}</span>
          </template>
        </el-table-column>
        <el-table-column label="授信使用率" width="150">
          <template #default="{ row }">
            <el-progress
              v-if="row.credit_limit > 0"
              :percentage="useRate(row)"
              :status="row.owe > row.credit_limit ? 'exception' : undefined"
              :stroke-width="8"
              :format="(p: number) => `${p}%`"
            />
            <span v-else class="bd-muted">未授信</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 0 ? 'success' : 'info'" size="small">
              {{ row.status === 0 ? '正常' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip />
        <el-table-column label="操作" width="270" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openAi('customer_profile', `AI 画像 · ${row.name}`, row.name)">AI 画像</el-button>
            <el-button link type="primary" size="small" @click="openAi('followup', `AI 跟进 · ${row.name}`, row.name)">跟进话术</el-button>
            <el-button link type="warning" size="small" @click="openAi('collection', `AI 催款 · ${row.name}`, row.name)">催款</el-button>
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

    <el-dialog v-model="dialog.show" :title="dialog.id ? '编辑客户' : '新增客户'" width="520px">
      <el-form label-width="86px">
        <el-form-item label="客户名称" required>
          <el-input v-model="dialog.form.name" placeholder="公司全称" />
        </el-form-item>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px">
          <el-form-item label="联系人"><el-input v-model="dialog.form.contact" /></el-form-item>
          <el-form-item label="电话"><el-input v-model="dialog.form.phone" /></el-form-item>
          <el-form-item label="地区"><el-input v-model="dialog.form.region" /></el-form-item>
          <el-form-item label="授信额度">
            <el-input-number v-model="dialog.form.credit_limit" :min="0" :step="10000" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="状态">
          <el-radio-group v-model="dialog.form.status">
            <el-radio :value="0">正常</el-radio>
            <el-radio :value="1">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="dialog.form.remark" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.show = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <AiRunDialog v-model="aiDialog.show" :scene="aiDialog.scene" :title="aiDialog.title" :user-input="aiDialog.input" />
  </div>
</template>
