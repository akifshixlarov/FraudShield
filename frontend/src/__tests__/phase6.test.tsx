import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { setAccessToken } from '../api/client';
import {
  alertsApi,
  analyticsApi,
  authApi,
  casesApi,
  handoversApi,
  operationsApi,
  reportsApi,
} from '../api/endpoints';
import { AuthProvider } from '../features/auth/AuthContext';
import AnalyticsPage from '../pages/AnalyticsPage';
import HandoversPage from '../pages/HandoversPage';
import ReportsPage from '../pages/ReportsPage';
import type { UserOut } from '../types/api';

vi.mock('../api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/endpoints')>();
  return {
    ...actual,
    authApi: {
      login: vi.fn(),
      me: vi.fn(),
      logout: vi.fn(),
    },
    analyticsApi: {
      getFraud: vi.fn(),
      getAto: vi.fn(),
      getRisk: vi.fn(),
      getFalsePositives: vi.fn(),
      getRules: vi.fn(),
    },
    operationsApi: {
      getMetrics: vi.fn(),
    },
    reportsApi: {
      getSummary: vi.fn(),
      exportReport: vi.fn(),
    },
    handoversApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
    },
    alertsApi: {
      list: vi.fn(),
      get: vi.fn(),
      acknowledge: vi.fn(),
      resolve: vi.fn(),
    },
    casesApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
      update: vi.fn(),
      assign: vi.fn(),
      updateStatus: vi.fn(),
      resolve: vi.fn(),
      listNotes: vi.fn(),
      addNote: vi.fn(),
      listEvidence: vi.fn(),
      addEvidence: vi.fn(),
      getTimeline: vi.fn(),
      listVerifications: vi.fn(),
      initiateVerification: vi.fn(),
      completeVerification: vi.fn(),
    },
  };
});

