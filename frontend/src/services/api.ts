// API 服务层
import { httpClient } from './http'
import type { 
  Task, User, Config,
  CreateTaskRequest, UpdateTaskRequest,
  CreateUserRequest, UpdateUserRequest,
  ApiResponse
} from '@/types'

export class ApiService {
  // 任务相关API
  async getTasks(): Promise<ApiResponse<{ tasks: Task[] }>> {
    return httpClient.get('/api/tasks')
  }

  async createTask(data: CreateTaskRequest): Promise<ApiResponse<Task>> {
    return httpClient.post('/api/task/add', data)
  }

  async updateTask(taskUid: string, data: UpdateTaskRequest): Promise<ApiResponse<Task>> {
    return httpClient.post('/api/task/update', { task_uid: taskUid, ...data })
  }

  async deleteTask(taskUid: string): Promise<ApiResponse<void>> {
    return httpClient.post('/api/task/delete', { task_uid: taskUid })
  }

  async executeTask(taskUid: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/task/execute', { task_uid: taskUid })
  }

  async cancelTask(taskUid: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/task/cancel', { task_uid: taskUid })
  }

  async executeBatchTasks(taskUids: string[]): Promise<ApiResponse<any>> {
    return httpClient.post('/api/tasks/execute-all', { task_uids: taskUids })
  }

  async deleteBatchTasks(taskUids: string[]): Promise<ApiResponse<void>> {
    return httpClient.post('/api/tasks/batch-delete', { task_uids: taskUids })
  }

  async shareTask(taskUid: string, options?: { password?: string, period?: number }): Promise<ApiResponse<any>> {
    return httpClient.post('/api/task/share', { task_uid: taskUid, ...options })
  }

  async getShareInfo(url: string, pwd?: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/share/info', { url, pwd })
  }

  async getShareTree(url: string, pwd?: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/share/tree', { url, pwd })
  }

  async getPanDirectories(path = '/'): Promise<ApiResponse<any>> {
    return httpClient.get('/api/pan/directories', { path })
  }

  // 移除parseShareUrl，使用现有的getShareInfo接口获取文件名

  async moveTask(taskUid: string, newIndex: number): Promise<ApiResponse<void>> {
    return httpClient.post('/api/task/move', { task_uid: taskUid, new_index: newIndex })
  }

  // 用户相关API
  async getUsers(): Promise<ApiResponse<{ users: User[], current_user: string }>> {
    return httpClient.get('/api/users')
  }

  async createUser(data: CreateUserRequest): Promise<ApiResponse<User>> {
    return httpClient.post('/api/user/add', data)
  }

  async updateUser(data: UpdateUserRequest): Promise<ApiResponse<User>> {
    return httpClient.post('/api/user/update', data)
  }

  async switchUser(username: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/user/switch', { username })
  }

  async deleteUser(username: string): Promise<ApiResponse<void>> {
    return httpClient.post('/api/user/delete', { username })
  }

  async getUserQuota(): Promise<ApiResponse<any>> {
    return httpClient.get('/api/user/quota')
  }

  async getUserCookies(username: string): Promise<ApiResponse<{ cookies: string }>> {
    return httpClient.get(`/api/user/${username}/cookies`)
  }

  // 配置相关API
  async getConfig(): Promise<ApiResponse<{ config: Config }>> {
    return httpClient.get('/api/config')
  }

  async updateConfig(config: any): Promise<ApiResponse<void>> {
    return httpClient.post('/api/config/update', config)
  }

  async testNotify(): Promise<ApiResponse<void>> {
    return httpClient.post('/api/notify/test')
  }

  async addNotifyField(name: string, value: string): Promise<ApiResponse<void>> {
    return httpClient.post('/api/notify/fields', { name, value })
  }

  async deleteNotifyField(name: string): Promise<ApiResponse<void>> {
    return httpClient.delete('/api/notify/fields', { name })
  }

  async updateAuth(data: { username: string, password: string, old_password: string }): Promise<ApiResponse<void>> {
    return httpClient.post('/api/auth/update', data)
  }

  // 其他API
  async checkVersion(source?: string): Promise<ApiResponse<any>> {
    return httpClient.get('/api/version/check', { source })
  }

  async getTasksStatus(): Promise<ApiResponse<{ tasks: Task[] }>> {
    return httpClient.get('/api/tasks/status')
  }

  async getTaskStatus(taskUid: string, timeout = 10000): Promise<ApiResponse<Task>> {
    return httpClient.get(`/api/tasks/uid/${taskUid}/status`, undefined, timeout)
  }

  async getTaskLog(taskUid: string, timeout = 10000): Promise<ApiResponse<any>> {
    return httpClient.get(`/api/task/log/uid/${taskUid}`, undefined, timeout)
  }

  async resolveKouling(text: string): Promise<ApiResponse<{ url: string; pwd: string; kouling: string }>> {
    return httpClient.post('/api/share/resolve-kouling', { text })
  }

  // 认证相关API
  async login(username: string, password: string): Promise<ApiResponse<any>> {
    return httpClient.post('/api/auth/login', { username, password })
  }

  async logout(): Promise<ApiResponse<any>> {
    return httpClient.post('/api/auth/logout')
  }

  async checkAuth(): Promise<ApiResponse<any>> {
    return httpClient.get('/api/auth/check')
  }
}

// 单例模式导出
export const apiService = new ApiService()
