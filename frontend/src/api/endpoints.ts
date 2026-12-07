import { apiClient } from './client';
import type {
  AccountOut,
  AlertOut,
  AlertResolveRequest,
  AtoAnalyticsOut,
  BeneficiaryOut,
  CardOut,
  CaseActivityOut,
  CaseAssignRequest,
  CaseCreateRequest,
  CaseOut,
  CaseResolveRequest,
  CaseStatusRequest,
  CaseUpdateRequest,
  CorrelationEvaluateRequest,
  CorrelationEvaluateResponse,
  CorrelationResultOut,
  CustomerOut,
  CustomerSecurityEvaluateRequest,
  CustomerTransactionsEvaluateRequest,
  DashboardSummaryOut,
  DetectionEvaluationResponse,
  DeviceOut,
  EvidenceCreateRequest,
  EvidenceOut,
  FalsePositiveAnalyticsOut,
  FraudAnalyticsOut,
  FraudRuleCreate,
  FraudRuleOut,
  FraudRuleUpdate,
  HandoverCreateRequest,
  HandoverOut,
  HealthOut,
  LoginEventOut,
  LogoutResponse,
  NoteCreateRequest,
  NoteOut,
  OperationalMetricsOut,
  PaginatedResponse,
  ReportPeriod,
  ReportSummaryOut,
  RiskAnalyticsOut,
  RiskAssessmentOut,
  RiskEvaluateRequest,
  RiskEvaluateResponse,
  RiskScoringConfigData,
  RuleEffectivenessOut,
  SingleRuleEvaluateRequest,
  TokenResponse,
  TransactionEvaluateRequest,
  TransactionOut,
  UserCreate,
  UserOut,
  VerificationCompleteRequest,
  VerificationInitiateRequest,
  VerificationOut,
} from '../types/api';

export interface PaginationParams {
  limit?: number;
  offset?: number;
}

/* -------------------------------------------------------------------------- */
/* Authentication                                                             */
/* -------------------------------------------------------------------------- */

