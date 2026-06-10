import { RayConfig, NotificationPreferences, UserProfile } from "./types";

/**
 * Local-only defaults for cosmetic fields that have NO backend equivalent.
 * Real fullName/email are seeded from the logged-in identity (see App.tsx);
 * studentId / gradYear / avatar are local profile metadata the user can edit.
 * No fabricated financial fixtures live here — all money data comes from the API.
 */

export const INITIAL_PROFILE: UserProfile = {
  fullName: "",
  email: "",
  studentId: "",
  gradYear: "",
  avatar: "" // empty → initials avatar generated from the name (see lib/adapters avatarFor)
};

export const INITIAL_RAY_CONFIG: RayConfig = {
  proactiveAdvice: true,
  tone: "Savvy Peer",
  autoRoundups: false
};

export const INITIAL_NOTIFICATION_PREFS: NotificationPreferences = {
  billDueDate: true,
  largeTransaction: true,
  weeklySpending: false,
  securityLogin: true
};
