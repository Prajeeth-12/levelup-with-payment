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

  it('calls knowledge graph and vault sync endpoints', async () => {
    const getSpy = vi.spyOn(v1Client, 'get').mockResolvedValueOnce({
      data: { nodes: [{ id: 'note:1' }], links: [] },
    })
    const graph = await v1Api.getGraph('all')
    expect(graph.nodes[0].id).toBe('note:1')
    expect(getSpy).toHaveBeenCalledWith('/api/v1/graph?mode=all', expect.any(Object))

    const postSpy = vi.spyOn(v1Client, 'post').mockResolvedValueOnce({
      data: { added: 1, updated: 0, skipped: 0, deleted: 0 },
    })
    const syncRes = await v1Api.syncVaultFiles([{ file_path: 'A.md', content: '# A' }], true)
    expect(syncRes.added).toBe(1)
    expect(postSpy).toHaveBeenCalledWith('/api/v1/vault/sync', { files: [{ file_path: 'A.md', content: '# A' }], prune: true }, expect.any(Object))

    getSpy.mockRestore()
    postSpy.mockRestore()
  })
})
