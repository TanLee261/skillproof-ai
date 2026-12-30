import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getProfiles, uploadCvPdf } from './client'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('local API client', () => {
  it('uses a relative API route and returns typed JSON', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify([
      { id: 'profile-1', display_name: 'Local', created_at: '2026-12-30T00:00:00Z' },
    ]), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(getProfiles()).resolves.toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/profiles', expect.objectContaining({
      method: 'GET',
    }))
  })

  it.each([404, 409, 422, 503])('maps HTTP %i to a safe ApiError', async (status) => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: 'private CV fragment: do not surface' }),
      { status, headers: { 'Content-Type': 'application/json' } },
    ))
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    vi.stubGlobal('fetch', fetchMock)

    await expect(getProfiles()).rejects.toMatchObject({ status })
    await getProfiles().catch((error: unknown) => {
      expect(error).toBeInstanceOf(ApiError)
      expect((error as Error).message).not.toContain('private CV fragment')
    })
    expect(consoleError).not.toHaveBeenCalled()
  })

  it('uploads a PDF as multipart without overriding the boundary header', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      id: 'source-1',
      profile_id: 'profile-1',
      source_kind: 'cv',
      title: 'CV',
      content_mode: 'file',
      source_url: null,
      content_sha256: 'a'.repeat(64),
      created_at: '2026-12-30T00:00:00Z',
    }), { status: 201, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)

    await uploadCvPdf('profile-1', 'CV', 'Owner supplied', new File(['%PDF-'], 'cv.pdf'))
    const [path, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(path).toBe('/api/v1/profiles/profile-1/documents/cv-pdf')
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)
    expect(new Headers(init.headers).has('Content-Type')).toBe(false)
  })
})