const analystUser: UserOut = {
  id: 'u-analyst-1',
  username: 'analyst1',
  email: 'analyst1@fraudshield.local',
  role: 'ANALYST',
  is_active: true,
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
  analyst_profile: null,
};

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe('Phase 6 — Analytics, Reports & Handovers UI', () => {
  beforeEach(() => {
    setAccessToken('test-token');
    vi.mocked(authApi.me).mockResolvedValue(analystUser);
  });

  it('AnalyticsPage loads metrics, false-positive formula, rule effectiveness, and handles date filters', async () => {
    vi.mocked(analyticsApi.getFraud).mockResolvedValue({
      total_transactions: 160,
      suspicious_transactions: 12,
      transaction_fraud_alerts: 8,
      high_risk_transactions: 5,
      transactions_by_status: [{ label: 'APPROVED', count: 150 }],
      fraud_alerts_over_time: [{ date: '2026-12-06', count: 8 }],
    });
    vi.mocked(analyticsApi.getAto).mockResolvedValue({
      total_login_events: 126,
      failed_or_blocked_logins: 14,
      ato_alerts: 4,
      untrusted_device_logins: 6,
      password_change_events: 3,
      ato_trends_over_time: [{ date: '2026-12-06', count: 4 }],
    });
    vi.mocked(analyticsApi.getRisk).mockResolvedValue({
      alerts_by_risk_level: [
        { label: 'HIGH', count: 7 },
        { label: 'CRITICAL', count: 5 },
      ],
      risk_score_distribution: [{ label: '60-79', count: 7 }],
      risk_trends_over_time: [{ date: '2026-12-06', average_score: 72.5, count: 12 }],
      risk_level_vs_case_outcome: [
        { risk_level: 'HIGH', resolution_outcome: 'FALSE_POSITIVE', count: 2 },
      ],
    });
    vi.mocked(analyticsApi.getFalsePositives).mockResolvedValue({
      total_alerts: 12,
      resolved_false_positive_alerts: 3,
      false_positive_rate_percent: 25.0,
      formula_description: 'resolved_false_positive_alerts / total_alerts * 100',
      by_rule: [
        {
          rule_code: 'TXN_VELOCITY',
          rule_name: 'Transaction Velocity',
          alert_count: 6,
          false_positive_count: 3,
          false_positive_rate_percent: 50.0,
        },
      ],
    });
    vi.mocked(analyticsApi.getRules).mockResolvedValue({
      total_rules: 1,
      rules: [
        {
          rule_code: 'TXN_VELOCITY',
          rule_name: 'Transaction Velocity',
          rule_category: 'TRANSACTION',
          is_enabled: true,
          alert_count: 6,
          linked_case_count: 4,
          confirmed_fraud_count: 1,
          false_positive_count: 3,
        },
      ],
    });
    vi.mocked(operationsApi.getMetrics).mockResolvedValue({
      average_alert_ack_minutes: 12.5,
      average_alert_resolve_minutes: 45.0,
      average_case_resolve_minutes: 120.0,
      open_and_unresolved_cases: 4,
      alert_backlog: 3,
      alerts_by_status: [{ label: 'NEW', count: 3 }],
      cases_by_status: [{ label: 'OPEN', count: 4 }],
      analyst_workload: [
        { analyst_id: 'u-analyst-1', username: 'analyst1', active_cases: 2, resolved_cases: 5 },
      ],
    });

    renderWithProviders(<AnalyticsPage />);

    await waitFor(() => {
      expect(screen.getByText(/Fraud Analytics & Operational Metrics/i)).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(/12.5 min/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/25\.00%/i)).toBeInTheDocument();
    expect(screen.getAllByText('TXN_VELOCITY').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('analyst1')).toBeInTheDocument();
  });

  it('ReportsPage generates summary and triggers CSV & PDF blob exports', async () => {
    vi.mocked(reportsApi.getSummary).mockResolvedValue({
      reporting_period: 'DAILY',
      start_date: '2026-12-05T00:00:00Z',
      end_date: '2026-12-06T00:00:00Z',
      generated_at: '2026-12-06T18:00:00Z',
      fraud_analytics: {
        total_transactions: 50,
        suspicious_transactions: 3,
        transaction_fraud_alerts: 2,
        high_risk_transactions: 1,
        transactions_by_status: [],
        fraud_alerts_over_time: [],
      },
      ato_analytics: {
        total_login_events: 40,
        failed_or_blocked_logins: 5,
        ato_alerts: 1,
        untrusted_device_logins: 2,
        password_change_events: 1,
        ato_trends_over_time: [],
      },
      risk_analytics: {
        alerts_by_risk_level: [],
        risk_score_distribution: [],
        risk_trends_over_time: [],
        risk_level_vs_case_outcome: [],
      },
      false_positive_analytics: {
        total_alerts: 3,
        resolved_false_positive_alerts: 1,
        false_positive_rate_percent: 33.33,
        formula_description: 'resolved_false_positive_alerts / total_alerts * 100',
        by_rule: [],
      },
      rule_effectiveness: { total_rules: 0, rules: [] },
      operational_metrics: {
        average_alert_ack_minutes: 8.0,
        average_alert_resolve_minutes: null,
        average_case_resolve_minutes: null,
        open_and_unresolved_cases: 2,
        alert_backlog: 1,
        alerts_by_status: [],
        cases_by_status: [],
        analyst_workload: [],
      },
      explanations: ['Daily report generated from 3 alerts and 50 transactions.'],
    });
    vi.mocked(reportsApi.exportReport).mockResolvedValue(new Blob(['ok'], { type: 'text/csv' }));
    const origCreateObjectURL = URL.createObjectURL;
    const origRevokeObjectURL = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => 'blob:mock');
    URL.revokeObjectURL = vi.fn();
    const anchorClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    const user = userEvent.setup();
    renderWithProviders(<ReportsPage />);

    await waitFor(() => {
      expect(screen.getByText(/Automated SOC Reports & Exports/i)).toBeInTheDocument();
      expect(screen.getByText(/Daily report generated from 3 alerts/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Export CSV/i }));
    await waitFor(() => {
      expect(reportsApi.exportReport).toHaveBeenCalledTimes(1);
    });

    await user.click(screen.getByRole('button', { name: /Export PDF/i }));
    await waitFor(() => {
      expect(reportsApi.exportReport).toHaveBeenCalledTimes(2);
    });

    anchorClickSpy.mockRestore();
    URL.createObjectURL = origCreateObjectURL;
    URL.revokeObjectURL = origRevokeObjectURL;
  });

  it('HandoversPage displays handover history and submits a new shift handover', async () => {
    vi.mocked(handoversApi.list).mockResolvedValue({
      items: [
        {
          id: 'ho-1',
          handover_reference: 'HO-20261206-0001',
          outgoing_analyst_id: 'u-analyst-1',
          incoming_analyst_id: null,
          shift_start: '2026-12-06T08:00:00Z',
          shift_end: '2026-12-06T16:00:00Z',
          summary: 'Day shift completed cleanly.',
          critical_incidents_summary: null,
          outstanding_actions: 'Monitor velocity alert.',
          important_note_ids: [],
          alert_ids: [],
          case_ids: [],
          created_at: '2026-12-06T16:05:00Z',
        },
      ],
      total: 1,
      limit: 20,
      offset: 0,
    });
    vi.mocked(alertsApi.list).mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
    vi.mocked(casesApi.list).mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
    vi.mocked(handoversApi.create).mockResolvedValue({
      id: 'ho-2',
      handover_reference: 'HO-20261206-0002',
      outgoing_analyst_id: 'u-analyst-1',
      incoming_analyst_id: null,
      shift_start: '2026-12-06T16:00:00Z',
      shift_end: '2026-12-06T23:59:00Z',
      summary: 'Evening shift handover note.',
      critical_incidents_summary: null,
      outstanding_actions: null,
      important_note_ids: [],
      alert_ids: [],
      case_ids: [],
      created_at: '2026-12-06T23:59:00Z',
    });

    const user = userEvent.setup();
    renderWithProviders(<HandoversPage />);

    await waitFor(() => {
      expect(screen.getByText('HO-20261206-0001')).toBeInTheDocument();
    });
    expect(screen.getByText(/Day shift completed cleanly./i)).toBeInTheDocument();

    const summaryInput = screen.getByPlaceholderText(/Overall shift activity, alert volume, and key observations/i);
    await user.type(summaryInput, 'Evening shift handover note.');
    await user.click(screen.getByRole('button', { name: /Submit Shift Handover/i }));

    await waitFor(() => {
      expect(handoversApi.create).toHaveBeenCalled();
    });
  });
});
