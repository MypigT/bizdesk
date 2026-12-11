<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { AuthApi } from '@/api'

const router = useRouter()
const route = useRoute()
const loading = ref(false)
const form = reactive({ username: 'admin', password: 'admin123' })

async function submit() {
  if (!form.username || !form.password) return ElMessage.warning('请输入用户名和密码')
  loading.value = true
  try {
    const res: any = await AuthApi.login(form)
    localStorage.setItem('bizdesk_token', res.token)
    localStorage.setItem('bizdesk_user', JSON.stringify(res.user))
    router.replace((route.query.redirect as string) || '/dashboard')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login">
    <div class="panel">
      <div class="brand">
        <div class="logo">B</div>
        <div>
          <h1>商贸工作台</h1>
          <p>进销存 · 财务 · AI 助手</p>
        </div>
      </div>

      <el-form @submit.prevent="submit" size="large">
        <el-form-item>
          <el-input v-model="form.username" placeholder="用户名" :prefix-icon="'User'" />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="form.password"
            type="password"
            placeholder="密码"
            :prefix-icon="'Lock'"
            show-password
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-button type="primary" style="width: 100%" :loading="loading" @click="submit">登 录</el-button>
      </el-form>

      <div class="hint">
        <span>演示账号：admin / admin123</span>
        <span>业务员：sales / 123456</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login {
  height: 100%;
  display: grid;
  place-items: center;
  background: radial-gradient(circle at 20% 20%, #e8efff, transparent 45%),
    radial-gradient(circle at 85% 75%, #e6f7f1, transparent 45%), var(--bd-bg);
}
.panel {
  width: 380px;
  background: #fff;
  border-radius: 14px;
  border: 1px solid var(--bd-border);
  padding: 32px 30px 24px;
  box-shadow: 0 18px 50px -20px rgba(31, 42, 68, 0.25);
}
.brand { display: flex; gap: 13px; align-items: center; margin-bottom: 26px; }
.logo {
  width: 42px; height: 42px; border-radius: 11px;
  background: var(--bd-primary); color: #fff;
  display: grid; place-items: center; font-size: 22px; font-weight: 700;
}
h1 { margin: 0; font-size: 19px; }
p { margin: 3px 0 0; color: var(--bd-muted); font-size: 12.5px; }
.hint {
  margin-top: 18px; padding-top: 14px;
  border-top: 1px dashed var(--bd-border);
  display: flex; flex-direction: column; gap: 4px;
  color: var(--bd-muted); font-size: 12px;
}
</style>
