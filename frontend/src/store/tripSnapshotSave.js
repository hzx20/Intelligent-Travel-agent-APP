import { api } from '../api/index.js'
import { guestTrips } from './guestTrips.js'

// The caller must persist the same requestId and payload until the outcome is known.
export async function saveTripSnapshot({ ownerId, requestId, snapshot, targetId = null, version = null }) {
  if (!ownerId || (typeof targetId === 'string' && targetId.startsWith('guest-'))) {
    return guestTrips.saveSnapshot({ requestId, snapshot, targetId, version })
  }
  return api.post('/api/trips/snapshot-save', { request_id: requestId, snapshot, target_id: targetId, version })
}
