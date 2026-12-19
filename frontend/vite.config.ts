import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig(({ mode }) => {
  // 仅在 Node 进程（本地开发服务器）读取，不会进入浏览器产物。
  // 生产环境的 X-API-Key 由 Nginx 在反向代理时注入。
  const env = loadEnv(mode, process.cwd(), '')
  const apiKey = env.API_AUTH_TOKEN || 'dev-api-key-change-me'
  const proxyTarget = env.VITE_PROXY_TARGET || 'http://localhost:8080'
  return {
    plugins: [vue()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
          headers: { 'X-API-Key': apiKey },
        },
      },
    },
  }
})
