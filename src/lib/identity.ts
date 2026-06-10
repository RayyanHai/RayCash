/**
 * Local identity: the app has no auth, but every backend call needs a
 * user_id (UUID). On first run we upsert a user (POST /users) and remember
 * the returned id/email/name in localStorage.
 */

import type { BUser } from "./api";

const KEY = "ray_identity";

export interface Identity {
  userId: string;
  email: string;
  displayName: string | null;
}

export function getStoredIdentity(): Identity | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Identity;
    return parsed.userId ? parsed : null;
  } catch {
    return null;
  }
}

export function saveIdentity(user: BUser): Identity {
  const identity: Identity = {
    userId: user.id,
    email: user.email,
    displayName: user.display_name,
  };
  localStorage.setItem(KEY, JSON.stringify(identity));
  return identity;
}

export function clearIdentity(): void {
  localStorage.removeItem(KEY);
}
