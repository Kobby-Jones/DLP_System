export interface Role {
  id: number;
  name: string;
  description?: string | null;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  role: Role;
  last_login_at?: string | null;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface CreateUserInput {
  email: string;
  full_name: string;
  password: string;
  role_id: number;
  is_active?: boolean;
  is_superuser?: boolean;
}

export interface Alert {
  id: number;
  decision_id: number | null;
  incident_id: number | null;
  severity: string;
  title: string;
  message: string | null;
  status: string;
  assigned_to: number | null;
  created_at: string;
  updated_at: string;
  // Resolved server-side so no screen renders a bare foreign key.
  incident_title: string | null;
  user_id: number | null;
  user_name: string | null;
  device_id: number | null;
  device_hostname: string | null;
  assigned_to_name: string | null;
  action: string | null;
  channel: string | null;
}

export interface Incident {
  id: number;
  title: string;
  description: string | null;
  severity: string;
  status: string;
  opened_by: number | null;
  assigned_to: number | null;
  subject_user_id: number | null;
  created_at: string;
  closed_at: string | null;
  subject_user_name: string | null;
  opened_by_name: string | null;
  assigned_to_name: string | null;
  alert_count: number;
}

export interface Policy {
  id: number;
  name: string;
  description: string | null;
  priority: number;
  is_active: boolean;
  conditions: Record<string, string[] | undefined>;
  response: string;
  created_at: string;
}

export interface AuditLog {
  id: number;
  actor_user_id: number | null;
  actor_type: string;
  action: string;
  entity_type: string | null;
  entity_id: number | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
  // Who did it, and what it was done to, as names rather than ids.
  actor_name: string | null;
  actor_label: string;
  entity_label: string | null;
}

export interface DashboardStats {
  events_total: number;
  decisions_total: number;
  decisions_by_response: Record<string, number>;
  risk_by_level: Record<string, number>;
  alerts_total: number;
  alerts_open: number;
  alerts_by_severity: Record<string, number>;
  incidents_total: number;
  incidents_open: number;
  files_scanned: number;
  classification_by_sensitivity: Record<string, number>;
  devices_enrolled: number;
  users_total: number;
}

export interface ReportSummary {
  range_days: number | null;
  granularity: Granularity;
  since: string | null;
  until: string | null;
  period: string;
  range_label: string;
  events_per_day: { date: string; label: string; count: number }[];
  decisions_by_response: Record<string, number>;
  alerts_by_severity: Record<string, number>;
  risk_by_level: Record<string, number>;
  classification_by_class: Record<string, number>;
}

export interface LiveEvent {
  id: number;
  user_id: number | null;
  device_id: number | null;
  action: string;
  channel: string | null;
  sensitivity_score: number | null;
  occurred_at: string | null;
  response: string | null;
  risk_level: string | null;
}

// ---- Phase 17: model performance + settings ----

export interface MLModel {
  id: number;
  name: string;
  model_type: string;
  algorithm: string;
  version: string;
  is_active: boolean;
  metrics: Record<string, unknown> | null;
  trained_at: string | null;
  created_at: string;
}

export type SettingValue = string | number | boolean;

export interface Setting {
  key: string;
  value: SettingValue;
  default: SettingValue;
  is_default: boolean;
  category: string;
  description: string;
  value_type: "string" | "integer" | "boolean";
  updated_at: string | null;
}

// ---- Phase 18: authorizations ----

export interface Authorization {
  id: number;
  user_id: number;
  user_email: string | null;
  device_id: number | null;
  action: string | null;
  channel: string | null;
  granted_by: number;
  granted_by_email: string | null;
  reason: string;
  starts_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_by: number | null;
  status: "active" | "scheduled" | "expired" | "revoked";
  created_at: string;
}

export interface AuthorizationCreateInput {
  user_email: string;
  reason: string;
  expires_at: string;
  starts_at?: string | null;
  action?: string | null;
  channel?: string | null;
  device_id?: number | null;
}

// ---- Phase 19: administrator-defined access windows ----

export interface AccessWindow {
  id: number;
  user_id: number;
  user_email: string | null;
  label: string;
  days: number[];
  start_minute: number;
  end_minute: number;
  outside_response: "warn" | "alert" | "block";
  sensitive_only: boolean;
  is_active: boolean;
  note: string | null;
  summary: string;
  currently_inside: boolean;
  created_at: string;
}

export interface AccessWindowCreateInput {
  user_id: number;
  label: string;
  days: number[];
  start_minute: number;
  end_minute: number;
  outside_response: "warn" | "alert" | "block";
  sensitive_only: boolean;
  note?: string | null;
}

export interface AccessCheck {
  user_id: number;
  allowed_now: boolean;
  local_time: string;
  timezone: string;
  outside_response: "warn" | "alert" | "block" | null;
  reason: string | null;
  windows: AccessWindow[];
}

export interface UserRemovalResult {
  outcome: "deleted" | "deactivated";
  detail: string;
  linked_records: Record<string, number>;
}


// ---- Phase 20: devices tab + shared date filtering ----

export type PeriodOption =
  | "all"
  | "today"
  | "yesterday"
  | "this_week"
  | "this_month"
  | "this_year"
  | "24h"
  | "7d"
  | "30d"
  | "90d"
  | "365d"
  | "custom";

export interface DateFilterValue {
  period: PeriodOption;
  /** yyyy-mm-dd, only used when period is "custom". */
  since?: string;
  until?: string;
}

export type Granularity = "day" | "week" | "month";

export interface Device {
  id: number;
  hostname: string;
  os: string | null;
  os_version: string | null;
  agent_version: string | null;
  mac_address: string | null;
  status: "pending" | "enrolled" | "revoked";
  assigned_user_id: number | null;
  assigned_user_name: string | null;
  assigned_user_email: string | null;
  /** When the agent enrolled — the device's joining time. */
  enrolled_at: string;
  last_seen_at: string | null;
  is_online: boolean;
  last_seen_label: string;
  events_reported: number;
}
