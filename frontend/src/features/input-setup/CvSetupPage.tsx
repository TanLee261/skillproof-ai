import { useState, type FormEvent } from 'react'
import {
  ApiError,
  addInputItem,
  confirmInputVersion,
  createDraft,
  createManualSource,
  createNextDraft,
  deleteInputItem,
  getInputVersion,
  patchInputItem,
  uploadCvPdf,
  type InputVersion,
  type Profile,
} from '../../api/client'
import { useProfiles } from '../profile/ProfileContext'
import { InputReview, type ReviewActions } from './InputReview'

export function CvSetupPage() {
  const { loading, selectedProfile } = useProfiles()
  if (loading) return <p role="status">Đang tải hồ sơ…</p>
  if (!selectedProfile) {
    return <section className="setup-empty"><h1>S02 · CV Setup</h1><p>Hãy tạo hoặc chọn hồ sơ local phía trên.</p></section>
  }
  return <CvSetupView profile={selectedProfile} />
}

export function CvSetupView({ profile }: { profile: Profile }) {
  const [mode, setMode] = useState<'text' | 'file'>('text')
  const [title, setTitle] = useState('')
  const [rightsBasis, setRightsBasis] = useState('Owner-provided CV')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [sourceId, setSourceId] = useState<string | null>(null)
  const [sourceMode, setSourceMode] = useState<'text' | 'file'>('text')
  const [version, setVersion] = useState<InputVersion | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const failMessage = (cause: unknown) => cause instanceof ApiError
    ? cause.message
    : 'Không thể hoàn tất yêu cầu. Nội dung đã nhập vẫn được giữ lại.'

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      let id = sourceId
      if (!id) {
        const source = mode === 'text'
          ? await createManualSource(profile.id, {
            source_kind: 'cv', title, text_content: text, rights_basis: rightsBasis,
          })
          : await uploadCvPdf(profile.id, title, rightsBasis, file!)
        id = source.id
        setSourceId(id)
        setSourceMode(mode)
      }
      const created = await createDraft(profile.id, 'cv', id)
      setVersion(created)
    } catch (cause) {
      setError(failMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const runMutation = async (operation: () => Promise<InputVersion>): Promise<boolean> => {
    if (busy) return false
    setBusy(true)
    setError(null)
    try {
      setVersion(await operation())
      return true
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409 && version) {
        try {
          setVersion(await getInputVersion(profile.id, 'cv', version.id))
          setError('Draft đã thay đổi ở nơi khác. Phiên bản mới nhất đã được tải; hãy rà soát lại.')
        } catch {
          setError(cause.message)
        }
      } else {
        setError(failMessage(cause))
      }
      return false
    } finally {
      setBusy(false)
    }
  }

  const actions: ReviewActions | null = version ? {
    busy,
    error,
    onPatch: async (itemId, patch) => {
      await runMutation(() => patchInputItem(
        profile.id, 'cv', version.id, itemId,
        { ...patch, expected_edit_version: version.edit_version },
      ))
    },
    onAdd: (item) => runMutation(() => addInputItem(profile.id, 'cv', version.id, item)),
    onDelete: async (itemId) => {
      await runMutation(() => deleteInputItem(
        profile.id, 'cv', version.id, itemId, version.edit_version,
      ))
    },
    onConfirm: async () => {
      await runMutation(() => confirmInputVersion(
        profile.id, 'cv', version.id, version.edit_version,
      ))
    },
    onNextDraft: async () => {
      await runMutation(() => createNextDraft(profile.id, 'cv', version.id))
    },
  } : null

  return (
    <div className="setup-page">
      <div className="page-intro">
        <div>
          <p className="eyebrow">S02 · CV Setup</p>
          <h1>Thiết lập CV</h1>
          <p>Nhập CV, xem lại từng mention và xác nhận snapshot đầu vào.</p>
        </div>
        <span className="profile-chip">Hồ sơ · {profile.display_name}</span>
      </div>
      <p className="privacy-note">CV chỉ được xử lý trong môi trường local. Xác nhận không đồng nghĩa kỹ năng đã được kiểm chứng.</p>

      {!version ? (
        <section className="source-card" aria-labelledby="source-heading" aria-busy={busy}>
          <div className="section-heading">
            <div>
              <p className="eyebrow">Nguồn đầu vào</p>
              <h2 id="source-heading">Thêm CV vào hồ sơ</h2>
            </div>
            {sourceId && <span className="status-pill status-selected">Nguồn đã lưu</span>}
          </div>
          <div className="mode-switch" role="group" aria-label="Cách nhập CV">
            <button type="button" aria-pressed={mode === 'text'} onClick={() => setMode('text')}>Dán văn bản</button>
            <button type="button" aria-pressed={mode === 'file'} onClick={() => setMode('file')}>Tải PDF</button>
          </div>
          <form className="source-form" onSubmit={(event) => void submit(event)}>
            <label>
              Tên tài liệu
              <input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label>
              Cơ sở quyền sử dụng
              <input required maxLength={500} value={rightsBasis} onChange={(event) => setRightsBasis(event.target.value)} />
            </label>
            {mode === 'text' ? (
              <label className="wide-field">
                Nội dung CV
                <textarea
                  required={!sourceId}
                  rows={9}
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  placeholder="Dán nội dung CV để trích xuất mention và locator."
                />
              </label>
            ) : (
              <label className="wide-field">
                Tệp CV dạng PDF
                <input
                  type="file" accept="application/pdf,.pdf" required={!sourceId}
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
                <span className="field-hint">PDF cần có văn bản đọc được; OCR chưa hỗ trợ.</span>
              </label>
            )}
            {error && (
              <div className="error-panel" role="alert">
                <p>{error}</p>
                {sourceId && <p>Nguồn đã lưu; thử lại sẽ dùng cùng nguồn thay vì tạo bản sao.</p>}
              </div>
            )}
            <div className="form-actions">
              <button type="submit" disabled={busy || (!sourceId && (mode === 'text' ? !text.trim() : !file))}>
                {busy ? 'Đang xử lý…' : sourceId ? 'Thử trích xuất lại' : 'Lưu nguồn và tạo draft'}
              </button>
            </div>
          </form>
          {busy && <p role="status">Đang lưu nguồn hoặc tạo draft…</p>}
        </section>
      ) : (
        <div className="new-source-row">
          <p>Nguồn đã lưu: {sourceId}. Nếu trích xuất lỗi, bạn có thể giữ nguồn này và thử lại.</p>
          <button type="button" className="button-secondary" onClick={() => {
            setVersion(null)
            setSourceId(null)
            setText('')
            setFile(null)
            setTitle('')
            setError(null)
          }}>
            Nhập CV khác
          </button>
        </div>
      )}

      {version && actions && (
        <InputReview
          version={version}
          kind="cv"
          sourceMode={sourceMode}
          sourceText={sourceMode === 'text' ? text : ''}
          actions={actions}
        />
      )}
    </div>
  )
}
