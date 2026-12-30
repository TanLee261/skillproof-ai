import { Link, Route, Routes } from 'react-router-dom'

export default function App() {
  return (
    <main>
      <Routes>
        <Route path="/" element={
          <>
            <p className="eyebrow">Môi trường phát triển local</p>
            <h1>SkillProof AI</h1>
            <p>Nền tảng đối chiếu kỹ năng với bằng chứng có nguồn tham chiếu.</p>
            <section aria-labelledby="setup-heading">
              <h2 id="setup-heading">Khung ứng dụng đã khởi tạo</h2>
              <p>Chưa có chức năng phân tích CV, JD hoặc GitHub.</p>
              <p>Giao diện này chưa kết nối API hoặc database.</p>
            </section>
          </>
        } />
        <Route path="*" element={
          <>
            <h1>Không tìm thấy trang</h1>
            <Link to="/">Về trang chủ</Link>
          </>
        } />
      </Routes>
    </main>
  )
}
