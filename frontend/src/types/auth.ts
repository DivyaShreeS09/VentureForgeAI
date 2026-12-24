export const ROLES = ["founder", "collaborator", "researcher", "mentor", "investor", "supplier"] as const;
export type Role = (typeof ROLES)[number];
export type AgeGroup = "adult" | "minor";

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  primary_role: Role;
  roles: Role[];
  age_group: AgeGroup;
  created_at: string;
}

/** Response of register, login, recover and GET /auth/me. `recovery_code` is present only on
 * registration and recovery: it is shown once and can never be fetched again. */
export interface AuthSessionResponse {
  user: AuthUser;
  csrf_token: string;
  recovery_code?: string | null;
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  role: Role;
  age_group: AgeGroup;
}
