<script setup lang="ts">
import { computed, onMounted, ref, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { AiApi } from '@/api'
import { streamPost } from '@/api/sse'
import { renderMarkdown } from '@/utils/markdown'
import ChatChart from '@/components/ChatChart.vue'

interface DraftOrder {
  customer_name: string
  order_date: string
  remark: string
  total_amount: number
  items: { sku: string; name: string; unit: string; qty: number; price: number; amount: number; stock: number }[]
  problems: string[]
}

interface DraftPayment {
  customer_name: string
  order_no: string
  order_date: string
  amount: number
  receivable: number
  total_amount: number
  received: number
  problems: string[]
}

interface OrderDraft {
  action_id: number
  kind?: 'create_order' | 'record_payment'
  summary: string
  draft: any
  problems: string[]
  status?: 'pending' | 'done'
  orderNo?: string
}

interface Msg {
  role: 'user' | 'assistant'
  content: string
  sql?: string
  reason?: string
  rows?: any[]
  columns?: string[]
  restock?: any
  credit?: any[]
  error?: string
  streaming?: boolean
  draft?: OrderDraft
}

const sessions = ref<any[]>([])
const sessionId = ref<number | null>(null)
const msgs = ref<Msg[]>([])
const input = ref('')
const sending = ref(false)
const listEl = ref<HTMLDivElement>()
const sessionFilter = ref('')
let abort: AbortController | null = null

const presetGroups = [
  {
    name: '问数',
    items: [
      '本月销售额多少？跟上月比怎么样',
      '哪些客户欠款最多？分别欠多少',
      '库存低于预警线的商品有哪些',
      '帮我看下最近的经营状况'
    ]
  },
  {
    name: '补货与风险',
    items: [
      '该补哪些货？按紧急度说',
      '哪些客户授信快超了？'
    ]
  },
  {
    name: '开单与收款',
    items: [
      '给杭州宏远五金开单，不锈钢螺丝100盒',
      '杭州宏远五金付了 1000 元，登记一下'
    ]
  },
  {
    name: '话术',
    items: [
      '帮我写一条催款话术，语气客气点',
      '写一段周报，说下本周销量和库存情况'
    ]
  }
]

const filteredSessions = computed(() => {
  const k = sessionFilter.value.trim()
  return k ? sessions.value.filter((s) => (s.title || '').includes(k)) : sessions.value
})

const router = useRouter()

onMounted(async () => {
  sessions.value = await AiApi.sessions()
})

async function loadSession(id: number) {
  sessionId.value = id
  const rows = await AiApi.history(id)
  msgs.value = rows.map((r: any) => {
    let meta: any = {}
    try {
      meta = JSON.parse(r.meta || '{}')
    } catch {
      /* ignore */
    }
    const traces = meta.traces || []
    const sqlTrace = traces.find((t: any) => t.event === 'sql')?.data
    const actionTrace = traces.find((t: any) => t.event === 'action')?.data
    const restockTrace = traces.find((t: any) => t.event === 'restock')?.data
    const creditTrace = traces.find((t: any) => t.event === 'credit')?.data
    return {
      role: r.role,
      content: r.content,
      sql: sqlTrace?.sql,
      reason: sqlTrace?.reason,
      rows: sqlTrace?.rows,
      columns: sqlTrace?.columns,
      restock: restockTrace,
      credit: creditTrace?.rows,
      draft: actionTrace?.action_id ? { ...actionTrace, status: 'pending' } : undefined
    }
  })
  await refreshActionStatus()
  scrollBottom()
}

/** 历史会话：只让仍处于 pending 的草稿可操作，其余标为已处理 */
async function refreshActionStatus() {
  if (!sessionId.value) return
  const pending = await AiApi.pendingActions(sessionId.value)
  const ids = new Set(pending.map((a: any) => a.id))
  for (const m of msgs.value) {
    if (m.draft) m.draft.status = ids.has(m.draft.action_id) ? 'pending' : 'done'
  }
}

function newSession() {
  sessionId.value = null
  msgs.value = []
}

async function renameSession(s: any) {
  const { value } = await ElMessageBox.prompt('新的会话名称', '重命名', {
    inputValue: s.title,
    inputValidator: (v) => !!v?.trim() || '名称不能为空'
  })
  await AiApi.renameSession(s.id, value.trim())
  s.title = value.trim()
  ElMessage.success('已重命名')
}

async function delSession(id: number) {
  await ElMessageBox.confirm('删除该会话？', '提示', { type: 'warning' })
  await AiApi.removeSession(id)
  sessions.value = sessions.value.filter((s) => s.id !== id)
  if (sessionId.value === id) newSession()
}

async function scrollBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

async function send(text?: string) {
  const q = (text ?? input.value).trim()
  if (!q || sending.value) return
  input.value = ''
  sending.value = true

  msgs.value.push({ role: 'user', content: q })
  const reply: Msg = { role: 'assistant', content: '', streaming: true }
  msgs.value.push(reply)
  scrollBottom()

  abort = new AbortController()
  try {
    await streamPost(
      '/api/ai/ask',
      { question: q, session_id: sessionId.value },
      (e) => {
        if (e.event === 'session') {
          sessionId.value = e.data.session_id
          if (!sessions.value.some((s) => s.id === e.data.session_id)) {
            sessions.value.unshift({ id: e.data.session_id, title: q.slice(0, 20), msg_count: 0 })
          }
        } else if (e.event === 'delta') {
          reply.content += e.data
        } else if (e.event === 'sql') {
          reply.sql = e.data.sql
          reply.reason = e.data.reason
          reply.rows = e.data.rows
          reply.columns = e.data.columns
        } else if (e.event === 'restock') {
          reply.restock = e.data
        } else if (e.event === 'credit') {
          reply.credit = e.data.rows
        } else if (e.event === 'action') {
          reply.draft = { ...e.data, status: 'pending' }
        } else if (e.event === 'error') {
          reply.error = e.data.message
        }
        scrollBottom()
      },
      abort.signal
    )
  } catch (err: any) {
    if (err.name !== 'AbortError') reply.error = err.message || '请求失败'
  } finally {
    reply.streaming = false
    sending.value = false
  }
}

function stop() {
  abort?.abort()
  sending.value = false
}

function copySql(sql: string) {
  navigator.clipboard.writeText(sql)
  ElMessage.success('SQL 已复制')
}

async function confirmDraft(msg: Msg) {
  const d = msg.draft!
  try {
    const res: any = await AiApi.confirmAction(d.action_id)
    d.status = 'done'
    d.orderNo = res?.result?.order_no || d.draft.order_no
    ElMessage.success(d.kind === 'record_payment' ? '收款已登记' : `开单成功：${d.orderNo}`)
  } catch (e: any) {
    // 失败时保留卡片，让用户看到原因后自行决定
    ElMessage.error(e?.message || '操作失败')
  }
}

async function rejectDraft(msg: Msg) {
  const d = msg.draft!
  await AiApi.rejectAction(d.action_id)
  d.status = 'done'
  d.problems = [...d.problems, '已取消']
  ElMessage.info('已取消该草稿')
}

const fmtCell = (v: any) => (typeof v === 'number' ? v.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) : v ?? '')

