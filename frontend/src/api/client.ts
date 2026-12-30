export type Profile = {
  id: string
  display_name: string
  created_at: string
}

export type SourceDocument = {
  id: string
  profile_id: string
  source_kind: 'cv' | 'jd'
  title: string
  content_mode: 'text' | 'file'
  source_url: string | null
  content_sha256: string
  created_at: string
}

export type CandidateOption = { id: string; label: string }
export type Polarity = 'affirmed' | 'negated' | 'uncertain'
export type Priority = 'mandatory' | 'preferred' | 'uncertain'
export type ResolutionState = 'pending' | 'selected' | 'unresolved'
export type InputKind = 'cv' | 'jd'

export type InputItem = {
  id: string
  item_order: number
  label: string
  source_text: string
  start: number
  end: number
  source_locator: { type: 'manual_text' } | { type: 'page'; page: number }
  origin: string
  normalization: string
  mapping_status: string
  resolution_state: ResolutionState
  polarity: Polarity
  canonical_skill_id: string | null
  candidate_options: CandidateOption[]
  priority: Priority | null
  priority_reason: string | null
}

export type InputVersion = {
  id: string
  profile_id: string
  kind: InputKind
  source_document_id: string
  version_no: number
  state: 'draft' | 'confirmed'
  source_revision: string
  source_sha256: string
  candidate_version: string
  index_id: string
  corpus_version_id: string
  extraction_status: 'mentions_found' | 'no_mentions' | 'no_readable_text'
  edit_version: number
  created_at: string
  updated_at: string
  confirmed_at: string | null
  items: InputItem[]
}

export type ManualSourceInput = {
  source_kind: InputKind
  title: string
  text_content: string
  rights_basis: string
  source_url?: string
  language_tag?: string
}

export type AddItemInput = {
  expected_edit_version: number
  label: string
  source_locator: InputItem['source_locator']
  start: number
  end: number
  source_text: string
  polarity?: Polarity
  priority?: Priority
  priority_reason?: string
}

export class ApiError extends Error {
  constructor(readonly status: number | null, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

const errorMessages: Record<number, string> = {
  404: 'Không tìm thấy hồ sơ hoặc bản nhập.',
  409: 'Dữ liệu đã thay đổi. Hãy tải lại trước khi thử lại.',
  413: 'Tệp vượt quá giới hạn cho phép.',
  422: 'Thông tin nhập chưa hợp lệ.',
  503: 'Dịch vụ hoặc catalog kỹ năng hiện chưa sẵn sàng.',
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init ?? { method: 'GET' })
  } catch {
    throw new ApiError(null, 'Không thể kết nối tới API local. Hãy thử lại.')
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      errorMessages[response.status] ?? 'Yêu cầu thất bại. Hãy thử lại.',
    )
  }
  if (response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new ApiError(response.status, 'API trả về dữ liệu không hợp lệ.')
  }
}

function json(method: string, body?: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  }
}

const profilePath = '/api/v1/profiles'
const versionPath = (profileId: string, kind: InputKind, versionId?: string) =>
  `${profilePath}/${encodeURIComponent(profileId)}/input-versions/${kind}${versionId ? `/${encodeURIComponent(versionId)}` : ''}`

export const getProfiles = () => request<Profile[]>(profilePath)

export const createProfile = (displayName: string) =>
  request<Profile>(profilePath, json('POST', { display_name: displayName }))

export const createManualSource = (profileId: string, input: ManualSourceInput) =>
  request<SourceDocument>(
    `${profilePath}/${encodeURIComponent(profileId)}/documents/manual`,
    json('POST', input),
  )

export const uploadCvPdf = (
  profileId: string, title: string, rightsBasis: string, file: File,
) => {
  const body = new FormData()
  body.set('title', title)
  body.set('rights_basis', rightsBasis)
  body.set('file', file)
  return request<SourceDocument>(
    `${profilePath}/${encodeURIComponent(profileId)}/documents/cv-pdf`,
    { method: 'POST', body },
  )
}

export const createDraft = (profileId: string, kind: InputKind, sourceId: string) =>
  request<InputVersion>(
    `${versionPath(profileId, kind)}/drafts`,
    json('POST', { source_document_id: sourceId }),
  )

export const getInputVersion = (profileId: string, kind: InputKind, versionId: string) =>
  request<InputVersion>(versionPath(profileId, kind, versionId))

export const patchInputItem = (
  profileId: string,
  kind: InputKind,
  versionId: string,
  itemId: string,
  patch: Record<string, unknown> & { expected_edit_version: number },
) => request<InputVersion>(
  `${versionPath(profileId, kind, versionId)}/items/${encodeURIComponent(itemId)}`,
  json('PATCH', patch),
)

export const addInputItem = (
  profileId: string, kind: InputKind, versionId: string, input: AddItemInput,
) => request<InputVersion>(
  `${versionPath(profileId, kind, versionId)}/items`,
  json('POST', input),
)

export const deleteInputItem = (
  profileId: string, kind: InputKind, versionId: string, itemId: string,
  expectedEditVersion: number,
) => request<InputVersion>(
  `${versionPath(profileId, kind, versionId)}/items/${encodeURIComponent(itemId)}`,
  json('DELETE', { expected_edit_version: expectedEditVersion }),
)

export const confirmInputVersion = (
  profileId: string, kind: InputKind, versionId: string, expectedEditVersion: number,
) => request<InputVersion>(
  `${versionPath(profileId, kind, versionId)}/confirm`,
  json('POST', { expected_edit_version: expectedEditVersion }),
)

export const createNextDraft = (profileId: string, kind: InputKind, versionId: string) =>
  request<InputVersion>(
    `${versionPath(profileId, kind, versionId)}/next-draft`,
    json('POST'),
  )
