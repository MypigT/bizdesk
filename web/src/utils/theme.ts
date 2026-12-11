/** 主题色：预置几套商贸场景常用色，写入 localStorage 并覆盖 CSS 变量。 */

export interface ThemeOption {
  name: string
  color: string
  desc: string
}

export const THEMES: ThemeOption[] = [
  { name: '科技蓝', color: '#2b6cf6', desc: '默认 · 清爽专业' },
  { name: '紫罗兰', color: '#7c4dff', desc: '沉稳 · 有辨识度' },
  { name: '青绿', color: '#0f9d76', desc: '健康 · 财务感' },
  { name: '活力橙', color: '#e67700', desc: '醒目 · 促销感' },
  { name: '中国红', color: '#d64545', desc: '热烈 · 警示感' },
  { name: '石墨灰', color: '#4b5563', desc: '克制 · 极简风' }
]

export const DEFAULT_THEME = THEMES[0].color
const STORAGE_KEY = 'bizdesk_theme'

function hexToRgb(hex: string): [number, number, number] {
  const s = hex.replace('#', '')
  const full = s.length === 3 ? s.split('').map((c) => c + c).join('') : s
  return [
    parseInt(full.slice(0, 2), 16),
    parseInt(full.slice(2, 4), 16),
    parseInt(full.slice(4, 6), 16)
  ]
}

/** weight=0 原色，weight=1 目标色 */
function mix(hex: string, target: [number, number, number], weight: number): string {
  const [r, g, b] = hexToRgb(hex)
  const m = (v: number, t: number) => Math.round(v + (t - v) * weight)
  return '#' + [m(r, target[0]), m(g, target[1]), m(b, target[2])]
    .map((v) => v.toString(16).padStart(2, '0')).join('')
}

const WHITE: [number, number, number] = [255, 255, 255]
const BLACK: [number, number, number] = [0, 0, 0]

export function applyTheme(color?: string): string {
  const chosen = color || DEFAULT_THEME
  const root = document.documentElement.style
  root.setProperty('--bd-primary', chosen)
  root.setProperty('--bd-side-active', chosen)
  root.setProperty('--bd-primary-strong', mix(chosen, BLACK, 0.2))
  root.setProperty('--bd-primary-soft', mix(chosen, WHITE, 0.88))
  root.setProperty('--bd-primary-softer', mix(chosen, WHITE, 0.94))
  root.setProperty('--el-color-primary', chosen)
  root.setProperty('--el-color-primary-light-3', mix(chosen, WHITE, 0.3))
  root.setProperty('--el-color-primary-light-5', mix(chosen, WHITE, 0.5))
  root.setProperty('--el-color-primary-light-7', mix(chosen, WHITE, 0.7))
  root.setProperty('--el-color-primary-light-8', mix(chosen, WHITE, 0.8))
  root.setProperty('--el-color-primary-light-9', mix(chosen, WHITE, 0.9))
  root.setProperty('--el-color-primary-dark-2', mix(chosen, BLACK, 0.2))
  localStorage.setItem(STORAGE_KEY, chosen)
  return chosen
}

export function currentTheme(): string {
  return localStorage.getItem(STORAGE_KEY) || DEFAULT_THEME
}

export function resetTheme(): string {
  return applyTheme(DEFAULT_THEME)
}

export function initTheme(): string {
  return applyTheme(currentTheme())
}
