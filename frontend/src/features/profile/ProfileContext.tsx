import { createContext, useContext, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import {
  ApiError,
  createProfile as postProfile,
  getProfiles,
  type Profile,
} from '../../api/client'
import { resolveSelectedProfileId } from './profileState'

type ProfileContextValue = {
  profiles: Profile[]
  selectedProfile: Profile | null
  loading: boolean
  error: string | null
  refresh: () => Promise<void>
  selectProfile: (id: string) => void
  createProfile: (name: string) => Promise<void>
}

const ProfileContext = createContext<ProfileContextValue | null>(null)
const SELECTED_PROFILE_KEY = 'skillproof.selected-profile-id'

function readRememberedId(): string | null {
  try {
    return window.localStorage.getItem(SELECTED_PROFILE_KEY)
  } catch {
    return null
  }
}

function storeSelectedId(id: string | null) {
  try {
    if (id) window.localStorage.setItem(SELECTED_PROFILE_KEY, id)
    else window.localStorage.removeItem(SELECTED_PROFILE_KEY)
  } catch {
    // Storage may be unavailable; profile selection still works for this page.
  }
}

export function ProfileProvider({ children }: { children: ReactNode }) {
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = async () => {
    setLoading(true)
    setError(null)
    try {
      const nextProfiles = await getProfiles()
      setProfiles(nextProfiles)
      const selected = resolveSelectedProfileId(nextProfiles, readRememberedId() ?? selectedId)
      setSelectedId(selected)
      storeSelectedId(selected)
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Không tải được danh sách hồ sơ.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
    // First load only. Explicit refreshes happen after profile creation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const selectProfile = (id: string) => {
    if (!profiles.some((profile) => profile.id === id)) return
    setSelectedId(id)
    storeSelectedId(id)
  }

  const createProfile = async (name: string) => {
    setError(null)
    try {
      const created = await postProfile(name)
      setProfiles((current) => [...current, created])
      setSelectedId(created.id)
      storeSelectedId(created.id)
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Không tạo được hồ sơ.')
      throw cause
    }
  }

  const value = useMemo(() => ({
    profiles,
    selectedProfile: profiles.find((profile) => profile.id === selectedId) ?? null,
    loading,
    error,
    refresh,
    selectProfile,
    createProfile,
  }), [profiles, selectedId, loading, error])

  return <ProfileContext.Provider value={value}>{children}</ProfileContext.Provider>
}

export function useProfiles() {
  const value = useContext(ProfileContext)
  if (!value) throw new Error('useProfiles must be used inside ProfileProvider')
  return value
}

export function ProfileChooser() {
  const { profiles, selectedProfile, loading, error, selectProfile, createProfile, refresh } = useProfiles()
  const [name, setName] = useState('')
  const [creating, setCreating] = useState(false)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!name.trim() || creating) return
    setCreating(true)
    try {
      await createProfile(name.trim())
      setName('')
    } catch {
      // Provider retains a safe, user-facing error message.
    } finally {
      setCreating(false)
    }
  }

  return (
    <section className="profile-chooser" aria-label="Hồ sơ local" aria-busy={loading}>
      <label htmlFor="profile-select">Hồ sơ đang dùng</label>
      <select
        id="profile-select"
        value={selectedProfile?.id ?? ''}
        disabled={loading || profiles.length === 0}
        onChange={(event) => selectProfile(event.target.value)}
      >
        {!selectedProfile && <option value="">Chọn hồ sơ</option>}
        {profiles.map((profile) => (
          <option key={profile.id} value={profile.id}>{profile.display_name}</option>
        ))}
      </select>
      {loading && <p role="status">Đang tải hồ sơ…</p>}
      {!loading && profiles.length === 0 && <p>Chưa có hồ sơ. Tạo hồ sơ local để bắt đầu.</p>}
      {error && <p role="alert">{error} <button type="button" onClick={() => void refresh()}>Thử lại</button></p>}
      <form className="profile-create" onSubmit={(event) => void submit(event)}>
        <label htmlFor="new-profile-name">Tạo hồ sơ mới</label>
        <div>
          <input
            id="new-profile-name"
            value={name}
            maxLength={120}
            onChange={(event) => setName(event.target.value)}
            autoComplete="off"
          />
          <button type="submit" disabled={!name.trim() || creating}>
            {creating ? 'Đang tạo…' : 'Tạo hồ sơ'}
          </button>
        </div>
      </form>
    </section>
  )
}
