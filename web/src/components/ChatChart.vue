<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps<{ columns: string[]; rows: any[] }>()

const el = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

/** 只有「一列文本 + 一列数值」才画图，其余保持表格 */
function seriesOf() {
  const cols = props.columns || []
  const rows = props.rows || []
  if (cols.length !== 2 || rows.length < 2 || rows.length > 20) return null
  const [c0, c1] = cols
  const isNum = (v: any) => typeof v === 'number' || (typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)))
  const firstText = rows.every((r) => !isNum(r[c0]))
  const secondNum = rows.every((r) => isNum(r[c1]))
  if (!firstText || !secondNum) return null
  return {
    x: rows.map((r) => String(r[c0])),
    v: rows.map((r) => Number(r[c1])),
    name: c1
  }
}

function render() {
  if (!el.value) return
  const s = seriesOf()
  if (!s) return
  chart?.dispose()
  chart = echarts.init(el.value)
  const fmt = (v: number) => v.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  chart.setOption({
    grid: { left: 10, right: 16, top: 30, bottom: 10, containLabel: true },
    tooltip: { trigger: 'axis', valueFormatter: (v: any) => fmt(Number(v)) },
    xAxis: {
      type: 'category', data: s.x,
      axisLabel: { color: '#8a94a6', fontSize: 11, interval: 0, rotate: s.x.length > 6 ? 28 : 0 },
      axisLine: { lineStyle: { color: '#e6e9f0' } }
    },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: '#f0f2f7' } }, axisLabel: { color: '#8a94a6', formatter: fmt } },
    series: [{
      type: 'bar', data: s.v, barMaxWidth: 28,
      itemStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: '#5b8cff' }, { offset: 1, color: '#2b6cf6' }
        ]),
        borderRadius: [4, 4, 0, 0]
      }
    }]
  })
}

const resize = () => chart?.resize()

onMounted(() => {
  render()
  window.addEventListener('resize', resize)
})

watch(() => [props.columns, props.rows], render, { deep: true })

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
})
</script>

<template>
  <div v-if="seriesOf()" ref="el" style="height: 220px; margin-top: 8px"></div>
</template>
