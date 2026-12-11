<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CustomerApi, OrderApi, ProductApi } from '@/api'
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
const query = reactive({ keyword: '', status: '', page: 1, size: 20 })

const customers = ref<any[]>([])
const products = ref<any[]>([])

const createDialog = reactive({ show: false, customer_id: null as number | null, order_date: '', remark: '', items: [] as any[] })
const detail = reactive({ show: false, row: {} as any })
const payDialog = reactive({ show: false, row: {} as any, amount: 0 })

const statusType: Record<string, string> = { pending: 'warning', paid: 'success', cancelled: 'info' }
const statusText: Record<string, string> = { pending: '待收款', paid: '已结清', cancelled: '已取消' }

const createTotal = computed(() => createDialog.items.reduce((s, i) => s + (i.qty || 0) * (i.price || 0), 0))

async function load() {
  loading.value = true
  try {
    const res = await OrderApi.page({ ...query })
    list.value = res.items
    total.value = res.total
  } finally {
    loading.value = false
  }
}

async function openCreate() {
  const [c, p] = await Promise.all([CustomerApi.page({ page: 1, size: 200 }), ProductApi.options()])
  customers.value = c.items.filter((x: any) => x.status === 0)
  products.value = p
  createDialog.customer_id = null
  createDialog.order_date = new Date().toISOString().slice(0, 10)
  createDialog.remark = ''
  createDialog.items = []
  addItem()
  createDialog.show = true
}

function addItem() {
  createDialog.items.push({ product_id: null, qty: 1, price: 0, unit: '' })
}

function onProductChange(item: any) {
  const p = products.value.find((x) => x.id === item.product_id)
  if (p) {
    item.price = p.sale_price
    item.unit = p.unit
    item.stock = p.stock
  }
}

function removeItem(idx: number) {
  createDialog.items.splice(idx, 1)
}

async function submitCreate() {
  if (!createDialog.customer_id) return ElMessage.warning('请选择客户')
  const items = createDialog.items.filter((i) => i.product_id && i.qty > 0)
  if (!items.length) return ElMessage.warning('请至少添加一条商品明细')
  for (const i of items) {
    const p = products.value.find((x) => x.id === i.product_id)
    if (p && i.qty > p.stock) return ElMessage.error(`「${p.name}」库存不足，仅剩 ${p.stock}`)
  }
  const res: any = await OrderApi.create({
    customer_id: createDialog.customer_id,
    order_date: createDialog.order_date,
    remark: createDialog.remark,
    items: items.map((i) => ({ product_id: i.product_id, qty: i.qty, price: i.price }))
  })
  ElMessage.success(`开单成功：${res.order_no}`)
  createDialog.show = false
  load()
}

async function openDetail(row: any) {
  detail.row = await OrderApi.detail(row.id)
  detail.show = true
}

function openPay(row: any) {
  payDialog.row = row
  payDialog.amount = Math.round((row.total_amount - row.received) * 100) / 100
  payDialog.show = true
}

async function submitPay() {
  await OrderApi.pay(payDialog.row.id, payDialog.amount)
  ElMessage.success('收款已登记')
  payDialog.show = false
  load()
}

async function cancelOrder(row: any) {
  await ElMessageBox.confirm(`确定取消销售单 ${row.order_no}？库存将退回。`, '提示', { type: 'warning' })
  await OrderApi.cancel(row.id)
  ElMessage.success('订单已取消')
  load()
}

