import type { Profile } from '../../api/client'

export function resolveSelectedProfileId(
  profiles: readonly Profile[],
  rememberedId: string | null,
): string | null {
  if (profiles.length === 0) return null
  if (rememberedId && profiles.some((profile) => profile.id === rememberedId)) return rememberedId
  return profiles[0]?.id ?? null
}
