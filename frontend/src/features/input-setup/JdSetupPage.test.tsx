import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { Profile } from '../../api/client'
import type { InputVersion } from '../../api/client'
import { InputReview, type ReviewActions } from './InputReview'
import { JdSetupView } from './JdSetupPage'

const profile: Profile = { id: 'p1', display_name: 'Local profile', created_at: '' }
const actions: ReviewActions = {
  busy: false,
  error: null,
  onPatch: async () => undefined,
  onAdd: async () => true,
  onDelete: async () => undefined,
  onConfirm: async () => undefined,
  onNextDraft: async () => undefined,
}

describe('JD setup screen', () => {
  it('renders local JD input and optional provenance URL without CV polarity controls', () => {
    const html = renderToStaticMarkup(<JdSetupView profile={profile} />)
    expect(html).toContain('S03 · JD Setup')
    expect(html).toContain('Mô tả công việc')
    expect(html).toContain('URL nguồn (tùy chọn)')
    expect(html).not.toContain('Trạng thái trong CV')
  })

  it('shows JD priority and reason controls without CV polarity controls', () => {
    const version: InputVersion = {
      id: 'v1', profile_id: 'p1', kind: 'jd', source_document_id: 's1', version_no: 1,
      state: 'draft', source_revision: '1', source_sha256: 'a'.repeat(64),
      candidate_version: 'corpus:test', index_id: 'i1', corpus_version_id: 'c1',
      extraction_status: 'mentions_found', edit_version: 0, created_at: '', updated_at: '',
      confirmed_at: null,
      items: [{
        id: 'r1', item_order: 0, label: 'Python', source_text: 'Python required', start: 0, end: 6,
        source_locator: { type: 'manual_text' }, origin: 'extracted', normalization: 'known_label',
        mapping_status: 'matched', resolution_state: 'selected', polarity: 'affirmed',
        canonical_skill_id: 'skill1', candidate_options: [{ id: 'skill1', label: 'Python' }],
        priority: 'mandatory', priority_reason: 'required_clause',
      }],
    }
    const html = renderToStaticMarkup(
      <InputReview version={version} kind="jd" sourceMode="text" sourceText="Python required" actions={actions} />,
    )
    expect(html).toContain('Priority')
    expect(html).toContain('Căn cứ phân loại')
    expect(html).not.toContain('Trạng thái trong CV')
  })
})
