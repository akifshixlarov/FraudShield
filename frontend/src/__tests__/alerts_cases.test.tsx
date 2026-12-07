import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import {
  alertsApi,
  authApi,
  casesApi,
  correlationApi,
  customersApi,
  riskApi,
} from '../api/endpoints';
import { AuthProvider } from '../features/auth/AuthContext';
import AlertDetailPage from '../pages/AlertDetailPage';
import AlertsPage from '../pages/AlertsPage';
import { CaseDetailPage } from '../pages/CaseDetailPage';
import { CasesPage } from '../pages/CasesPage';
import type { AlertOut, CaseOut, CustomerOut, UserOut } from '../types/api';

vi.mock('../api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/endpoints')>();
  return {
    ...actual,
    authApi: {
      login: vi.fn(),
      me: vi.fn(),
      logout: vi.fn(),
    },
    alertsApi: {
      list: vi.fn(),
      get: vi.fn(),
      acknowledge: vi.fn(),
      resolve: vi.fn(),
    },
    casesApi: {
      create: vi.fn(),
      list: vi.fn(),
      get: vi.fn(),
      update: vi.fn(),
      assign: vi.fn(),
      updateStatus: vi.fn(),
      resolve: vi.fn(),
      addNote: vi.fn(),
      listNotes: vi.fn(),
      addEvidence: vi.fn(),
      listEvidence: vi.fn(),
      getTimeline: vi.fn(),
      initiateVerification: vi.fn(),
      listVerifications: vi.fn(),
      completeVerification: vi.fn(),
    },
    customersApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    riskApi: {
      evaluateCustomer: vi.fn(),
      getCustomerLatest: vi.fn(),
      getConfig: vi.fn(),
      updateConfig: vi.fn(),
    },
    correlationApi: {
      evaluateCustomer: vi.fn(),
      listCustomerResults: vi.fn(),
    },
    usersApi: {
      list: vi.fn(),
      create: vi.fn(),
    },
  };
});

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
}

