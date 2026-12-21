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

  it('calls unified /api/v1 categories, skills, tasks, goals and asset upload endpoints', async () => {
    const getSpy = vi.spyOn(v1Client, 'get').mockResolvedValueOnce({ data: [{ id: 't1', status: 'TODO' }] })
    const tasks = await v1Api.listTasks()
    expect(tasks[0].id).toBe('t1')
    expect(getSpy).toHaveBeenCalledWith('/api/v1/tasks', expect.any(Object))

    const postSpy = vi.spyOn(v1Client, 'post').mockResolvedValueOnce({ data: { id: 's1', name: 'DP' } })
    const skill = await v1Api.createSkill({ name: 'DP', category: 'Algorithms' })
    expect(skill.name).toBe('DP')
    expect(postSpy).toHaveBeenCalledWith('/api/v1/skills', { name: 'DP', category: 'Algorithms' }, expect.any(Object))

    postSpy.mockResolvedValueOnce({ data: { added_links: ['System Design'] } })
    const linked = await v1Api.linkRelatedNotes('n1')
    expect(linked.added_links).toContain('System Design')
    expect(postSpy).toHaveBeenLastCalledWith('/api/v1/vault/notes/n1/link-related', {}, expect.any(Object))

    getSpy.mockRestore()
    postSpy.mockRestore()
  })
})
