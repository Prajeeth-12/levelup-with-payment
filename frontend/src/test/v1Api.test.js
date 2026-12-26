// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'
import { v1Api, v1Client } from '../services/v1Api'

describe('v1Api client', () => {
  it('calls public portfolio endpoint', async () => {
    const getSpy = vi.spyOn(v1Client, 'get').mockResolvedValueOnce({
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

    const putSpy = vi.spyOn(v1Client, 'put').mockResolvedValueOnce({
      data: { id: 'n2', file_path: 'DSA/lru.md', source_url: 'https://leetcode.com/problems/lru-cache/' },
    })
    const saved = await v1Api.saveVaultNote('DSA/lru.md', '# LRU', 'https://leetcode.com/problems/lru-cache/')
    expect(saved.source_url).toBe('https://leetcode.com/problems/lru-cache/')
    expect(putSpy).toHaveBeenCalledWith(
      '/api/v1/vault/notes',
      { file_path: 'DSA/lru.md', content: '# LRU', source_url: 'https://leetcode.com/problems/lru-cache/' },
      expect.any(Object)
    )

    const patchSpy = vi.spyOn(v1Client, 'patch').mockResolvedValueOnce({ data: { id: 'rm1', progress: { completed_phases: 1 } } })
    const patched = await v1Api.updateRoadmapPhase('rm1', 0, 'completed')
    expect(patched.progress.completed_phases).toBe(1)
    expect(patchSpy).toHaveBeenCalledWith('/api/v1/roadmaps/rm1/phases/0', { status: 'completed' }, expect.any(Object))

    getSpy.mockRestore()
    postSpy.mockRestore()
    putSpy.mockRestore()
    patchSpy.mockRestore()
  })
})
