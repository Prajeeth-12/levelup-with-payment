// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'
import { v1Api, v1Client } from '../services/v1Api'

describe('v1Api client', () => {
  it('calls billing plans and public portfolio endpoints', async () => {
    const getSpy = vi.spyOn(v1Client, 'get').mockResolvedValueOnce({
      data: [{ code: 'FREE', name: 'Free' }],
    })
    const plans = await v1Api.getPlans()
    expect(plans[0].code).toBe('FREE')
    expect(getSpy).toHaveBeenCalledWith('/api/v1/billing/plans')

    getSpy.mockResolvedValueOnce({
      data: { username: 'alex', projects: [] },
    })
    const pub = await v1Api.getPublicPortfolio('alex')
    expect(pub.username).toBe('alex')
    expect(getSpy).toHaveBeenCalledWith('/api/v1/u/alex')
    getSpy.mockRestore()
  })
})
