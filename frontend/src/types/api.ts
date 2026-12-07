/**
 * TypeScript interfaces matching FraudShield FastAPI Phase 1–5 Pydantic schemas.
 */

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

/* -------------------------------------------------------------------------- */
/* Auth & Users                                                               */
/* -------------------------------------------------------------------------- */

export type UserRole = 'ANALYST' | 'ADMIN';

export interface AnalystOut {
  id: string;
  user_id: string;
  employee_code: string;
  display_name: string;
  department: string;
  created_at: string;
}

export interface UserOut {
  id: string;
  username: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  analyst_profile: AnalystOut | null;
}

export interface UserCreate {
  username: string;
  email: string;
  password: string;
  role?: UserRole;
  is_active?: boolean;
  employee_code?: string | null;
  display_name?: string | null;
  department?: string | null;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface LogoutResponse {
  message: string;
  strategy: string;
}

/* -------------------------------------------------------------------------- */
/* Core Banking & Customer Entities                                           */
/* -------------------------------------------------------------------------- */

export interface CustomerOut {
  id: string;
  customer_reference: string;
  first_name: string;
  last_name: string;
  email: string;
  phone_number: string;
  customer_status: string;
  created_at: string;
  updated_at: string;
}

export interface AccountOut {
  id: string;
  customer_id: string;
  account_reference: string;
  account_type: string;
  currency: string;
  account_status: string;
  created_at: string;
  updated_at: string;
}

export interface CardOut {
  id: string;
  account_id: string;
  card_reference: string;
  card_type: string;
  card_status: string;
  issued_at: string;
  expires_at: string;
  created_at: string;
}

export interface DeviceOut {
  id: string;
  customer_id: string;
  device_reference: string;
  device_type: string;
  operating_system: string;
  browser: string;
  first_seen_at: string;
  last_seen_at: string;
  is_trusted: boolean;
  created_at: string;
  updated_at: string;
}

export interface BeneficiaryOut {
  id: string;
  customer_id: string;
  beneficiary_reference: string;
  beneficiary_name: string;
  bank_name: string;
  country_code: string;
  is_active: boolean;
  created_at: string;
}

export interface TransactionOut {
  id: string;
  transaction_reference: string;
  customer_id: string;
  account_id: string;
  card_id: string | null;
  beneficiary_id: string | null;
  device_id: string | null;
  amount: string | number;
  currency: string;
  merchant_name: string;
  merchant_category: string;
  transaction_type: string;
  transaction_channel: string;
  transaction_status: string;
  country_code: string;
  city: string;
  transaction_timestamp: string;
  created_at: string;
}

export interface LoginEventOut {
  id: string;
  customer_id: string;
  device_id: string | null;
  ip_address: string;
  country_code: string;
  city: string;
  authentication_method: string;
  authentication_status: string;
  event_timestamp: string;
  created_at: string;
}

/* -------------------------------------------------------------------------- */
/* Fraud Rules & Detection                                                    */
/* -------------------------------------------------------------------------- */

export type RuleCategory = 'TRANSACTION' | 'ACCOUNT_TAKEOVER';

export interface FraudRuleOut {
  id: string;
  rule_code: string;
  rule_name: string;
  description: string;
  rule_category: string;
  default_risk_score: number;
  is_enabled: boolean;
  parameters: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface FraudRuleCreate {
  rule_code: string;
  rule_name: string;
  description: string;
  rule_category: string;
  default_risk_score: number;
  is_enabled?: boolean;
  parameters?: Record<string, unknown>;
}

export interface FraudRuleUpdate {
  rule_name?: string | null;
  description?: string | null;
  rule_category?: string | null;
  default_risk_score?: number | null;
  is_enabled?: boolean | null;
  parameters?: Record<string, unknown> | null;
}

export interface RuleEvaluationResult {
  rule_code: string;
  rule_name: string;
  rule_category: RuleCategory;
  matched: boolean;
  customer_id: string;
  related_transaction_id: string | null;
  related_login_event_id: string | null;
  detection_timestamp: string;
  evidence: Record<string, unknown>;
  explanation: string;
  evaluated_parameters: Record<string, unknown>;
}

export interface DetectionEvaluationResponse {
  evaluated_count: number;
  matched_count: number;
  results: RuleEvaluationResult[];
}

export interface TransactionEvaluateRequest {
  rule_codes?: string[] | null;
}

export interface CustomerTransactionsEvaluateRequest {
  limit?: number;
  rule_codes?: string[] | null;
}

export interface CustomerSecurityEvaluateRequest {
  login_event_id?: string | null;
  rule_codes?: string[] | null;
}

export interface SingleRuleEvaluateRequest {
  customer_id: string;
  transaction_id?: string | null;
  login_event_id?: string | null;
}

/* -------------------------------------------------------------------------- */
/* Correlation & Risk Scoring                                                 */
/* -------------------------------------------------------------------------- */

export interface CorrelationPatternResult {
  pattern_code: string;
  pattern_name: string;
  matched: boolean;
  customer_id: string;
  correlation_fingerprint: string;
  window_minutes: number;
  matched_rule_codes: string[];
  source_transaction_ids: string[];
  source_login_event_ids: string[];
  source_security_event_ids: string[];
  source_beneficiary_ids: string[];
  evidence: Record<string, unknown>;
  explanation: string;
  correlation_timestamp: string;
}

export interface CorrelationResultOut {
  id: string;
  customer_id: string;
  pattern_code: string;
  pattern_name: string;
  correlation_fingerprint: string;
  window_minutes: number;
  matched_rule_codes: string[];
  source_transaction_ids: string[];
  source_login_event_ids: string[];
  source_security_event_ids: string[];
  source_beneficiary_ids: string[];
  evidence: Record<string, unknown>;
  explanation: string;
  correlation_timestamp: string;
  created_at: string;
}

export interface CorrelationEvaluateRequest {
  window_minutes?: number | null;
}

export interface CorrelationEvaluateResponse {
  customer_id: string;
  evaluated_patterns: number;
  matched_count: number;
  results: CorrelationPatternResult[];
}

export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface RuleContribution {
  rule_code: string;
  rule_category: RuleCategory;
  base_weight: number;
  multiplier: number;
  contribution: number;
  reason: string;
}

export interface RiskScoringConfigData {
  low_max: number;
  medium_max: number;
  high_max: number;
  category_cap: number;
  diminishing_factor: number;
  cross_category_bonus: number;
  correlation_bonus_per_pattern: number;
  correlation_bonus_cap: number;
  rule_weight_overrides: Record<string, number>;
}

export interface RiskScoringResult {
  customer_id: string;
  overall_score: number;
  risk_level: RiskLevel;
  contributing_rule_codes: string[];
  rule_contributions: RuleContribution[];
  correlation_contribution: number;
  matched_correlation_patterns: string[];
  explanation: string;
  evaluated_at: string;
}

export interface RiskAssessmentOut {
  id: string;
  customer_id: string;
  overall_score: number;
  risk_level: string;
  contributing_rule_codes: string[];
  rule_contributions: Array<Record<string, unknown>>;
  correlation_contribution: number;
  correlation_ids: string[];
  explanation: string;
  evaluated_at: string;
  created_at: string;
}

export interface RiskEvaluateRequest {
  transaction_limit?: number;
  correlation_window_minutes?: number | null;
  dedup_window_minutes?: number;
}

export interface RiskEvaluateResponse {
  assessment: RiskAssessmentOut;
  scoring: RiskScoringResult;
  correlations: CorrelationPatternResult[];
  alert: AlertOut | null;
  alert_created: boolean;
  alert_deduplicated: boolean;
}

/* -------------------------------------------------------------------------- */
/* Alerts                                                                     */
/* -------------------------------------------------------------------------- */

export type AlertStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED';
export type AlertPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface AlertOut {
  id: string;
  customer_id: string;
  risk_assessment_id: string | null;
  correlation_result_id: string | null;
  dedup_key: string;
  related_transaction_ids: string[];
  related_rule_codes: string[];
  risk_score: number;
  risk_level: string;
  priority: string;
  status: string;
  title: string;
  description: string;
  evidence: Record<string, unknown>;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  resolution_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface AlertResolveRequest {
  resolution_note?: string | null;
}

/* -------------------------------------------------------------------------- */
/* Cases, Investigation, & Verification                                       */
/* -------------------------------------------------------------------------- */

export type CasePriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type CaseStatus =
  | 'OPEN'
  | 'IN_PROGRESS'
  | 'PENDING_CUSTOMER'
  | 'ESCALATED'
  | 'RESOLVED'
  | 'CLOSED';

export type ResolutionOutcome =
  | 'FRAUD_CONFIRMED'
  | 'FALSE_POSITIVE'
  | 'LEGITIMATE_ACTIVITY'
  | 'INSUFFICIENT_EVIDENCE'
  | 'ESCALATED'
  | 'CUSTOMER_UNREACHABLE';

export type NoteCategory =
  | 'INITIAL_REVIEW'
  | 'TRANSACTION_REVIEW'
  | 'ACCOUNT_SECURITY_REVIEW'
  | 'CUSTOMER_CONTACT'
  | 'EVIDENCE_REVIEW'
  | 'ESCALATION'
  | 'FINAL_DECISION';

export type EvidenceType =
  | 'TRANSACTION'
  | 'LOGIN_EVENT'
  | 'DETECTION_RESULT'
  | 'CORRELATION_RESULT'
  | 'ALERT'
  | 'SECURITY_EVENT';

export type VerificationMethod =
  | 'SIMULATED_PHONE_CALL'
  | 'SIMULATED_EMAIL'
  | 'SIMULATED_IN_APP_CONFIRMATION';

export type VerificationOutcome =
  | 'CONFIRMED_LEGITIMATE'
  | 'CONFIRMED_FRAUD'
  | 'CUSTOMER_UNREACHABLE'
  | 'INCONCLUSIVE';

export interface CaseCreateRequest {
  alert_id: string;
  title?: string | null;
  description?: string | null;
  priority?: CasePriority | null;
  assigned_analyst_id?: string | null;
}

export interface CaseUpdateRequest {
  title?: string | null;
  description?: string | null;
  priority?: CasePriority | null;
}

export interface CaseAssignRequest {
  assigned_analyst_id: string;
  reason?: string | null;
}

export interface CaseStatusRequest {
  status: CaseStatus;
  reason?: string | null;
}

export interface CaseResolveRequest {
  resolution_outcome: ResolutionOutcome;
  resolution_explanation: string;
  close_immediately?: boolean;
}

export interface CaseOut {
  id: string;
  case_reference: string;
  customer_id: string;
  primary_alert_id: string | null;
  assigned_analyst_id: string | null;
  created_by: string | null;
  title: string;
  description: string;
  priority: string;
  status: string;
  resolution_outcome: string | null;
  resolution_explanation: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface NoteCreateRequest {
  category: NoteCategory;
  content: string;
}

export interface NoteOut {
  id: string;
  case_id: string;
  author_id: string | null;
  category: string;
  content: string;
  created_at: string;
}

export interface EvidenceCreateRequest {
  evidence_type: EvidenceType;
  reference_id: string;
  summary: string;
}

export interface EvidenceOut {
  id: string;
  case_id: string;
  added_by: string | null;
  evidence_type: string;
  reference_id: string;
  summary: string;
  created_at: string;
}

export interface CaseActivityOut {
  id: string;
  case_id: string;
  actor_id: string | null;
  activity_type: string;
  description: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface VerificationInitiateRequest {
  verification_method: VerificationMethod;
  analyst_notes?: string | null;
}

export interface VerificationCompleteRequest {
  outcome: VerificationOutcome;
  analyst_notes?: string | null;
  update_case_status?: boolean;
}

export interface VerificationOut {
  id: string;
  case_id: string;
  customer_id: string;
  initiated_by: string | null;
  verification_method: string;
  verification_status: string;
  outcome: string;
  analyst_notes: string | null;
  initiated_at: string;
  completed_at: string | null;
}

/* -------------------------------------------------------------------------- */
/* Dashboard & Health                                                         */
/* -------------------------------------------------------------------------- */

export interface DashboardSummaryOut {
  open_alerts: number;
  acknowledged_alerts: number;
  critical_alerts: number;
  open_cases: number;
  in_progress_cases: number;
  escalated_cases: number;
  high_risk_customers: number;
  total_transactions: number;
  alerts_by_risk_level: Record<string, number>;
  cases_by_status: Record<string, number>;
  recent_alerts: AlertOut[];
  recent_cases: CaseOut[];
}

export interface HealthOut {
  status: string;
  database: string;
  api_version: string;
}

/* -------------------------------------------------------------------------- */
/* Phase 6: Analytics, Operations, Reporting & Shift Handovers                */
/* -------------------------------------------------------------------------- */

export interface CountBucket {
  label: string;
  count: number;
}

export interface TimeSeriesBucket {
  date: string;
  count: number;
}

export interface FraudAnalyticsOut {
  total_transactions: number;
  suspicious_transactions: number;
  transaction_fraud_alerts: number;
  high_risk_transactions: number;
  transactions_by_status: CountBucket[];
  fraud_alerts_over_time: TimeSeriesBucket[];
}

export interface AtoAnalyticsOut {
  total_login_events: number;
  failed_or_blocked_logins: number;
  ato_alerts: number;
  untrusted_device_logins: number;
  password_change_events: number;
  ato_trends_over_time: TimeSeriesBucket[];
}

export interface RiskTrendBucket {
  date: string;
  average_score: number;
  count: number;
}

export interface RiskOutcomeCrossTab {
  risk_level: string;
  resolution_outcome: string;
  count: number;
}

export interface RiskAnalyticsOut {
  alerts_by_risk_level: CountBucket[];
  risk_score_distribution: CountBucket[];
  risk_trends_over_time: RiskTrendBucket[];
  risk_level_vs_case_outcome: RiskOutcomeCrossTab[];
}

export interface RuleFalsePositiveStat {
  rule_code: string;
  rule_name: string;
  alert_count: number;
  false_positive_count: number;
  false_positive_rate_percent: number;
}

export interface FalsePositiveAnalyticsOut {
  total_alerts: number;
  resolved_false_positive_alerts: number;
  false_positive_rate_percent: number;
  formula_description: string;
  by_rule: RuleFalsePositiveStat[];
}

export interface RuleEffectivenessItem {
  rule_code: string;
  rule_name: string;
  rule_category: string;
  is_enabled: boolean;
  alert_count: number;
  linked_case_count: number;
  confirmed_fraud_count: number;
  false_positive_count: number;
}

export interface RuleEffectivenessOut {
  total_rules: number;
  rules: RuleEffectivenessItem[];
}

export interface AnalystWorkloadItem {
  analyst_id: string;
  username: string;
  active_cases: number;
  resolved_cases: number;
}

export interface OperationalMetricsOut {
  average_alert_ack_minutes: number | null;
  average_alert_resolve_minutes: number | null;
  average_case_resolve_minutes: number | null;
  open_and_unresolved_cases: number;
  alert_backlog: number;
  alerts_by_status: CountBucket[];
  cases_by_status: CountBucket[];
  analyst_workload: AnalystWorkloadItem[];
}

export type ReportPeriod = 'DAILY' | 'WEEKLY' | 'MONTHLY';

export interface ReportSummaryOut {
  reporting_period: ReportPeriod;
  start_date: string;
  end_date: string;
  generated_at: string;
  fraud_analytics: FraudAnalyticsOut;
  ato_analytics: AtoAnalyticsOut;
  risk_analytics: RiskAnalyticsOut;
  false_positive_analytics: FalsePositiveAnalyticsOut;
  rule_effectiveness: RuleEffectivenessOut;
  operational_metrics: OperationalMetricsOut;
  explanations: string[];
}

export interface HandoverCreateRequest {
  incoming_analyst_id?: string | null;
  shift_start: string;
  shift_end: string;
  summary: string;
  critical_incidents_summary?: string | null;
  outstanding_actions?: string | null;
  alert_ids?: string[];
  case_ids?: string[];
  important_note_ids?: string[];
}

export interface HandoverOut {
  id: string;
  handover_reference: string;
  outgoing_analyst_id: string;
  incoming_analyst_id: string | null;
  shift_start: string;
  shift_end: string;
  summary: string;
  critical_incidents_summary: string | null;
  outstanding_actions: string | null;
  important_note_ids: string[];
  alert_ids: string[];
  case_ids: string[];
  created_at: string;
}
