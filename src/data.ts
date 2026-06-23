import { RayConfig, NotificationPreferences, UserProfile } from "./types";

/**
 * Local-only defaults for personal fields that have NO backend equivalent.
 * Real fullName is seeded from the logged-in identity (see App.tsx);
 * housingStatus / employment / monthlyIncome are local profile context the
 * user can edit (and that Ray can use as coaching context).
 * No fabricated financial fixtures live here — all money data comes from the API.
 */

export const INITIAL_PROFILE: UserProfile = {
  fullName: "",
  housingStatus: "",
  employment: "",
  monthlyIncome: ""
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
