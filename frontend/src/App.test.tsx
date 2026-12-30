import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import App from './App'

describe('application routes', () => {
  it('renders the application entry page without claiming analysis is ready', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/']}><App /></MemoryRouter>,
    )
    expect(html).toContain('<h1>SkillProof AI</h1>')
    expect(html).toContain('Chưa có chức năng phân tích CV, JD hoặc GitHub.')
  })

  it('shows a not-found page with a way back for unknown routes', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/missing']}><App /></MemoryRouter>,
    )
    expect(html).toContain('Không tìm thấy trang')
    expect(html).toContain('href="/"')
  })
})
