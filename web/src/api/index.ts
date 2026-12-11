import request from './request'

export interface Page<T = any> {
  total: number
  items: T[]
}

export const AuthApi = {
  login: (data: { username: string; password: string }) => request.post('/api/login', data),
  me: () => request.get('/api/me')
}

export const DashboardApi = {
  overview: (months = 6) => request.get('/api/dashboard', { params: { months } })
}

export const CustomerApi = {
  page: (params: any): Promise<Page> => request.get('/api/customers', { params }),
  stats: (): Promise<any[]> => request.get('/api/customers/stats'),
  create: (data: any) => request.post('/api/customers', data),
  update: (id: number, data: any) => request.put(`/api/customers/${id}`, data),
  remove: (id: number) => request.delete(`/api/customers/${id}`)
}

export const ProductApi = {
  page: (params: any): Promise<Page> => request.get('/api/products', { params }),
  options: () => request.get<any[]>("/api/products/options"),
  create: (data: any) => request.post('/api/products', data),
  update: (id: number, data: any) => request.put(`/api/products/${id}`, data),
  remove: (id: number) => request.delete(`/api/products/${id}`),
  stock: (id: number, data: any) => request.post(`/api/products/${id}/stock`, data),
  logs: (id: number) => request.get(`/api/products/${id}/logs`),
  health: (): Promise<{ health: any; top_value: any[] }> => request.get('/api/products/health'),
  restock: () => request.get('/api/products/restock/suggestions'),
  restockExplain: () => request.post('/api/products/restock/explain')
}

export const OrderApi = {
  page: (params: any): Promise<Page & { status_dict: Record<string, string> }> =>
    request.get('/api/orders', { params }),
  detail: (id: number) => request.get(`/api/orders/${id}`),
  create: (data: any) => request.post('/api/orders', data),
  pay: (id: number, amount: number) => request.post(`/api/orders/${id}/pay`, { amount }),
  cancel: (id: number) => request.post(`/api/orders/${id}/cancel`)
}

export const AiApi = {
  sessions: (): Promise<any[]> => request.get('/api/ai/sessions'),
  renameSession: (id: number, title: string) => request.patch(`/api/ai/sessions/${id}`, { title }),
  history: (id: number): Promise<any[]> => request.get(`/api/ai/sessions/${id}`),
  removeSession: (id: number) => request.delete(`/api/ai/sessions/${id}`),
  runSql: (sql: string) => request.post('/api/ai/sql', { sql }),
  pendingActions: (sid: number): Promise<any[]> => request.get(`/api/ai/sessions/${sid}/actions`),
  confirmAction: (id: number) => request.post(`/api/ai/actions/${id}/confirm`),
  rejectAction: (id: number) => request.post(`/api/ai/actions/${id}/reject`)
}

export const AiToolApi = {
  scenes: (): Promise<any[]> => request.get('/api/ai-tools/scenes'),
  run: (data: { scene: string; user_input?: string }): Promise<any> =>
    request.post('/api/ai-tools/run', data),
  history: (limit = 50): Promise<any[]> => request.get('/api/ai-tools/history', { params: { limit } }),
  removeHistory: (id: number): Promise<any> => request.delete(`/api/ai-tools/history/${id}`)
}

export const ConfigApi = {
  get: () => request.get('/api/model-config'),
  save: (data: any) => request.put('/api/model-config', data)
}

export const IntakeApi = {
  /** 单据图片 -> 结构化草稿（不落库） */
  parse: (file: File) => {
    const fd = new FormData()
    fd.append('image', file)
    return request.post('/api/intake/parse', fd)
  },
  apply: (data: { items: any[]; supplier: string; update_price: boolean }) =>
    request.post('/api/intake/apply', data)
}
