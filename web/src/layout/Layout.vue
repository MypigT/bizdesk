<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { THEMES, applyTheme, currentTheme, resetTheme } from '@/utils/theme'

const route = useRoute()
const router = useRouter()
const collapsed = ref(false)
const themeColor = ref(currentTheme())

function chooseTheme(color: string) {
  themeColor.value = applyTheme(color)
  ElMessage.success('主题色已切换')
}

function restoreTheme() {
  themeColor.value = resetTheme()
  ElMessage.success('已恢复默认主题色')
}

const user = computed(() => {
  try {
    return JSON.parse(localStorage.getItem('bizdesk_user') || '{}')
  } catch {
    return {}
  }
})

const menus = computed(() =>
  (router.options.routes.find((r) => r.path === '/')?.children || []).map((r) => ({
    path: '/' + r.path,
    title: r.meta?.title as string,
    icon: r.meta?.icon as string
  }))
)

async function logout() {
  await ElMessageBox.confirm('确定退出登录？', '提示', { type: 'warning' })
  localStorage.removeItem('bizdesk_token')
  localStorage.removeItem('bizdesk_user')
  router.replace('/login')
}
</script>

<template>
  <div class="layout">
    <aside class="side" :class="{ collapsed }">
      <div class="brand">
        <span class="logo">B</span>
        <span v-show="!collapsed" class="name">商贸工作台</span>
      </div>
      <nav>
        <router-link
          v-for="m in menus"
          :key="m.path"
          :to="m.path"
          class="item"
          :class="{ active: route.path === m.path }"
        >
          <el-icon><component :is="m.icon" /></el-icon>
          <span v-show="!collapsed">{{ m.title }}</span>
        </router-link>
      </nav>
      <div class="collapse" @click="collapsed = !collapsed">
        <el-icon><component :is="collapsed ? 'Expand' : 'Fold'" /></el-icon>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="crumb">{{ route.meta.title }}</div>
        <div class="right">
          <el-popover placement="bottom-end" :width="220" trigger="click">
            <template #reference>
              <el-button size="small" plain title="切换主题色">
                <span class="theme-dot" :style="{ background: themeColor }"></span>主题色
              </el-button>
            </template>
            <div class="theme-pop">
              <div class="theme-pop-title">选择主题色</div>
              <button
                v-for="t in THEMES"
                :key="t.color"
                class="theme-option"
                :class="{ active: themeColor === t.color }"
                @click="chooseTheme(t.color)"
              >
                <span class="swatch" :style="{ background: t.color }"></span>
                <span class="theme-name">{{ t.name }}</span>
                <span class="theme-desc">{{ t.desc }}</span>
              </button>
              <el-button link type="primary" size="small" @click="restoreTheme">恢复默认</el-button>
            </div>
          </el-popover>
          <el-button size="small" plain @click="router.push('/assistant')">
            <el-icon><ChatDotRound /></el-icon>AI 助手
          </el-button>
          <el-button size="small" type="primary" plain @click="router.push('/ai-tools')">
            <el-icon><MagicStick /></el-icon>AI 工具箱
          </el-button>
          <span class="bd-muted">{{ user.nickname || user.username }}</span>
          <el-dropdown @command="(c: string) => c === 'logout' && logout()">
            <el-avatar :size="28" style="background: var(--bd-primary); cursor: pointer">
              {{ (user.nickname || 'U').slice(0, 1) }}
            </el-avatar>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <main class="content">
        <router-view v-slot="{ Component }">
          <keep-alive>
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
.layout { display: flex; height: 100%; }

.side {
  width: 200px;
  background: var(--bd-side);
  color: #c7d0e0;
  display: flex;
  flex-direction: column;
  transition: width 0.18s;
  flex-shrink: 0;
}
.side.collapsed { width: 62px; }

.brand {
  height: 56px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  overflow: hidden;
}
.logo {
  width: 26px; height: 26px; border-radius: 7px;
  background: var(--bd-primary); color: #fff;
  display: grid; place-items: center;
  font-weight: 700; font-size: 15px; flex-shrink: 0;
}
.name { font-size: 15px; font-weight: 600; color: #fff; white-space: nowrap; }

nav { flex: 1; padding: 10px 8px; display: flex; flex-direction: column; gap: 3px; }
.item {
  display: flex; align-items: center; gap: 11px;
  padding: 10px 12px; border-radius: 7px;
  color: #c7d0e0; text-decoration: none;
  font-size: 13.5px; white-space: nowrap; overflow: hidden;
  transition: background 0.15s, color 0.15s;
}
.item:hover { background: rgba(255, 255, 255, 0.07); color: #fff; }
.item.active { background: var(--bd-primary); color: #fff; }
.item .el-icon { font-size: 17px; flex-shrink: 0; }

.collapse {
  padding: 12px; text-align: center;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  cursor: pointer; color: #8d9ab0;
}
.collapse:hover { color: #fff; }

.main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.topbar {
  height: 56px; background: #fff;
  border-bottom: 1px solid var(--bd-border);
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 20px; flex-shrink: 0;
}
.crumb { font-size: 15px; font-weight: 600; }
.right { display: flex; align-items: center; gap: 12px; }
.content { flex: 1; overflow: auto; }
.theme-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; margin-right: 5px; }
.theme-pop { display: flex; flex-direction: column; gap: 4px; }
.theme-pop-title { font-size: 12px; color: var(--bd-muted); margin-bottom: 2px; }
.theme-option {
  display: flex; align-items: center; gap: 8px; width: 100%;
  padding: 7px 8px; border: 1px solid transparent; border-radius: 6px;
  background: #fff; cursor: pointer; text-align: left;
}
.theme-option:hover { background: var(--bd-primary-softer); }
.theme-option.active { border-color: var(--bd-primary); background: var(--bd-primary-soft); }
.swatch { width: 16px; height: 16px; border-radius: 4px; flex-shrink: 0; }
.theme-name { font-size: 13px; color: #364152; }
.theme-desc { font-size: 11px; color: var(--bd-muted); margin-left: auto; }
</style>