const money = (n: number) => '¥' + (n ?? 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

onMounted(load)
</script>

<template>
  <div class="bd-page">
    <div class="bd-card">
      <div class="bd-toolbar">
        <el-input
          v-model="query.keyword"
          placeholder="搜索单号 / 客户"
          style="width: 220px"
          clearable
          :prefix-icon="'Search'"
          @keyup.enter="query.page = 1; load()"
          @clear="query.page = 1; load()"
        />
        <el-select v-model="query.status" placeholder="全部状态" clearable style="width: 130px" @change="query.page = 1; load()">
          <el-option label="待收款" value="pending" />
          <el-option label="已结清" value="paid" />
          <el-option label="已取消" value="cancelled" />
        </el-select>
        <el-button type="primary" @click="query.page = 1; load()">查询</el-button>
        <div class="spacer" />
        <el-button size="small" plain @click="openAi('anomaly', 'AI 订单异常巡检')">
          <el-icon><WarningFilled /></el-icon>异常巡检
        </el-button>
        <el-button size="small" plain @click="openAi('collection', 'AI 批量催款话术')">
          <el-icon><Phone /></el-icon>催款话术
        </el-button>
        <el-button size="small" plain @click="openAi('weekly_report', 'AI 销售周报')">
          <el-icon><Document /></el-icon>销售周报
        </el-button>
        <el-button type="primary" plain @click="openCreate"><el-icon><Plus /></el-icon>开销售单</el-button>
      </div>
    </div>

    <div class="bd-card" style="padding: 0">
      <el-table :data="list" v-loading="loading" style="width: 100%">
        <el-table-column prop="order_no" label="单号" width="170" />
        <el-table-column prop="customer_name" label="客户" min-width="180" show-overflow-tooltip />
        <el-table-column prop="order_date" label="日期" width="110" />
        <el-table-column label="金额" width="120" align="right">
          <template #default="{ row }">{{ money(row.total_amount) }}</template>
        </el-table-column>
        <el-table-column label="已收" width="120" align="right">
          <template #default="{ row }">{{ money(row.received) }}</template>
        </el-table-column>
        <el-table-column label="未收" width="120" align="right">
          <template #default="{ row }">
            <span :style="{ color: row.total_amount - row.received > 0 ? '#d64545' : 'inherit' }">
              {{ money(row.total_amount - row.received) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="96" align="center">
          <template #default="{ row }">
            <el-tag :type="statusType[row.status] as any" size="small">{{ statusText[row.status] }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_by" label="开单人" width="96" />
        <el-table-column label="操作" width="260" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openAi('anomaly', `AI 巡检 · ${row.order_no}`, row.order_no)">AI 巡检</el-button>
            <el-button link type="warning" size="small" @click="openAi('collection', `AI 催款 · ${row.customer_name}`, row.customer_name)">AI 催款</el-button>
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="row.status === 'pending'" link type="success" size="small" @click="openPay(row)">收款</el-button>
            <el-button v-if="row.status === 'pending'" link type="danger" size="small" @click="cancelOrder(row)">取消</el-button>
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

    <!-- 开单 -->
    <el-dialog v-model="createDialog.show" title="开销售单" width="820px" top="6vh">
      <el-form label-width="76px">
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px">
          <el-form-item label="客户" required>
            <el-select v-model="createDialog.customer_id" filterable placeholder="选择客户" style="width: 100%">
              <el-option v-for="c in customers" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="日期">
            <el-date-picker v-model="createDialog.order_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
        </div>

        <div class="detail-block">
          <div class="detail-head">
            <span class="detail-label">商品明细</span>
            <span class="col-hint">商品</span>
            <span class="col-hint" style="width: 108px">数量</span>
            <span class="col-hint" style="width: 132px">单价</span>
            <span class="col-hint" style="width: 100px; text-align: right">金额</span>
            <span style="width: 32px"></span>
          </div>

          <div v-for="(item, idx) in createDialog.items" :key="idx" class="item-row">
            <el-select
              v-model="item.product_id"
              filterable
              placeholder="选择商品"
              style="flex: 1"
              @change="onProductChange(item)"
            >
              <el-option
                v-for="p in products"
                :key="p.id"
                :label="`${p.name}（库存 ${p.stock}）`"
                :value="p.id"
              />
            </el-select>
            <el-input-number v-model="item.qty" :min="1" :controls="false" style="width: 108px" />
            <el-input-number v-model="item.price" :min="0" :precision="2" :controls="false" style="width: 132px" />
            <span class="line-amount" style="width: 100px">{{ money((item.qty || 0) * (item.price || 0)) }}</span>
            <el-button
              link
              type="danger"
              style="width: 32px"
              :disabled="createDialog.items.length <= 1"
              @click="removeItem(idx)"
            >
              <el-icon><Delete /></el-icon>
            </el-button>
          </div>

          <el-button link type="primary" style="margin-left: 76px" @click="addItem">
            <el-icon><Plus /></el-icon>添加一行
          </el-button>
        </div>

        <el-form-item label="备注" style="margin-top: 8px">
          <el-input v-model="createDialog.remark" placeholder="选填，如：月结、急单" />
        </el-form-item>
        <div class="total-line">合计：<strong>{{ money(createTotal) }}</strong></div>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.show = false">取消</el-button>
        <el-button type="primary" @click="submitCreate">确认开单</el-button>
      </template>
    </el-dialog>

    <!-- 详情 -->
    <el-dialog v-model="detail.show" title="销售单详情" width="700px">
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="单号">{{ detail.row.order_no }}</el-descriptions-item>
        <el-descriptions-item label="客户">{{ detail.row.customer_name }}</el-descriptions-item>
        <el-descriptions-item label="日期">{{ detail.row.order_date }}</el-descriptions-item>
        <el-descriptions-item label="金额">{{ money(detail.row.total_amount) }}</el-descriptions-item>
        <el-descriptions-item label="已收">{{ money(detail.row.received) }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ statusText[detail.row.status] }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="detail.row.items" size="small" style="margin-top: 14px" border>
        <el-table-column prop="sku" label="SKU" width="110" />
        <el-table-column prop="product_name" label="商品" />
        <el-table-column prop="qty" label="数量" width="80" align="right" />
        <el-table-column label="单价" width="100" align="right">
          <template #default="{ row }">{{ money(row.price) }}</template>
        </el-table-column>
        <el-table-column label="金额" width="110" align="right">
          <template #default="{ row }">{{ money(row.amount) }}</template>
        </el-table-column>
      </el-table>
      <div v-if="detail.row.remark" class="bd-muted" style="margin-top: 10px">备注：{{ detail.row.remark }}</div>
    </el-dialog>

    <!-- 收款 -->
    <el-dialog v-model="payDialog.show" title="登记收款" width="420px">
      <el-form label-width="86px">
        <el-form-item label="单号">{{ payDialog.row.order_no }}</el-form-item>
        <el-form-item label="应收">
          <strong>{{ money(payDialog.row.total_amount - payDialog.row.received) }}</strong>
        </el-form-item>
        <el-form-item label="本次收款">
          <el-input-number v-model="payDialog.amount" :min="0.01" :precision="2" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="payDialog.show = false">取消</el-button>
        <el-button type="primary" @click="submitPay">确认收款</el-button>
      </template>
    </el-dialog>

    <AiRunDialog v-model="aiDialog.show" :scene="aiDialog.scene" :title="aiDialog.title" :user-input="aiDialog.input" />
  </div>
</template>

<style scoped>
.detail-block { padding: 0 0 4px; }
.detail-head { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.detail-label { width: 76px; text-align: right; padding-right: 12px; font-size: 14px; color: #606266; flex-shrink: 0; }
.col-hint { font-size: 12px; color: var(--bd-muted); flex: 1; }
.item-row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; padding-left: 76px; }
.line-amount { text-align: right; font-size: 13px; color: #5b6475; flex-shrink: 0; }
.total-line { text-align: right; padding: 8px 4px 0; font-size: 14px; }
.total-line strong { font-size: 20px; color: var(--bd-primary); }
</style>
