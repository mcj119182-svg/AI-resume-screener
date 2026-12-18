import { defineStore } from 'pinia'
import { healthApi, jobApi } from '@/api'
import type { HealthData, Job } from '@/types'

export const useAppStore = defineStore('app', {
  state: () => ({ jobs: [] as Job[], jobsLoaded: false, health: null as HealthData | null }),
  actions: {
    async loadJobs(force = false) {
      if (!this.jobsLoaded || force) {
        this.jobs = await jobApi.active()
        this.jobsLoaded = true
      }
      return this.jobs
    },
    async checkHealth() {
      try {
        this.health = await healthApi.check()
      } catch {
        this.health = { status: 'DOWN', components: {} }
      }
      return this.health
    },
    invalidateJobs() {
      this.jobsLoaded = false
    },
  },
})