export const authApi = {
  async login(username: string, password: string): Promise<TokenResponse> {
    const body = new URLSearchParams();
    body.set('username', username);
    body.set('password', password);
    const { data } = await apiClient.post<TokenResponse>('/auth/login', body, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    return data;
  },

  async me(): Promise<UserOut> {
    const { data } = await apiClient.get<UserOut>('/auth/me');
    return data;
  },

  async logout(): Promise<LogoutResponse> {
    const { data } = await apiClient.post<LogoutResponse>('/auth/logout');
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Dashboard & Health                                                         */
/* -------------------------------------------------------------------------- */

export const dashboardApi = {
  async getSummary(): Promise<DashboardSummaryOut> {
    const { data } = await apiClient.get<DashboardSummaryOut>('/dashboard/summary');
    return data;
  },
};

export const healthApi = {
  async check(): Promise<HealthOut> {
    const { data } = await apiClient.get<HealthOut>('/health');
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Alerts                                                                     */
/* -------------------------------------------------------------------------- */

export interface AlertListParams extends PaginationParams {
  status?: string;
  priority?: string;
  risk_level?: string;
  customer_id?: string;
}

export const alertsApi = {
  async list(params?: AlertListParams): Promise<PaginatedResponse<AlertOut>> {
    const { data } = await apiClient.get<PaginatedResponse<AlertOut>>('/alerts', { params });
    return data;
  },

  async get(alertId: string): Promise<AlertOut> {
    const { data } = await apiClient.get<AlertOut>(`/alerts/${alertId}`);
    return data;
  },

  async acknowledge(alertId: string): Promise<AlertOut> {
    const { data } = await apiClient.post<AlertOut>(`/alerts/${alertId}/acknowledge`);
    return data;
  },

  async resolve(alertId: string, payload?: AlertResolveRequest): Promise<AlertOut> {
    const { data } = await apiClient.post<AlertOut>(`/alerts/${alertId}/resolve`, payload ?? {});
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Risk Scoring                                                               */
/* -------------------------------------------------------------------------- */

export const riskApi = {
  async evaluateCustomer(
    customerId: string,
    payload?: RiskEvaluateRequest,
  ): Promise<RiskEvaluateResponse> {
    const { data } = await apiClient.post<RiskEvaluateResponse>(
      `/risk/customers/${customerId}/evaluate`,
      payload ?? {},
    );
    return data;
  },

  async getCustomerLatest(customerId: string): Promise<RiskAssessmentOut> {
    const { data } = await apiClient.get<RiskAssessmentOut>(
      `/risk/customers/${customerId}/latest`,
    );
    return data;
  },

  async getConfig(): Promise<RiskScoringConfigData> {
    const { data } = await apiClient.get<RiskScoringConfigData>('/risk/config');
    return data;
  },

  async updateConfig(payload: RiskScoringConfigData): Promise<RiskScoringConfigData> {
    const { data } = await apiClient.put<RiskScoringConfigData>('/risk/config', payload);
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Correlation                                                                */
/* -------------------------------------------------------------------------- */

export const correlationApi = {
  async evaluateCustomer(
    customerId: string,
    payload?: CorrelationEvaluateRequest,
  ): Promise<CorrelationEvaluateResponse> {
    const { data } = await apiClient.post<CorrelationEvaluateResponse>(
      `/correlation/customers/${customerId}/evaluate`,
      payload ?? {},
    );
    return data;
  },

  async listCustomerResults(
    customerId: string,
    params?: PaginationParams,
  ): Promise<PaginatedResponse<CorrelationResultOut>> {
    const { data } = await apiClient.get<PaginatedResponse<CorrelationResultOut>>(
      `/correlation/customers/${customerId}`,
      { params },
    );
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Detection                                                                  */
/* -------------------------------------------------------------------------- */

export const detectionApi = {
  async evaluateTransaction(
    transactionId: string,
    payload?: TransactionEvaluateRequest,
  ): Promise<DetectionEvaluationResponse> {
    const { data } = await apiClient.post<DetectionEvaluationResponse>(
      `/detection/transactions/${transactionId}/evaluate`,
      payload ?? {},
    );
    return data;
  },

  async evaluateCustomerTransactions(
    customerId: string,
    payload?: CustomerTransactionsEvaluateRequest,
  ): Promise<DetectionEvaluationResponse> {
    const { data } = await apiClient.post<DetectionEvaluationResponse>(
      `/detection/customers/${customerId}/transactions/evaluate`,
      payload ?? {},
    );
    return data;
  },

  async evaluateCustomerAccountSecurity(
    customerId: string,
    payload?: CustomerSecurityEvaluateRequest,
  ): Promise<DetectionEvaluationResponse> {
    const { data } = await apiClient.post<DetectionEvaluationResponse>(
      `/detection/customers/${customerId}/account-security/evaluate`,
      payload ?? {},
    );
    return data;
  },

  async listRules(
    params?: PaginationParams & { category?: string; is_enabled?: boolean },
  ): Promise<PaginatedResponse<FraudRuleOut>> {
    const { data } = await apiClient.get<PaginatedResponse<FraudRuleOut>>('/detection/rules', {
      params,
    });
    return data;
  },

  async getRule(ruleCode: string): Promise<FraudRuleOut> {
    const { data } = await apiClient.get<FraudRuleOut>(`/detection/rules/${ruleCode}`);
    return data;
  },

  async evaluateSingleRule(
    ruleCode: string,
    payload: SingleRuleEvaluateRequest,
  ): Promise<DetectionEvaluationResponse> {
    const { data } = await apiClient.post<DetectionEvaluationResponse>(
      `/detection/rules/${ruleCode}/evaluate`,
      payload,
    );
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Cases (all 15 endpoints)                                                   */
/* -------------------------------------------------------------------------- */

export interface CaseListParams extends PaginationParams {
  status?: string;
  priority?: string;
  customer_id?: string;
  assigned_analyst_id?: string;
}

export const casesApi = {
  async create(payload: CaseCreateRequest): Promise<CaseOut> {
    const { data } = await apiClient.post<CaseOut>('/cases', payload);
    return data;
  },

  async list(params?: CaseListParams): Promise<PaginatedResponse<CaseOut>> {
    const { data } = await apiClient.get<PaginatedResponse<CaseOut>>('/cases', { params });
    return data;
  },

  async get(caseId: string): Promise<CaseOut> {
    const { data } = await apiClient.get<CaseOut>(`/cases/${caseId}`);
    return data;
  },

  async update(caseId: string, payload: CaseUpdateRequest): Promise<CaseOut> {
    const { data } = await apiClient.patch<CaseOut>(`/cases/${caseId}`, payload);
    return data;
  },

  async assign(caseId: string, payload: CaseAssignRequest): Promise<CaseOut> {
    const { data } = await apiClient.post<CaseOut>(`/cases/${caseId}/assign`, payload);
    return data;
  },

  async updateStatus(caseId: string, payload: CaseStatusRequest): Promise<CaseOut> {
    const { data } = await apiClient.post<CaseOut>(`/cases/${caseId}/status`, payload);
    return data;
  },

  async resolve(caseId: string, payload: CaseResolveRequest): Promise<CaseOut> {
    const { data } = await apiClient.post<CaseOut>(`/cases/${caseId}/resolve`, payload);
    return data;
  },

  async addNote(caseId: string, payload: NoteCreateRequest): Promise<NoteOut> {
    const { data } = await apiClient.post<NoteOut>(`/cases/${caseId}/notes`, payload);
    return data;
  },

  async listNotes(caseId: string, params?: PaginationParams): Promise<PaginatedResponse<NoteOut>> {
    const { data } = await apiClient.get<PaginatedResponse<NoteOut>>(`/cases/${caseId}/notes`, {
      params,
    });
    return data;
  },

  async addEvidence(caseId: string, payload: EvidenceCreateRequest): Promise<EvidenceOut> {
    const { data } = await apiClient.post<EvidenceOut>(`/cases/${caseId}/evidence`, payload);
    return data;
  },

  async listEvidence(
    caseId: string,
    params?: PaginationParams,
  ): Promise<PaginatedResponse<EvidenceOut>> {
    const { data } = await apiClient.get<PaginatedResponse<EvidenceOut>>(
      `/cases/${caseId}/evidence`,
      { params },
    );
    return data;
  },

  async getTimeline(
    caseId: string,
    params?: PaginationParams,
  ): Promise<PaginatedResponse<CaseActivityOut>> {
    const { data } = await apiClient.get<PaginatedResponse<CaseActivityOut>>(
      `/cases/${caseId}/timeline`,
      { params },
    );
    return data;
  },

  async initiateVerification(
    caseId: string,
    payload: VerificationInitiateRequest,
  ): Promise<VerificationOut> {
    const { data } = await apiClient.post<VerificationOut>(
      `/cases/${caseId}/verifications`,
      payload,
    );
    return data;
  },

  async listVerifications(
    caseId: string,
    params?: PaginationParams,
  ): Promise<PaginatedResponse<VerificationOut>> {
    const { data } = await apiClient.get<PaginatedResponse<VerificationOut>>(
      `/cases/${caseId}/verifications`,
      { params },
    );
    return data;
  },

  async completeVerification(
    caseId: string,
    verificationId: string,
    payload: VerificationCompleteRequest,
  ): Promise<VerificationOut> {
    const { data } = await apiClient.post<VerificationOut>(
      `/cases/${caseId}/verifications/${verificationId}/complete`,
      payload,
    );
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Customers, Accounts, Cards, Devices, Beneficiaries                         */
/* -------------------------------------------------------------------------- */

export interface CustomerListParams extends PaginationParams {
  search?: string;
  customer_status?: string;
}

export const customersApi = {
  async list(params?: CustomerListParams): Promise<PaginatedResponse<CustomerOut>> {
    const { data } = await apiClient.get<PaginatedResponse<CustomerOut>>('/customers', { params });
    return data;
  },

  async get(customerId: string): Promise<CustomerOut> {
    const { data } = await apiClient.get<CustomerOut>(`/customers/${customerId}`);
    return data;
  },
};

export const accountsApi = {
  async list(
    params?: PaginationParams & { customer_id?: string; account_status?: string },
  ): Promise<PaginatedResponse<AccountOut>> {
    const { data } = await apiClient.get<PaginatedResponse<AccountOut>>('/accounts', { params });
    return data;
  },

  async get(accountId: string): Promise<AccountOut> {
    const { data } = await apiClient.get<AccountOut>(`/accounts/${accountId}`);
    return data;
  },
};

export const cardsApi = {
  async list(
    params?: PaginationParams & { account_id?: string; card_status?: string },
  ): Promise<PaginatedResponse<CardOut>> {
    const { data } = await apiClient.get<PaginatedResponse<CardOut>>('/cards', { params });
    return data;
  },

  async get(cardId: string): Promise<CardOut> {
    const { data } = await apiClient.get<CardOut>(`/cards/${cardId}`);
    return data;
  },
};

export const devicesApi = {
  async list(
    params?: PaginationParams & { customer_id?: string; is_trusted?: boolean },
  ): Promise<PaginatedResponse<DeviceOut>> {
    const { data } = await apiClient.get<PaginatedResponse<DeviceOut>>('/devices', { params });
    return data;
  },

  async get(deviceId: string): Promise<DeviceOut> {
    const { data } = await apiClient.get<DeviceOut>(`/devices/${deviceId}`);
    return data;
  },
};

export const beneficiariesApi = {
  async list(
    params?: PaginationParams & { customer_id?: string; is_active?: boolean },
  ): Promise<PaginatedResponse<BeneficiaryOut>> {
    const { data } = await apiClient.get<PaginatedResponse<BeneficiaryOut>>('/beneficiaries', {
      params,
    });
    return data;
  },

  async get(beneficiaryId: string): Promise<BeneficiaryOut> {
    const { data } = await apiClient.get<BeneficiaryOut>(`/beneficiaries/${beneficiaryId}`);
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Transactions & Login Events                                                */
/* -------------------------------------------------------------------------- */

export interface TransactionListParams extends PaginationParams {
  customer_id?: string;
  account_id?: string;
  transaction_status?: string;
  country_code?: string;
}

export const transactionsApi = {
  async list(params?: TransactionListParams): Promise<PaginatedResponse<TransactionOut>> {
    const { data } = await apiClient.get<PaginatedResponse<TransactionOut>>('/transactions', {
      params,
    });
    return data;
  },

  async get(transactionId: string): Promise<TransactionOut> {
    const { data } = await apiClient.get<TransactionOut>(`/transactions/${transactionId}`);
    return data;
  },
};

export interface LoginEventListParams extends PaginationParams {
  customer_id?: string;
  authentication_status?: string;
  country_code?: string;
}

export const loginEventsApi = {
  async list(params?: LoginEventListParams): Promise<PaginatedResponse<LoginEventOut>> {
    const { data } = await apiClient.get<PaginatedResponse<LoginEventOut>>('/login-events', {
      params,
    });
    return data;
  },

  async get(eventId: string): Promise<LoginEventOut> {
    const { data } = await apiClient.get<LoginEventOut>(`/login-events/${eventId}`);
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Fraud Rules (Admin & Read)                                                 */
/* -------------------------------------------------------------------------- */

export const fraudRulesApi = {
  async list(
    params?: PaginationParams & { rule_category?: string; is_enabled?: boolean },
  ): Promise<PaginatedResponse<FraudRuleOut>> {
    const { data } = await apiClient.get<PaginatedResponse<FraudRuleOut>>('/fraud-rules', {
      params,
    });
    return data;
  },

  async get(ruleId: string): Promise<FraudRuleOut> {
    const { data } = await apiClient.get<FraudRuleOut>(`/fraud-rules/${ruleId}`);
    return data;
  },

  async create(payload: FraudRuleCreate): Promise<FraudRuleOut> {
    const { data } = await apiClient.post<FraudRuleOut>('/fraud-rules', payload);
    return data;
  },

  async update(ruleId: string, payload: FraudRuleUpdate): Promise<FraudRuleOut> {
    const { data } = await apiClient.patch<FraudRuleOut>(`/fraud-rules/${ruleId}`, payload);
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Users (Admin)                                                              */
/* -------------------------------------------------------------------------- */

export const usersApi = {
  async list(params?: PaginationParams): Promise<PaginatedResponse<UserOut>> {
    const { data } = await apiClient.get<PaginatedResponse<UserOut>>('/users', { params });
    return data;
  },

  async create(payload: UserCreate): Promise<UserOut> {
    const { data } = await apiClient.post<UserOut>('/users', payload);
    return data;
  },
};

/* -------------------------------------------------------------------------- */
/* Phase 6: Analytics, Operations, Reporting & Shift Handovers                */
/* -------------------------------------------------------------------------- */

export interface DateRangeParams {
  start_date?: string;
  end_date?: string;
}

export const analyticsApi = {
  async getFraud(params?: DateRangeParams): Promise<FraudAnalyticsOut> {
    const { data } = await apiClient.get<FraudAnalyticsOut>('/analytics/fraud', { params });
    return data;
  },

  async getAto(params?: DateRangeParams): Promise<AtoAnalyticsOut> {
    const { data } = await apiClient.get<AtoAnalyticsOut>('/analytics/ato', { params });
    return data;
  },

  async getRisk(params?: DateRangeParams): Promise<RiskAnalyticsOut> {
    const { data } = await apiClient.get<RiskAnalyticsOut>('/analytics/risk', { params });
    return data;
  },

  async getFalsePositives(params?: DateRangeParams): Promise<FalsePositiveAnalyticsOut> {
    const { data } = await apiClient.get<FalsePositiveAnalyticsOut>(
      '/analytics/false-positives',
      { params },
    );
    return data;
  },

  async getRules(params?: DateRangeParams): Promise<RuleEffectivenessOut> {
    const { data } = await apiClient.get<RuleEffectivenessOut>('/analytics/rules', { params });
    return data;
  },
};

export const operationsApi = {
  async getMetrics(params?: DateRangeParams): Promise<OperationalMetricsOut> {
    const { data } = await apiClient.get<OperationalMetricsOut>('/operations/metrics', {
      params,
    });
    return data;
  },
};

export interface ReportSummaryParams extends DateRangeParams {
  period?: ReportPeriod;
}

export interface ReportExportParams extends DateRangeParams {
  period?: ReportPeriod;
  format: 'csv' | 'pdf';
}

export const reportsApi = {
  async getSummary(params?: ReportSummaryParams): Promise<ReportSummaryOut> {
    const { data } = await apiClient.get<ReportSummaryOut>('/reports', { params });
    return data;
  },

  async exportReport(params: ReportExportParams): Promise<Blob> {
    const { data } = await apiClient.get<Blob>('/reports/export', {
      params,
      responseType: 'blob',
    });
    return data;
  },
};

export const handoversApi = {
  async list(params?: PaginationParams): Promise<PaginatedResponse<HandoverOut>> {
    const { data } = await apiClient.get<PaginatedResponse<HandoverOut>>('/handovers', {
      params,
    });
    return data;
  },

  async get(handoverId: string): Promise<HandoverOut> {
    const { data } = await apiClient.get<HandoverOut>(`/handovers/${handoverId}`);
    return data;
  },

  async create(payload: HandoverCreateRequest): Promise<HandoverOut> {
    const { data } = await apiClient.post<HandoverOut>('/handovers', payload);
    return data;
  },
};
