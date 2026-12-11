import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as Icons from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import './styles/index.css'
import { initTheme } from './utils/theme'

initTheme()

const app = createApp(App)
for (const [key, comp] of Object.entries(Icons)) app.component(key, comp as any)
app.use(createPinia()).use(router).use(ElementPlus, { locale: zhCn })
app.mount('#app')
