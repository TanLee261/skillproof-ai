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
  type InputVersion,
  type Profile,
} from '../../api/client'
import { useProfiles } from '../profile/ProfileContext'
import { InputReview, type ReviewActions } from './InputReview'

export function JdSetupPage() {
  const { loading, selectedProfile } = useProfiles()
  if (loading) return <p role="status">Đang tải hồ sơ…</p>
  if (!selectedProfile) {
    return <section className="setup-empty"><h1>S03 · JD Setup</h1><p>Hãy tạo hoặc chọn hồ sơ local phía trên.</p></section>
  }
  return <JdSetupView profile={selectedProfile} />
}

export function JdSetupView({ profile }: { profile: Profile }) {
  const [title, setTitle] = useState('')
  const [rightsBasis, setRightsBasis] = useState('Owner-provided job description')
  const [text, setText] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [sourceId, setSourceId] = useState<string | null>(null)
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
        const source = await createManualSource(profile.id, {
          source_kind: 'jd',
          title,
          text_content: text,
          rights_basis: rightsBasis,
          ...(sourceUrl.trim() ? { source_url: sourceUrl.trim() } : {}),
        })
        id = source.id
        setSourceId(id)
      }
      setVersion(await createDraft(profile.id, 'jd', id))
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
          setVersion(await getInputVersion(profile.id, 'jd', version.id))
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
        profile.id, 'jd', version.id, itemId,
        { ...patch, expected_edit_version: version.edit_version },
      ))
    },
    onAdd: (item) => runMutation(() => addInputItem(profile.id, 'jd', version.id, item)),
    onDelete: async (itemId) => {
      await runMutation(() => deleteInputItem(
        profile.id, 'jd', version.id, itemId, version.edit_version,
      ))
    },
    onConfirm: async () => {
      await runMutation(() => confirmInputVersion(
        profile.id, 'jd', version.id, version.edit_version,
      ))
    },
    onNextDraft: async () => {
      await runMutation(() => createNextDraft(profile.id, 'jd', version.id))
    },
  } : null

  return (
    <div className="setup-page">
      <div className="page-intro">
        <div>
          <p className="eyebrow">S03 · JD Setup</p>
          <h1>Thiết lập JD</h1>
          <p>Nhập yêu cầu công việc, rà soát priority và xác nhận snapshot.</p>
        </div>
        <span className="profile-chip">Hồ sơ · {profile.display_name}</span>
      </div>
      <p className="privacy-note">JD chỉ được xử lý trong môi trường local. URL nguồn chỉ lưu làm provenance, không được truy cập.</p>

      {!version ? (
        <section className="source-card" aria-labelledby="source-heading" aria-busy={busy}>
          <div className="section-heading">
            <div>
              <p className="eyebrow">Nguồn đầu vào</p>
              <h2 id="source-heading">Thêm JD vào hồ sơ</h2>
            </div>
            {sourceId && <span className="status-pill status-selected">Nguồn đã lưu</span>}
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
            <label className="wide-field">
              URL nguồn (tùy chọn)
              <input
                type="url" maxLength={2048} value={sourceUrl}
                onChange={(event) => setSourceUrl(event.target.value)}
                placeholder="https://example.com/jobs/..."
              />
              <span className="field-hint">Chỉ lưu URL; ứng dụng không tải nội dung từ địa chỉ này.</span>
            </label>
            <label className="wide-field">
              Mô tả công việc
              <textarea
                required={!sourceId} rows={10} value={text}
                onChange={(event) => setText(event.target.value)}
                placeholder="Dán nội dung JD để nhận diện các requirement."
              />
            </label>
            {error && (
              <div className="error-panel" role="alert">
                <p>{error}</p>
                {sourceId && <p>Nguồn đã lưu; thử lại sẽ dùng cùng nguồn thay vì tạo bản sao.</p>}
              </div>
            )}
            <div className="form-actions">
              <button type="submit" disabled={busy || (!sourceId && !text.trim())}>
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
            setSourceUrl('')
            setTitle('')
            setError(null)
          }}>
            Nhập JD khác
          </button>
        </div>
      )}

      {version && actions && (
        <InputReview
          version={version}
          kind="jd"
          sourceMode="text"
          sourceText={text}
          actions={actions}
        />
      )}
    </div>
  )
}
