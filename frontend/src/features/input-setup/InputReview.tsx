import { useState, type FormEvent } from 'react'
import {
  type AddItemInput,
  type InputKind,
  type InputVersion,
  type Polarity,
  type Priority,
} from '../../api/client'
import { extractionStatusMessage, getConfirmDisabledReason } from './inputSetupState'

export type ReviewActions = {
  busy: boolean
  error: string | null
  onPatch: (itemId: string, patch: Record<string, unknown>) => Promise<void>
  onAdd: (item: AddItemInput) => Promise<boolean>
  onDelete: (itemId: string) => Promise<void>
  onConfirm: () => Promise<void>
  onNextDraft: () => Promise<void>
}

export function InputReview({
  version, kind, sourceMode, sourceText, actions,
}: {
  version: InputVersion
  kind: InputKind
  sourceMode: 'text' | 'file'
  sourceText: string
  actions: ReviewActions
}) {
  const [label, setLabel] = useState('')
  const [excerpt, setExcerpt] = useState('')
  const [startOffset, setStartOffset] = useState('')
  const [pageNumber, setPageNumber] = useState('1')
  const confirmReason = getConfirmDisabledReason(version)

  const addItem = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const start = Number(startOffset)
    const page = Number(pageNumber)
    if (!excerpt.trim() || !Number.isInteger(start) || start < 0) return
    const locator = sourceMode === 'text'
      ? { type: 'manual_text' as const }
      : { type: 'page' as const, page }
    if (sourceMode === 'text' && sourceText.slice(start, start + excerpt.length) !== excerpt) return
    const added = await actions.onAdd({
      expected_edit_version: version.edit_version,
      label: label.trim() || excerpt.trim(),
      source_locator: locator,
      start,
      end: start + excerpt.length,
      source_text: excerpt,
      polarity: 'uncertain',
      priority: kind === 'jd' ? 'uncertain' : undefined,
    })
    if (!added) return
    setLabel('')
    setExcerpt('')
    setStartOffset('')
  }

  if (version.state === 'confirmed') {
    return (
      <section className="review-section" aria-labelledby="review-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Snapshot đã xác nhận</p>
            <h2 id="review-heading">Bản {version.version_no} · chỉ đọc</h2>
          </div>
          <button type="button" disabled={actions.busy} onClick={() => void actions.onNextDraft()}>
            Tạo draft tiếp theo
          </button>
        </div>
        <ReviewItems version={version} kind={kind} actions={actions} readOnly />
        {actions.error && <p role="alert">{actions.error}</p>}
      </section>
    )
  }

  return (
    <section className="review-section" aria-labelledby="review-heading" aria-busy={actions.busy}>
      <div className="section-heading">
        <div>
          <p className="eyebrow">Draft v{version.version_no} · lần sửa {version.edit_version}</p>
          <h2 id="review-heading">Rà soát {kind === 'cv' ? 'kỹ năng trong CV' : 'yêu cầu trong JD'}</h2>
        </div>
        <span className="item-count">{version.items.length} mục</span>
      </div>
      {extractionStatusMessage(version) && <p className="notice" role="status">{extractionStatusMessage(version)}</p>}
      {version.items.length === 0 && <p className="empty-review">Chưa có mục để rà soát.</p>}
      <ReviewItems version={version} kind={kind} actions={actions} />
      <form className="add-item-form" onSubmit={(event) => void addItem(event)}>
        <h3>Thêm mục từ đoạn nguồn</h3>
        <p>Đoạn trích và vị trí sẽ được máy chủ đối chiếu lại với nguồn đã lưu.</p>
        <div className="form-grid">
          <label>
            Tên mục
            <input value={label} onChange={(event) => setLabel(event.target.value)} maxLength={512} />
          </label>
          <label>
            Đoạn trích chính xác
            <input required value={excerpt} onChange={(event) => setExcerpt(event.target.value)} />
          </label>
          <label>
            Vị trí bắt đầu (offset)
            <input
              required type="number" min="0" value={startOffset}
              onChange={(event) => setStartOffset(event.target.value)}
            />
          </label>
          {sourceMode === 'file' && (
            <label>
              Trang PDF
              <input
                required type="number" min="1" value={pageNumber}
                onChange={(event) => setPageNumber(event.target.value)}
              />
            </label>
          )}
        </div>
        {sourceMode === 'text' && excerpt && startOffset && sourceText.slice(
          Number(startOffset), Number(startOffset) + excerpt.length,
        ) !== excerpt && <p className="field-error" role="alert">Đoạn trích không khớp tại offset này.</p>}
        <button type="submit" disabled={actions.busy || !excerpt.trim() || !startOffset}>
          Thêm vào draft
        </button>
      </form>
      {actions.error && <p role="alert">{actions.error}</p>}
      <div className="review-actions">
        <button type="button" className="button-secondary" disabled={actions.busy || confirmReason !== null} onClick={() => void actions.onConfirm()}>
          Xác nhận snapshot
        </button>
        {confirmReason && (
          <p className="action-hint">
            {confirmReason === 'pending' && 'Hãy chọn một kỹ năng hoặc đánh dấu chưa xác định cho từng mục.'}
            {confirmReason === 'no-readable-text' && 'Cần thêm ít nhất một mục có đoạn trích đọc được trước khi xác nhận.'}
          </p>
        )}
      </div>
    </section>
  )
}

