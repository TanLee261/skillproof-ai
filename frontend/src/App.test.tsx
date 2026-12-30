import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import App from './App'

describe('application routes', () => {
  it('renders the application entry page and links to CV/JD setup', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/']}><App /></MemoryRouter>,
    )
    expect(html).toContain('<h1>SkillProof AI</h1>')
    expect(html).toContain('phân tích và báo cáo chưa khả dụng.')
    expect(html).toContain('href="/cv-setup"')
    expect(html).toContain('href="/jd-setup"')
  })

  it('registers the CV setup route in the shared shell', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/cv-setup']}><App /></MemoryRouter>,
    )
    expect(html).toContain('aria-current="page"')
    expect(html).toContain('S02 CV Setup')
    expect(html).not.toContain('Không tìm thấy trang')
  })

  it('registers the JD setup route in the shared shell', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/jd-setup']}><App /></MemoryRouter>,
    )
    expect(html).toContain('aria-current="page"')
    expect(html).toContain('S03 JD Setup')
    expect(html).not.toContain('Không tìm thấy trang')
  })

  it('shows a not-found page with a way back for unknown routes', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/missing']}><App /></MemoryRouter>,
    )
    expect(html).toContain('Không tìm thấy trang')
    expect(html).toContain('href="/"')
  })
})
