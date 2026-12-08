export type UserRole = "ADMIN" | "EXPERT";
export type Locale = "en" | "fr" | "ar";

export interface UserProfile {
  id: string;
  username: string;
  email: string;
  full_name: string;
  badge_number?: string | null;
  department?: string | null;
  role: UserRole;
  is_active: boolean;
  must_change_password: boolean;
  preferred_locale: Locale;
  permissions: string[];
  last_login_at?: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserProfile;
}

export type CaseStatus = "OPEN" | "IN_PROGRESS" | "CLOSED";
export type SearchOutcome =
  | "PENDING"
  | "CANDIDATES_FOUND"
  | "EXPERT_CONFIRMED_ASSOCIATION"
  | "NO_SUPPORTED_MATCH"
  | "INCONCLUSIVE"
  | "FAILED"
  | "CANCELLED";
