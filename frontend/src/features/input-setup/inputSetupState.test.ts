import { describe, expect, it } from 'vitest'
import type { InputVersion } from '../../api/client'
import { getConfirmDisabledReason } from './inputSetupState'

const version: InputVersion = {
  id: 'v1',
  profile_id: 'p1',
  kind: 'cv',
  source_document_id: 's1',
  version_no: 1,
  state: 'draft',
  source_revision: '1',
  source_sha256: 'a'.repeat(64),
  candidate_version: 'corpus:test',
  index_id: 'i1',
  corpus_version_id: 'c1',
  extraction_status: 'mentions_found',
  edit_version: 0,
  created_at: '',
  updated_at: '',
  confirmed_at: null,
  items: [],
}

describe('input version confirmation state', () => {
  it('blocks confirmation for pending mappings and PDF with no readable text', () => {
    expect(getConfirmDisabledReason({
      ...version,
      items: [{
        id: 'item', item_order: 0, label: 'Python', source_text: 'Python', start: 0, end: 6,
        source_locator: { type: 'manual_text' }, origin: 'extracted', normalization: 'known_label',
        mapping_status: 'ambiguous', resolution_state: 'pending', polarity: 'affirmed',
        canonical_skill_id: null, candidate_options: [], priority: null, priority_reason: null,
      }],
    })).toBe('pending')
    expect(getConfirmDisabledReason({
      ...version, extraction_status: 'no_readable_text',
    })).toBe('no-readable-text')
  })

  it('allows empty no-mention draft confirmation and blocks confirmed versions', () => {
    expect(getConfirmDisabledReason({
      ...version, extraction_status: 'no_mentions',
    })).toBeNull()
    expect(getConfirmDisabledReason({
      ...version, state: 'confirmed',
    })).toBe('confirmed')
  })
})