function renderWithProviders(
  ui: React.ReactElement,
  { initialEntries = ['/'] }: { initialEntries?: string[] } = {},
) {
  const queryClient = createTestQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

const MOCK_USER: UserOut = {
  id: 'user-1',
  username: 'analyst1',
  email: 'analyst1@fraudshield.local',
  role: 'ANALYST',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  analyst_profile: null,
};

const MOCK_ALERT: AlertOut = {
  id: 'alert-uuid-1001',
  customer_id: 'cust-uuid-2001',
  risk_assessment_id: 'risk-uuid-3001',
  correlation_result_id: null,
  dedup_key: 'dedup-cust-2001-high-amount',
  related_transaction_ids: ['tx-uuid-4001'],
  related_rule_codes: ['HIGH_AMOUNT_TX', 'GEO_VELOCITY'],
  risk_score: 88,
  risk_level: 'HIGH',
  priority: 'CRITICAL',
  status: 'NEW',
  title: 'High-Value Cross-Border Card Spend',
  description: 'Transaction exceeded 3x baseline amount from a new country.',
  evidence: {
    amount_usd: 9500,
    country_mismatch: true,
    merchant: 'Luxury Watch Co',
  },
  acknowledged_by: null,
  acknowledged_at: null,
  resolved_by: null,
  resolved_at: null,
  resolution_note: null,
  created_at: '2026-02-01T10:15:00Z',
  updated_at: '2026-02-01T10:15:00Z',
};

const MOCK_CUSTOMER: CustomerOut = {
  id: 'cust-uuid-2001',
  customer_reference: 'CUST-9001',
  first_name: 'Jane',
  last_name: 'Doe',
  email: 'jane.doe@example.com',
  phone_number: '+1-555-0199',
  customer_status: 'ACTIVE',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

const MOCK_CASE: CaseOut = {
  id: 'case-uuid-5001',
  case_reference: 'CASE-2026-0001',
  customer_id: 'cust-uuid-2001',
  primary_alert_id: 'alert-uuid-1001',
  assigned_analyst_id: 'user-1',
  created_by: 'user-1',
  title: 'Investigate Cross-Border Card Spend',
  description: 'Review high-risk card transaction and verify with customer.',
  priority: 'HIGH',
  status: 'IN_PROGRESS',
  resolution_outcome: null,
  resolution_explanation: null,
  resolved_by: null,
  resolved_at: null,
  closed_at: null,
  created_at: '2026-02-01T11:00:00Z',
  updated_at: '2026-02-01T12:00:00Z',
};

describe('Alerts & Cases Workflows', () => {
  beforeEach(() => {
    vi.mocked(authApi.me).mockResolvedValue(MOCK_USER);
  });

  describe('AlertsPage', () => {
    it('renders alerts list and applies status and risk level filters', async () => {
      const user = userEvent.setup();
      vi.mocked(alertsApi.list).mockResolvedValue({
        items: [MOCK_ALERT],
        total: 1,
        limit: 20,
        offset: 0,
      });

      renderWithProviders(<AlertsPage />);

      expect(
        await screen.findByText('High-Value Cross-Border Card Spend'),
      ).toBeInTheDocument();
      expect(screen.getByText('88')).toBeInTheDocument();

      const statusSelect = screen.getByLabelText(/Status/i);
      const riskSelect = screen.getByLabelText(/Risk Level/i);

      await user.selectOptions(statusSelect, 'NEW');
      await user.selectOptions(riskSelect, 'CRITICAL');

      await waitFor(() => {
        expect(alertsApi.list).toHaveBeenLastCalledWith(
          expect.objectContaining({
            limit: 20,
            offset: 0,
            status: 'NEW',
            risk_level: 'CRITICAL',
          }),
        );
      });
    });

    it('renders empty state when no alerts are returned', async () => {
      vi.mocked(alertsApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 20,
        offset: 0,
      });

      renderWithProviders(<AlertsPage />);

      expect(await screen.findByText(/No alerts found/i)).toBeInTheDocument();
      expect(
        screen.getByText(/No fraud alerts have been generated yet/i),
      ).toBeInTheDocument();
    });

    it('renders error banner when loading alerts fails', async () => {
      vi.mocked(alertsApi.list).mockRejectedValue(
        new ApiError('Backend alert service unavailable', 503),
      );

      renderWithProviders(<AlertsPage />);

      expect(
        await screen.findByText(/Unable to load alerts/i),
      ).toBeInTheDocument();
      expect(
        screen.getByText(/Backend alert service unavailable/i),
      ).toBeInTheDocument();
    });
  });

  describe('AlertDetailPage', () => {
    it('renders risk score, rule codes, evidence, and Acknowledge confirmation dialog', async () => {
      const user = userEvent.setup();
      vi.mocked(alertsApi.get).mockResolvedValue(MOCK_ALERT);
      vi.mocked(customersApi.get).mockResolvedValue(MOCK_CUSTOMER);
      vi.mocked(riskApi.getCustomerLatest).mockRejectedValue(
        new ApiError('Not found', 404),
      );
      vi.mocked(correlationApi.listCustomerResults).mockResolvedValue({
        items: [],
        total: 0,
        limit: 10,
        offset: 0,
      });
      vi.mocked(alertsApi.acknowledge).mockResolvedValue({
        ...MOCK_ALERT,
        status: 'ACKNOWLEDGED',
        acknowledged_by: 'user-1',
        acknowledged_at: '2026-02-01T10:30:00Z',
      });

      renderWithProviders(
        <Routes>
          <Route path="/alerts/:alertId" element={<AlertDetailPage />} />
        </Routes>,
        { initialEntries: ['/alerts/alert-uuid-1001'] },
      );

      expect(
        await screen.findByRole('heading', {
          name: /High-Value Cross-Border Card Spend/i,
        }),
      ).toBeInTheDocument();

      expect(screen.getByText('88')).toBeInTheDocument();
      expect(screen.getByText('HIGH_AMOUNT_TX')).toBeInTheDocument();
      expect(screen.getByText('GEO_VELOCITY')).toBeInTheDocument();
      expect(screen.getByText('amount_usd')).toBeInTheDocument();
      expect(screen.getByText('9500')).toBeInTheDocument();
      expect(screen.getByText('Luxury Watch Co')).toBeInTheDocument();

      const ackButton = screen.getByRole('button', {
        name: /Acknowledge Alert/i,
      });
      await user.click(ackButton);

      const dialog = await screen.findByRole('dialog');
      expect(
        within(dialog).getByText(/Confirm acknowledging this alert/i),
      ).toBeInTheDocument();

      const confirmButton = within(dialog).getByRole('button', {
        name: /Acknowledge Alert/i,
      });
      await user.click(confirmButton);

      await waitFor(() => {
        expect(alertsApi.acknowledge).toHaveBeenCalledWith('alert-uuid-1001');
      });

      expect(
        await screen.findByText(/Alert acknowledged successfully/i),
      ).toBeInTheDocument();
    });
  });

  describe('CasesPage', () => {
    it('renders cases and supports search and status/priority filters', async () => {
      const user = userEvent.setup();
      vi.mocked(casesApi.list).mockResolvedValue({
        items: [MOCK_CASE],
        total: 1,
        limit: 20,
        offset: 0,
      });

      renderWithProviders(<CasesPage />);

      expect(await screen.findByText('CASE-2026-0001')).toBeInTheDocument();
      expect(
        screen.getByText('Investigate Cross-Border Card Spend'),
      ).toBeInTheDocument();

      const searchInput = screen.getByLabelText(/Search/i);
      const statusSelect = screen.getByLabelText(/Status/i);
      const prioritySelect = screen.getByLabelText(/Priority/i);

      await user.type(searchInput, 'CASE-2026');
      await user.selectOptions(statusSelect, 'IN_PROGRESS');
      await user.selectOptions(prioritySelect, 'HIGH');

      await waitFor(() => {
        expect(casesApi.list).toHaveBeenLastCalledWith(
          expect.objectContaining({
            limit: 20,
            offset: 0,
            search: 'CASE-2026',
            status: 'IN_PROGRESS',
            priority: 'HIGH',
          }),
        );
      });
    });
  });

  describe('CaseDetailPage', () => {
    it('renders all 5 tabs and shows explicit SIMULATION notice on Customer Verification tab', async () => {
      const user = userEvent.setup();
      vi.mocked(casesApi.get).mockResolvedValue(MOCK_CASE);
      vi.mocked(casesApi.listNotes).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });
      vi.mocked(casesApi.listEvidence).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });
      vi.mocked(casesApi.listVerifications).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });
      vi.mocked(casesApi.getTimeline).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });

      renderWithProviders(
        <Routes>
          <Route path="/cases/:caseId" element={<CaseDetailPage />} />
        </Routes>,
        { initialEntries: ['/cases/case-uuid-5001'] },
      );

      expect(
        (await screen.findAllByText('CASE-2026-0001')).length,
      ).toBeGreaterThan(0);

      const expectedTabs = [
        'Overview',
        'Investigation Notes',
        'Evidence',
        'Customer Verification',
        'Activity Timeline',
      ];
      for (const tabLabel of expectedTabs) {
        expect(
          screen.getByRole('button', { name: tabLabel }),
        ).toBeInTheDocument();
      }

      await user.click(
        screen.getByRole('button', { name: 'Customer Verification' }),
      );

      expect(
        await screen.findByText(
          /SIMULATION ONLY — No real phone, email, or SMS contact occurs/i,
        ),
      ).toBeInTheDocument();
    });
  });
});
