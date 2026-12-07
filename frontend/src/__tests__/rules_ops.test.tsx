import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import {
  accountsApi,
  alertsApi,
  beneficiariesApi,
  cardsApi,
  casesApi,
  customersApi,
  devicesApi,
  fraudRulesApi,
  loginEventsApi,
  riskApi,
  transactionsApi,
} from '../api/endpoints';
import { CustomerDetailPage } from '../pages/CustomerDetailPage';
import { CustomersPage } from '../pages/CustomersPage';
import { FraudRulesPage } from '../pages/FraudRulesPage';
import { TransactionsPage } from '../pages/TransactionsPage';
import type {
  AccountOut,
  CardOut,
  CustomerOut,
  FraudRuleOut,
  TransactionOut,
} from '../types/api';

vi.mock('../api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/endpoints')>();
  return {
    ...actual,
    fraudRulesApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
      update: vi.fn(),
    },
    customersApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    accountsApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    cardsApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    devicesApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    beneficiariesApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    transactionsApi: {
      list: vi.fn(),
      get: vi.fn(),
    },
    loginEventsApi: {
      list: vi.fn(),
      get: vi.fn(),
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
    },
    riskApi: {
      evaluateCustomer: vi.fn(),
      getCustomerLatest: vi.fn(),
      getConfig: vi.fn(),
      updateConfig: vi.fn(),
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

function renderWithQuery(
  ui: React.ReactElement,
  { initialEntries = ['/'] }: { initialEntries?: string[] } = {},
) {
  const queryClient = createTestQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

const MOCK_RULE: FraudRuleOut = {
  id: 'rule-uuid-1',
  rule_code: 'HIGH_VALUE_TX',
  rule_name: 'High Value Transaction',
  description: 'Flags transactions exceeding threshold amount.',
  rule_category: 'TRANSACTION',
  default_risk_score: 45,
  is_enabled: true,
  parameters: { threshold_amount: 5000 },
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

const MOCK_CUSTOMER: CustomerOut = {
  id: 'cust-uuid-100',
  customer_reference: 'CUST-1001',
  first_name: 'John',
  last_name: 'Smith',
  email: 'john.smith@example.com',
  phone_number: '+1-555-0100',
  customer_status: 'ACTIVE',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

const MOCK_ACCOUNT: AccountOut = {
  id: 'acct-uuid-100',
  customer_id: 'cust-uuid-100',
  account_reference: 'ACCT-9001',
  account_type: 'CHECKING',
  currency: 'USD',
  account_status: 'ACTIVE',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

const MOCK_CARD: CardOut = {
  id: 'card-uuid-100',
  account_id: 'acct-uuid-100',
  card_reference: '****-****-****-4242',
  card_type: 'VISA_DEBIT',
  card_status: 'ACTIVE',
  issued_at: '2025-01-01T00:00:00Z',
  expires_at: '2028-01-01T00:00:00Z',
  created_at: '2025-01-01T00:00:00Z',
};

const MOCK_TRANSACTION: TransactionOut = {
  id: 'tx-uuid-100',
  transaction_reference: 'TXN-2026-0001',
  customer_id: 'cust-uuid-100',
  account_id: 'acct-uuid-100',
  card_id: 'card-uuid-100',
  beneficiary_id: null,
  device_id: null,
  amount: '2450.00',
  currency: 'USD',
  merchant_name: 'Global Electronics',
  merchant_category: 'ELECTRONICS',
  transaction_type: 'CARD_PAYMENT',
  transaction_channel: 'ONLINE',
  transaction_status: 'FLAGGED',
  country_code: 'US',
  city: 'New York',
  transaction_timestamp: '2026-02-01T14:00:00Z',
  created_at: '2026-02-01T14:00:00Z',
};

describe('Fraud Rules & Operational Pages', () => {
  describe('FraudRulesPage', () => {
    it('renders rules, opens edit modal, and displays backend 422 validation error clearly', async () => {
      const user = userEvent.setup();
      vi.mocked(fraudRulesApi.list).mockResolvedValue({
        items: [MOCK_RULE],
        total: 1,
        limit: 50,
        offset: 0,
      });
      vi.mocked(fraudRulesApi.update).mockRejectedValue(
        new ApiError('threshold_amount must be greater than 0', 422),
      );

      renderWithQuery(<FraudRulesPage />);

      expect(await screen.findByText('HIGH_VALUE_TX')).toBeInTheDocument();
      expect(screen.getByText('High Value Transaction')).toBeInTheDocument();

      await user.click(screen.getByRole('button', { name: /Edit/i }));

      const dialog = await screen.findByRole('dialog');
      expect(
        within(dialog).getByText('Edit Rule: HIGH_VALUE_TX'),
      ).toBeInTheDocument();

      await user.click(
        within(dialog).getByRole('button', { name: /Save Changes/i }),
      );

      await waitFor(() => {
        expect(fraudRulesApi.update).toHaveBeenCalledWith(
          'rule-uuid-1',
          expect.objectContaining({
            rule_name: 'High Value Transaction',
            default_risk_score: 45,
          }),
        );
      });

      expect(
        await within(dialog).findByText(
          /Validation Error \(422\): threshold_amount must be greater than 0/i,
        ),
      ).toBeInTheDocument();
    });
  });

  describe('CustomersPage & Masked Card References', () => {
    it('renders loading state, empty state, and populated customer list', async () => {
      vi.mocked(customersApi.list).mockImplementationOnce(
        () => new Promise(() => {}),
      );

      renderWithQuery(<CustomersPage />);
      expect(screen.getByText(/Loading customers/i)).toBeInTheDocument();
      cleanup();

      vi.mocked(customersApi.list).mockResolvedValueOnce({
        items: [],
        total: 0,
        limit: 20,
        offset: 0,
      });

      renderWithQuery(<CustomersPage />);
      expect(await screen.findByText(/No customers found/i)).toBeInTheDocument();
      cleanup();

      vi.mocked(customersApi.list).mockResolvedValueOnce({
        items: [MOCK_CUSTOMER],
        total: 1,
        limit: 20,
        offset: 0,
      });

      renderWithQuery(<CustomersPage />);
      expect(await screen.findByText('CUST-1001')).toBeInTheDocument();
      expect(screen.getByText('John Smith')).toBeInTheDocument();
      expect(screen.getByText('john.smith@example.com')).toBeInTheDocument();
    });

    it('renders masked card_reference values on CustomerDetailPage', async () => {
      vi.mocked(customersApi.get).mockResolvedValue(MOCK_CUSTOMER);
      vi.mocked(accountsApi.list).mockResolvedValue({
        items: [MOCK_ACCOUNT],
        total: 1,
        limit: 50,
        offset: 0,
      });
      vi.mocked(cardsApi.list).mockResolvedValue({
        items: [MOCK_CARD],
        total: 1,
        limit: 50,
        offset: 0,
      });
      vi.mocked(devicesApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });
      vi.mocked(beneficiariesApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 50,
        offset: 0,
      });
      vi.mocked(transactionsApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 10,
        offset: 0,
      });
      vi.mocked(loginEventsApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 10,
        offset: 0,
      });
      vi.mocked(alertsApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 10,
        offset: 0,
      });
      vi.mocked(casesApi.list).mockResolvedValue({
        items: [],
        total: 0,
        limit: 10,
        offset: 0,
      });
      vi.mocked(riskApi.getCustomerLatest).mockRejectedValue(
        new ApiError('Not found', 404),
      );

      renderWithQuery(
        <Routes>
          <Route path="/customers/:customerId" element={<CustomerDetailPage />} />
        </Routes>,
        { initialEntries: ['/customers/cust-uuid-100'] },
      );

      expect(
        await screen.findByText('Cards (Masked References Only)'),
      ).toBeInTheDocument();
      expect(
        await screen.findByText('****-****-****-4242'),
      ).toBeInTheDocument();
    });
  });

  describe('TransactionsPage', () => {
    it('handles loading state, empty state, and renders transactions', async () => {
      vi.mocked(transactionsApi.list).mockImplementationOnce(
        () => new Promise(() => {}),
      );

      renderWithQuery(<TransactionsPage />);
      expect(screen.getByText(/Loading transactions/i)).toBeInTheDocument();
      cleanup();

      vi.mocked(transactionsApi.list).mockResolvedValueOnce({
        items: [],
        total: 0,
        limit: 20,
        offset: 0,
      });

      renderWithQuery(<TransactionsPage />);
      expect(
        await screen.findByText(/No transactions found/i),
      ).toBeInTheDocument();
      cleanup();

      vi.mocked(transactionsApi.list).mockResolvedValueOnce({
        items: [MOCK_TRANSACTION],
        total: 1,
        limit: 20,
        offset: 0,
      });

      renderWithQuery(<TransactionsPage />);
      expect(await screen.findByText('TXN-2026-0001')).toBeInTheDocument();
      const table = screen.getByRole('table');
      expect(within(table).getByText('2450.00 USD')).toBeInTheDocument();
      expect(within(table).getByText('Global Electronics')).toBeInTheDocument();
      expect(within(table).getByText('FLAGGED')).toBeInTheDocument();
    });
  });
});
