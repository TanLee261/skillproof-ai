import { describe, expect, it } from 'vitest'
import { resolveSelectedProfileId } from './profileState'

const profiles = [
  { id: 'a', display_name: 'A', created_at: '' },
  { id: 'b', display_name: 'B', created_at: '' },
]

describe('selected profile state', () => {
  it('keeps a remembered profile only while it remains in the active profile list', () => {
    expect(resolveSelectedProfileId(profiles, 'b')).toBe('b')
    expect(resolveSelectedProfileId(profiles, 'deleted')).toBe('a')
  })

  it('returns no profile for an empty list', () => {
    expect(resolveSelectedProfileId([], 'deleted')).toBeNull()
  })
})
