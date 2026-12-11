<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { IntakeApi, ProductApi } from '@/api'

interface Row {
  name: string
  product_id: number | null
  matched_name: string
  stock: number | null
  unit: string
  qty: number
  unit_price: number
}

const products = ref<any[]>([])
const loading = ref(false)
const result = ref<{ supplier: string; date: string; total: number; items: Row[]; problems: string[] } | null>(null)
const rows = ref<Row[]>([])
const preview = ref('')
const applying = ref(false)
const form = reactive({ supplier: '', update_price: false })

onMounted(async () => {
  products.value = await ProductApi.options()
})

/** 图片先本地预览，再上传识别 */
async function onFile(f: any) {
  const raw: File = f.raw
  if (!raw) return
  preview.value = URL.createObjectURL(raw)
  result.value = null
  rows.value = []
  loading.value = true
  try {
    const res: any = await IntakeApi.parse(raw)
    result.value = res
    form.supplier = res.supplier || ''
    rows.value = res.items
  } finally {
    loading.value = false
  }
}

/** 手动换绑商品：以选中项的名字/单位/库存为准 */
function onSelect(row: Row, pid: number) {
  const p = products.value.find((x) => x.id === pid)
  row.product_id = pid
  if (p) {
    row.matched_name = p.name
    row.unit = p.unit
    row.stock = p.stock
  }
}

function removeRow(i: number) {
  rows.value.splice(i, 1)
}

const missing = () => rows.value.filter((r) => !r.product_id).length
const qtyTotal = () => rows.value.reduce((s, r) => s + (r.qty || 0), 0)

async function apply() {
  if (!rows.value.length) return ElMessage.warning('没有可入库的明细')
  if (missing()) return ElMessage.warning(`还有 ${missing()} 行未匹配商品，请先选择`)
  if (rows.value.some((r) => r.qty <= 0)) return ElMessage.warning('数量必须大于 0')
  applying.value = true
  try {
    const res: any = await IntakeApi.apply({
      supplier: form.supplier,
      update_price: form.update_price,
      items: rows.value.map((r) => ({ product_id: r.product_id, qty: r.qty, unit_price: r.unit_price }))
    })
    ElMessage.success(`已入库 ${res.count} 个商品，共 ${res.total_qty} 件`)
    result.value = null
    rows.value = []
    preview.value = ''
  } finally {
    applying.value = false
  }
}

const money = (n: number) => '¥' + (n ?? 0).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
</script>

<template>
  <div class="bd-page">
    <div class="bd-card">
      <div class="bd-card-title">单据识别入库<span class="bd-muted">拍照或截图进货单，AI 抽取明细，确认后入库</span></div>
      <div class="intake">
        <el-upload drag :show-file-list="false" accept="image/*" :auto-upload="false" :on-change="onFile">
          <div v-loading="loading" class="drop">
            <img v-if="preview" :src="preview" class="preview" />
            <template v-else>
              <el-icon class="drop-icon"><UploadFilled /></el-icon>
              <div class="drop-text">点击或拖拽单据图片到这里</div>
              <div class="bd-muted">支持 JPG / PNG，单张 8MB 以内</div>
            </template>
          </div>
        </el-upload>

        <div class="side">
          <p class="bd-muted" style="margin-top: 0">
            模型只负责「看懂」单据：识别商品、数量、单价。要不要入库、入多少，由你确认。
            识别不准的可以手动改选商品。
          </p>
          <el-alert
            v-for="p in result?.problems || []"
            :key="p"
            :title="p"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 6px"
          />
          <el-form label-width="72px" style="margin-top: 6px">
            <el-form-item label="供应商"><el-input v-model="form.supplier" placeholder="选填" /></el-form-item>
            <el-form-item label="更新进价">
              <el-switch v-model="form.update_price" />
              <span class="bd-muted" style="margin-left: 8px">按单据单价覆盖商品进价</span>
            </el-form-item>
          </el-form>
        </div>
      </div>
    </div>

    <div v-if="result" class="bd-card" style="padding: 0">
      <div style="padding: 14px 18px; display: flex; align-items: center; gap: 16px">
        <span style="font-weight: 600">识别结果</span>
        <span class="bd-muted">共 {{ rows.length }} 行 · {{ qtyTotal() }} 件</span>
        <span v-if="result.total" class="bd-muted">单据金额 {{ money(result.total) }}</span>
        <span v-if="result.date" class="bd-muted">日期 {{ result.date }}</span>
        <span v-if="missing()" style="color: #e67700">{{ missing() }} 行未匹配商品</span>
        <div style="flex: 1" />
        <el-button :loading="applying" type="primary" @click="apply">确认入库</el-button>
      </div>
      <el-table :data="rows" size="small" border>
        <el-table-column label="单据名称" prop="name" min-width="150" show-overflow-tooltip />
        <el-table-column label="匹配商品" min-width="190">
          <template #default="{ row }">
            <el-select
              :model-value="row.product_id"
              filterable
              placeholder="选择商品"
              style="width: 100%"
              @update:model-value="(v: number) => onSelect(row, v)"
            >
              <el-option v-for="p in products" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="当前库存" width="90" align="right">
          <template #default="{ row }">{{ row.stock ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="数量" width="130">
          <template #default="{ row }">
            <el-input-number v-model="row.qty" :min="1" size="small" style="width: 100%" />
          </template>
        </el-table-column>
        <el-table-column prop="unit" label="单位" width="64" align="center" />
        <el-table-column label="单价" width="120">
          <template #default="{ row }">
            <el-input-number v-model="row.unit_price" :min="0" :precision="2" size="small" style="width: 100%" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="70" align="center">
          <template #default="{ $index }">
            <el-button link type="danger" size="small" @click="removeRow($index)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.intake { display: flex; gap: 18px; }
.intake :deep(.el-upload) { width: 340px; }
.intake :deep(.el-upload-dragger) { padding: 0; width: 340px; height: 220px; overflow: hidden; }
.drop { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; }
.drop-icon { font-size: 42px; color: var(--bd-muted); }
.drop-text { font-size: 14px; color: #4b5563; }
.preview { width: 100%; height: 100%; object-fit: contain; background: #f7f8fb; }
.side { flex: 1; min-width: 0; display: flex; flex-direction: column; }
</style>