const money = (n: number) =>
  '¥' + (n ?? 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const escapeText = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>')
</script>

<template>
  <div class="assistant">
    <aside class="sessions">
      <el-button type="primary" style="width: 100%; margin-bottom: 12px" @click="newSession">
        <el-icon><Plus /></el-icon>新建对话
      </el-button>
      <el-input
        v-model="sessionFilter"
        placeholder="搜索会话"
        size="small"
        clearable
        style="margin-bottom: 10px"
      />
      <div class="sess-list">
        <div
          v-for="s in filteredSessions"
          :key="s.id"
          class="sess"
          :class="{ active: s.id === sessionId }"
          @click="loadSession(s.id)"
        >
          <span class="title">{{ s.title }}</span>
          <el-icon class="del" @click.stop="renameSession(s)"><EditPen /></el-icon>
          <el-icon class="del" @click.stop="delSession(s.id)"><Delete /></el-icon>
        </div>
        <div v-if="!sessions.length" class="bd-muted" style="padding: 8px">暂无历史会话</div>
        <div v-else-if="!filteredSessions.length" class="bd-muted" style="padding: 8px">没有匹配的会话</div>
      </div>
    </aside>

    <section class="chat">
      <div ref="listEl" class="list">
        <div v-if="!msgs.length" class="empty">
          <h2>今天想了解点什么？</h2>
          <p>我可以直接查你的销售、库存、客户欠款数据，也可以帮你补货、收款、写话术。</p>
          <div class="presets">
            <template v-for="g in presetGroups" :key="g.name">
              <div class="preset-group">
                <div class="preset-label">{{ g.name }}</div>
                <div class="preset-row">
                  <div v-for="p in g.items" :key="p" class="preset" @click="send(p)">{{ p }}</div>
                </div>
              </div>
            </template>
          </div>
          <div class="quick" @click="router.push('/intake')">
            <el-icon><Camera /></el-icon>拍张进货单，让 AI 帮你入库
          </div>
          <div class="quick-row">
            <div class="quick" @click="router.push({ path: '/ai-tools', query: { scene: 'diagnosis' } })">
              <el-icon><DataAnalysis /></el-icon>AI 经营体检
            </div>
            <div class="quick" @click="router.push({ path: '/ai-tools', query: { scene: 'collection' } })">
              <el-icon><Phone /></el-icon>AI 催款话术
            </div>
            <div class="quick" @click="router.push({ path: '/ai-tools', query: { scene: 'product_copy' } })">
              <el-icon><Goods /></el-icon>AI 商品卖点
            </div>
            <div class="quick" @click="router.push('/ai-tools')">
              <el-icon><MagicStick /></el-icon>查看全部 AI 工具
            </div>
          </div>
        </div>

        <div v-for="(m, i) in msgs" :key="i" class="msg" :class="m.role">
          <div class="avatar">{{ m.role === 'user' ? '我' : 'AI' }}</div>
          <div class="body">
            <div v-if="m.content" class="text" :class="{ md: m.role === 'assistant' }" v-html="m.role === 'assistant' ? renderMarkdown(m.content) : escapeText(m.content)"></div>
            <span v-if="m.streaming && !m.content" class="typing">思考中…</span>

            <el-collapse v-if="m.sql" class="trace">
              <el-collapse-item>
                <template #title>
                  <span class="trace-title">
                    <el-icon><Search /></el-icon>已查询业务数据
                    <span v-if="m.rows" class="bd-muted">{{ m.rows.length }} 行</span>
                  </span>
                </template>
                <div class="sql-box">
                  <div class="sql-head">
                    <span v-if="m.reason" class="bd-muted">{{ m.reason }}</span>
                    <el-button link size="small" @click="copySql(m.sql!)">复制 SQL</el-button>
                  </div>
                  <pre>{{ m.sql }}</pre>
                  <el-table v-if="m.rows?.length" :data="m.rows" size="small" max-height="220" border>
                    <el-table-column
                      v-for="c in m.columns"
                      :key="c"
                      :prop="c"
                      :label="c"
                      min-width="110"
                      show-overflow-tooltip
                    >
                      <template #default="{ row }">{{ fmtCell(row[c]) }}</template>
                    </el-table-column>
                  </el-table>
                  <ChatChart v-if="m.rows?.length && m.columns" :columns="m.columns" :rows="m.rows" />
                </div>
              </el-collapse-item>
            </el-collapse>

            <!-- 补货建议：规则算好的数字，直接展示 -->
            <div v-if="m.restock" class="data-card">
              <div class="data-head">
                <span class="data-title"><el-icon><Box /></el-icon>补货建议</span>
                <span class="bd-muted">
                  {{ m.restock.summary.count }} 项待补，紧急 {{ m.restock.summary.high }} 项，
                  预计占用 {{ money(m.restock.summary.total_cost) }}
                </span>
              </div>
              <el-table :data="m.restock.items" size="small" max-height="240" border>
                <el-table-column prop="name" label="商品" min-width="130" show-overflow-tooltip />
                <el-table-column label="紧急度" width="72" align="center">
                  <template #default="{ row }">
                    <el-tag :type="row.urgency === 'high' ? 'danger' : row.urgency === 'medium' ? 'warning' : 'info'" size="small">
                      {{ row.urgency === 'high' ? '紧急' : row.urgency === 'medium' ? '关注' : '可缓' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="stock" label="库存" width="68" align="right" />
                <el-table-column label="可用天数" width="80" align="right">
                  <template #default="{ row }">{{ row.days_left ?? '—' }}</template>
                </el-table-column>
                <el-table-column label="建议补货" width="84" align="right">
                  <template #default="{ row }">{{ row.suggest_qty }} {{ row.unit }}</template>
                </el-table-column>
                <el-table-column label="占用资金" width="96" align="right">
                  <template #default="{ row }">{{ money(row.cost) }}</template>
                </el-table-column>
              </el-table>
              <div class="data-foot">
                <span class="bd-muted">数字由规则算出，可复现、可审计</span>
                <el-button link type="primary" size="small" @click="router.push('/products')">去商品页处理</el-button>
              </div>
            </div>

            <!-- 客户授信风险 -->
            <div v-if="m.credit" class="data-card">
              <div class="data-head">
                <span class="data-title"><el-icon><Warning /></el-icon>客户欠款与授信</span>
              </div>
              <el-table :data="m.credit" size="small" max-height="240" border>
                <el-table-column prop="name" label="客户" min-width="150" show-overflow-tooltip />
                <el-table-column label="欠款" width="100" align="right">
                  <template #default="{ row }">
                    <span :style="{ color: row.owe > 0 ? '#d64545' : 'inherit' }">{{ money(row.owe) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="授信" width="100" align="right">
                  <template #default="{ row }">{{ money(row.credit_limit) }}</template>
                </el-table-column>
                <el-table-column label="使用率" width="120">
                  <template #default="{ row }">
                    <el-progress
                      v-if="row.usage !== null"
                      :percentage="Math.min(100, Math.round(row.usage))"
                      :status="row.usage > 100 ? 'exception' : undefined"
                      :stroke-width="7"
                      :format="(p: number) => `${p}%`"
                    />
                    <span v-else class="bd-muted">未授信</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>

            <!-- AI 草稿：确认后才真正落库 -->
            <div v-if="m.draft" class="draft-card" :class="{ done: m.draft.status !== 'pending' }">
              <div class="draft-head">
                <span class="draft-title">
                  <el-icon><DocumentAdd /></el-icon>
                  {{ m.draft.kind === 'record_payment' ? '收款草稿' : '销售单草稿' }}
                </span>
                <el-tag v-if="m.draft.status !== 'pending'" type="success" size="small">
                  {{ m.draft.kind === 'record_payment' ? '已收款' : m.draft.orderNo ? `已开单 ${m.draft.orderNo}` : '已处理' }}
                </el-tag>
                <el-tag v-else type="warning" size="small">待确认</el-tag>
              </div>

              <!-- 收款草稿 -->
              <template v-if="m.draft.kind === 'record_payment'">
                <el-descriptions :column="2" size="small" border>
                  <el-descriptions-item label="客户">{{ m.draft.draft.customer_name }}</el-descriptions-item>
                  <el-descriptions-item label="单号">{{ m.draft.draft.order_no }}</el-descriptions-item>
                  <el-descriptions-item label="本单应收">{{ money(m.draft.draft.receivable) }}</el-descriptions-item>
                  <el-descriptions-item label="本次收款">
                    <strong>{{ money(m.draft.draft.amount) }}</strong>
                  </el-descriptions-item>
                </el-descriptions>
              </template>

              <!-- 开单草稿 -->
              <template v-else>
                <div class="draft-meta">
                  <span>{{ m.draft.draft.customer_name }}</span>
                  <span class="bd-muted">{{ m.draft.draft.order_date }}</span>
                  <span v-if="m.draft.draft.remark" class="bd-muted">备注：{{ m.draft.draft.remark }}</span>
                </div>

                <el-table :data="m.draft.draft.items" size="small" border class="draft-table">
                  <el-table-column prop="name" label="商品" min-width="140" show-overflow-tooltip />
                  <el-table-column prop="qty" label="数量" width="70" align="right" />
                  <el-table-column prop="unit" label="单位" width="56" align="center" />
                  <el-table-column label="单价" width="90" align="right">
                    <template #default="{ row }">{{ money(row.price) }}</template>
                  </el-table-column>
                  <el-table-column label="金额" width="100" align="right">
                    <template #default="{ row }">{{ money(row.amount) }}</template>
                  </el-table-column>
                </el-table>
              </template>

              <el-alert
                v-for="p in m.draft.problems"
                :key="p"
                :title="p"
                type="warning"
                :closable="false"
                show-icon
                class="draft-problem"
              />

              <div class="draft-foot">
                <span>
                  {{ m.draft.kind === 'record_payment' ? '本次收款' : '合计' }}
                  <strong>{{ money(m.draft.kind === 'record_payment' ? m.draft.draft.amount : m.draft.draft.total_amount) }}</strong>
                </span>
                <div v-if="m.draft.status === 'pending'" class="draft-actions">
                  <el-button size="small" @click="rejectDraft(m)">取消</el-button>
                  <el-button
                    size="small"
                    type="primary"
                    :disabled="m.draft.problems.length > 0"
                    @click="confirmDraft(m)"
                  >
                    {{ m.draft.kind === 'record_payment' ? '确认收款' : '确认开单' }}
                  </el-button>
                </div>
              </div>
            </div>

            <el-alert v-if="m.error" :title="m.error" type="error" :closable="false" show-icon style="margin-top: 8px" />
          </div>
        </div>
      </div>

      <div class="composer">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          resize="none"
          placeholder="问点什么，例如：上个月哪个客户买得最多？"
          @keydown.enter.exact.prevent="send()"
        />
        <el-button v-if="sending" type="danger" plain @click="stop">停止</el-button>
        <el-button v-else type="primary" :disabled="!input.trim()" @click="send()">发送</el-button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.assistant { display: flex; height: 100%; background: var(--bd-bg); }

.sessions {
  width: 210px; flex-shrink: 0;
  background: #fff; border-right: 1px solid var(--bd-border);
  padding: 14px 10px; display: flex; flex-direction: column;
}
.sess-list { flex: 1; overflow: auto; }
.sess {
  display: flex; align-items: center; justify-content: space-between;
  padding: 9px 10px; border-radius: 7px; cursor: pointer;
  font-size: 13px; color: #4b5563;
}
.sess:hover { background: #f4f6fa; }
.sess.active { background: #eaf1ff; color: var(--bd-primary); font-weight: 500; }
.sess .title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sess .del { opacity: 0; font-size: 13px; }
.sess:hover .del { opacity: 0.6; }

.chat { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.list { flex: 1; overflow: auto; padding: 24px 8%; }

.empty { text-align: center; padding-top: 8vh; }
.empty h2 { font-size: 22px; margin: 0 0 8px; }
.empty p { color: var(--bd-muted); margin: 0 0 22px; }
.presets { display: flex; flex-direction: column; gap: 14px; max-width: 720px; margin: 0 auto; text-align: left; }
.preset-group { display: flex; flex-direction: column; gap: 7px; }
.preset-label { font-size: 12px; color: var(--bd-muted); padding-left: 2px; }
.preset-row { display: flex; flex-wrap: wrap; gap: 9px; }
.preset {
  padding: 9px 14px; background: #fff; border: 1px solid var(--bd-border);
  border-radius: 20px; font-size: 13px; cursor: pointer; color: #4b5563;
}
.preset:hover { border-color: var(--bd-primary); color: var(--bd-primary); }
.quick {
  display: inline-flex; align-items: center; gap: 6px;
  margin-top: 14px; padding: 8px 14px;
  font-size: 13px; color: var(--bd-primary); cursor: pointer;
  background: var(--bd-primary-soft); border-radius: 18px;
}
.quick:hover { background: var(--bd-primary-soft); filter: brightness(0.96); }
.quick-row { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 8px; }
.quick-row .quick { margin-top: 0; font-size: 12px; padding: 6px 12px; }

.msg { display: flex; gap: 11px; margin-bottom: 22px; }
.msg.user { flex-direction: row-reverse; }
.avatar {
  width: 30px; height: 30px; border-radius: 8px; flex-shrink: 0;
  display: grid; place-items: center; font-size: 12px; font-weight: 600;
  background: #eef1f6; color: #5b6475;
}
.msg.assistant .avatar { background: var(--bd-primary); color: #fff; }
.body { max-width: 78%; }
.msg.user .body { display: flex; justify-content: flex-end; }
.text {
  background: #fff; border: 1px solid var(--bd-border);
  padding: 11px 14px; border-radius: 10px;
  white-space: pre-wrap; line-height: 1.75;
}
.text.md { white-space: normal; }
.text.md :deep(p) { margin: 0 0 6px; }
.text.md :deep(p:last-child) { margin-bottom: 0; }
.text.md :deep(ul) { margin: 4px 0 8px; padding-left: 20px; }
.text.md :deep(li) { margin: 3px 0; }
.text.md :deep(h3), .text.md :deep(h4), .text.md :deep(h5) { margin: 10px 0 6px; font-size: 14.5px; }
.text.md :deep(code) { background: #eef1f6; padding: 1px 5px; border-radius: 4px; font-size: 12.5px; color: #c7254e; }
.text.md :deep(.md-gap) { height: 6px; }
.text.md :deep(.md-table-wrap) { overflow-x: auto; margin: 8px 0; }
.text.md :deep(table) { border-collapse: collapse; font-size: 13px; min-width: 320px; }
.text.md :deep(th) { background: #f6f8fb; font-weight: 600; color: #4b5563; text-align: left; }
.text.md :deep(th), .text.md :deep(td) { border: 1px solid var(--bd-border); padding: 6px 10px; white-space: nowrap; }
.text.md :deep(tbody tr:nth-child(even)) { background: #fafbfd; }

/* AI 开单草稿 */
.draft-card {
  margin-top: 10px; background: #fff;
  border: 1px solid var(--bd-border); border-left: 3px solid #e6a23c;
  border-radius: 8px; padding: 12px 14px;
}
.draft-card.done { border-left-color: #3a9d5d; opacity: 0.85; }
.draft-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.draft-title { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; font-size: 13.5px; color: #4b5563; }
.draft-meta { display: flex; gap: 12px; font-size: 13px; margin-bottom: 8px; color: #5b6475; }
.draft-table { margin-bottom: 8px; }
.draft-problem { margin-bottom: 6px; }
.draft-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 8px; font-size: 14px; }
.draft-foot strong { font-size: 17px; color: var(--bd-primary); }

/* 补货 / 授信 数据卡 */
.data-card {
  margin-top: 10px; background: #fff;
  border: 1px solid var(--bd-border);
  border-radius: 8px; padding: 12px 14px;
}
.data-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; }
.data-title { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; font-size: 13.5px; color: #4b5563; }
.data-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 8px; }
.msg.user .text { background: var(--bd-primary); color: #fff; border-color: var(--bd-primary); }
.typing { color: var(--bd-muted); font-size: 13px; }

.trace { margin-top: 9px; border: 1px solid var(--bd-border); border-radius: 8px; background: #fff; overflow: hidden; }.trace :deep(.el-collapse-item__header) { padding: 0 12px; height: 38px; font-size: 13px; border: none; }
.trace :deep(.el-collapse-item__wrap) { border: none; }
.trace :deep(.el-collapse-item__content) { padding: 0 12px 12px; }
.trace-title { display: inline-flex; align-items: center; gap: 6px; color: #5b6475; }
.sql-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
pre {
  background: #1f2a44; color: #c9d6f2; padding: 10px 12px;
  border-radius: 6px; font-size: 12px; line-height: 1.6;
  overflow-x: auto; margin: 0 0 8px;
  font-family: Consolas, Monaco, monospace;
}

.composer {
  padding: 12px 8% 16px;
  display: flex; gap: 10px; align-items: flex-end;
  background: linear-gradient(transparent, var(--bd-bg) 30%);
}
.composer :deep(.el-textarea__inner) { border-radius: 10px; font-size: 14px; padding: 10px 12px; }
</style>