function ReviewItems({
  version, kind, actions, readOnly = false,
}: {
  version: InputVersion
  kind: InputKind
  actions: ReviewActions
  readOnly?: boolean
}) {
  return (
    <div className="review-list">
      {version.items.map((item) => (
        <article className="review-item" key={item.id}>
          <div className="review-item-main">
            <div className="review-item-title">
              <label>
                Tên mục
                <input
                  defaultValue={item.label}
                  aria-label={`Tên mục ${item.item_order + 1}`}
                  disabled={readOnly || actions.busy}
                  onBlur={(event) => {
                    const next = event.currentTarget.value.trim()
                    if (next && next !== item.label) void actions.onPatch(item.id, { label: next })
                  }}
                />
              </label>
              <span className={`status-pill status-${item.resolution_state}`}>
                {item.resolution_state === 'pending' ? 'Cần rà soát' : item.resolution_state === 'selected' ? 'Đã chọn' : 'Chưa xác định'}
              </span>
            </div>
            <blockquote>“{item.source_text}”</blockquote>
            <p className="source-locator">
              {item.source_locator.type === 'page'
                ? `Trang ${item.source_locator.page} · vị trí ${item.start}–${item.end}`
                : `Văn bản CV/JD · vị trí ${item.start}–${item.end}`}
            </p>
            {kind === 'cv' ? (
              <label className="inline-control">
                Trạng thái trong CV
                <select
                  value={item.polarity}
                  disabled={readOnly || actions.busy}
                  onChange={(event) => void actions.onPatch(item.id, {
                    polarity: event.target.value as Polarity,
                  })}
                >
                  <option value="affirmed">Được nêu rõ</option>
                  <option value="negated">Phủ định</option>
                  <option value="uncertain">Chưa chắc chắn</option>
                </select>
              </label>
            ) : (
              <p className="priority-label">Mức yêu cầu: {item.priority ?? 'Chưa phân loại'}</p>
            )}
            {item.candidate_options.length > 0 ? (
              <label className="inline-control">
                Canonical skill
                <select
                  value={item.canonical_skill_id ?? ''}
                  disabled={readOnly || actions.busy}
                  onChange={(event) => void actions.onPatch(item.id, {
                    canonical_skill_id: event.target.value || null,
                  })}
                >
                  <option value="">Chọn candidate…</option>
                  {item.candidate_options.map((option) => (
                    <option key={option.id} value={option.id}>{option.label}</option>
                  ))}
                </select>
              </label>
            ) : (
              <p className="muted-copy">Không có canonical candidate phù hợp trong catalog đã pin.</p>
            )}
            {!readOnly && item.resolution_state !== 'unresolved' && (
              <button
                type="button" className="text-button" disabled={actions.busy}
                onClick={() => void actions.onPatch(item.id, { resolution_state: 'unresolved' })}
              >
                Để chưa xác định
              </button>
            )}
          </div>
          {!readOnly && (
            <button
              type="button" className="delete-button" disabled={actions.busy}
              aria-label={`Xóa ${item.label}`}
              onClick={() => void actions.onDelete(item.id)}
            >
              Xóa
            </button>
          )}
          {kind === 'jd' && item.priority && (
            <PriorityEditor item={item} readOnly={readOnly || actions.busy} onPatch={actions.onPatch} />
          )}
        </article>
      ))}
    </div>
  )
}

function PriorityEditor({
  item, readOnly, onPatch,
}: {
  item: InputVersion['items'][number]
  readOnly: boolean
  onPatch: ReviewActions['onPatch']
}) {
  return (
    <div className="priority-editor">
      <label className="inline-control">
        Priority
        <select
          value={item.priority ?? 'uncertain'}
          disabled={readOnly}
          onChange={(event) => void onPatch(item.id, { priority: event.target.value as Priority })}
        >
          <option value="mandatory">Bắt buộc</option>
          <option value="preferred">Ưu tiên</option>
          <option value="uncertain">Chưa rõ</option>
        </select>
      </label>
      <label className="inline-control">
        Căn cứ phân loại
        <select
          value={item.priority_reason ?? 'uncertain_context'}
          disabled={readOnly}
          onChange={(event) => void onPatch(item.id, { priority_reason: event.target.value })}
        >
          <option value="mandatory_heading">Tiêu đề bắt buộc</option>
          <option value="required_clause">Câu yêu cầu bắt buộc</option>
          <option value="preferred_heading">Tiêu đề ưu tiên</option>
          <option value="preferred_clause">Câu ưu tiên</option>
          <option value="negated_clause">Câu phủ định</option>
          <option value="uncertain_conflict">Ngữ cảnh mâu thuẫn</option>
          <option value="uncertain_context">Ngữ cảnh chưa rõ</option>
        </select>
      </label>
    </div>
  )
}
