import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { CvSetupPage } from './features/input-setup/CvSetupPage'
import { JdSetupPage } from './features/input-setup/JdSetupPage'
import { ProfileChooser, ProfileProvider } from './features/profile/ProfileContext'

function HomePage() {
  return (
    <section className="welcome-card">
      <p className="eyebrow">Môi trường phát triển local</p>
      <h1>SkillProof AI</h1>
      <p>Nền tảng đối chiếu kỹ năng với bằng chứng có nguồn tham chiếu.</p>
      <p>Luồng CV/JD đang được kết nối; phân tích và báo cáo chưa khả dụng.</p>
      <div className="home-actions">
        <Link className="button-link" to="/cv-setup">Bắt đầu với CV</Link>
        <Link className="button-link button-link-secondary" to="/jd-setup">Nhập JD</Link>
      </div>
    </section>
  )
}

function NotFound() {
  return (
    <section>
      <h1>Không tìm thấy trang</h1>
      <Link to="/">Về trang chủ</Link>
    </section>
  )
}

export default function App() {
  return (
    <ProfileProvider>
      <main className="app-shell">
        <header className="app-header">
          <Link className="brand" to="/">SkillProof AI</Link>
          <nav aria-label="Luồng CV và JD">
            <NavLink to="/cv-setup">S02 CV Setup</NavLink>
            <NavLink to="/jd-setup">S03 JD Setup</NavLink>
          </nav>
          <ProfileChooser />
        </header>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/cv-setup" element={<CvSetupPage />} />
          <Route path="/jd-setup" element={<JdSetupPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
        <footer className="app-footer">Dữ liệu hồ sơ được lưu trong môi trường local.</footer>
      </main>
    </ProfileProvider>
  )
}
