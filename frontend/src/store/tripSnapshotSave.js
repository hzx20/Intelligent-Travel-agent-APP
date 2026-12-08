import { api } from '../api/index.js'
import { guestTrips, isGuestTripId } from './guestTrips.js'

// The caller must persist the same requestId and payload until the outcome is known.
export async function saveTripSnapshot({ ownerId, requestId, snapshot, targetId = null, version = null }) {
  const local = !ownerId || isGuestTripId(targetId)
  const trip = local
    ? await guestTrips.saveSnapshot({ requestId, snapshot, targetId, version })
    : await api.post('/api/trips/snapshot-save', { request_id: requestId, snapshot, target_id: targetId, version })
  const id = trip?.id
  const validId = local ? id === (targetId ?? `guest-${requestId}`) : Number.isSafeInteger(id) && id > 0
  if (!validId || (targetId != null && id !== targetId)) {
    throw new Error('无法确认保存结果')
  }
  return trip
}
