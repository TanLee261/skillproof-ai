import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { Profile } from '../../api/client'
import { CvSetupView } from './CvSetupPage'

const profile: Profile = { id: 'p1', display_name: 'Local profile', created_at: '' }

describe('CV setup screen', () => {
  it('renders labeled local input controls and the source privacy note', () => {
    const html = renderToStaticMarkup(<CvSetupView profile={profile} />)
    expect(html).toContain('S02 · CV Setup')
    expect(html).toContain('Nội dung CV')
    expect(html).toContain('Cơ sở quyền sử dụng')
    expect(html).toContain('CV chỉ được xử lý trong môi trường local.')
  })
})
