import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath, URL } from 'node:url'

const read = (p: string) => readFileSync(fileURLToPath(new URL(p, import.meta.url)), 'utf8')

describe('API Key 不得出现在浏览器侧', () => {
  it('前端源码不读取或发送 X-API-Key', () => {
    for (const path of ['../src/utils/http.ts', '../src/api/index.ts', '../src/env.d.ts']) {
      const src = read(path)
      // 去掉注释后再断言，避免说明性文字误报
      const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '')
      expect(code, path).not.toContain('X-API-Key')
      expect(code, path).not.toContain('VITE_API_KEY')
      expect(code, path).not.toContain('resume_api_key')
      expect(code, path).not.toContain('dev-api-key-change-me')
      expect(code, path).not.toContain('localStorage')
    }
  })

  it('Dockerfile 不通过构建参数把 Key 编入镜像', () => {
    const dockerfile = read('../Dockerfile')
    expect(dockerfile).not.toContain('VITE_API_KEY')
    expect(dockerfile).not.toContain('ARG VITE_API_KEY')
  })

  it('Nginx 模板在服务端注入 Key，且只替换该变量', () => {
    const conf = read('../nginx.conf')
    expect(conf).toContain('proxy_set_header X-API-Key "${API_AUTH_TOKEN}"')
    const hook = read('../docker-entrypoint.sh')
    expect(hook).toContain("envsubst '${API_AUTH_TOKEN}'")
  })

  it('Compose 前端服务以运行时环境变量传入 Key，而非构建参数', () => {
    const compose = read('../../docker-compose.yml')
    const frontend = compose.slice(compose.indexOf('  frontend:'))
    expect(frontend).toContain('API_AUTH_TOKEN: ${API_AUTH_TOKEN:-dev-api-key-change-me}')
    expect(frontend.slice(0, frontend.indexOf('restart:'))).not.toContain('VITE_API_KEY')
  })
})
