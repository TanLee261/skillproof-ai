import type { InputVersion } from '../../api/client'

export function getConfirmDisabledReason(
  version: InputVersion,
): 'confirmed' | 'pending' | 'no-readable-text' | null {
  if (version.state === 'confirmed') return 'confirmed'
  if (version.items.some((item) => item.resolution_state === 'pending')) return 'pending'
  if (version.extraction_status === 'no_readable_text' && version.items.length === 0) {
    return 'no-readable-text'
  }
  return null
}

export function extractionStatusMessage(version: InputVersion): string | null {
  switch (version.extraction_status) {
    case 'no_mentions':
      return 'Không tìm thấy mention trong nguồn. Bạn có thể thêm một mục bằng đoạn trích chính xác.'
    case 'no_readable_text':
      return 'PDF không có văn bản đọc được. OCR chưa được hỗ trợ; bạn có thể thêm mục từ trang đọc được.'
    default:
      return null
  }
}
