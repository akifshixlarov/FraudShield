import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { authApi, dashboardApi, fraudRulesApi } from '../api/endpoints';
import type { DashboardSummaryOut, UserOut } from '../types/api';

vi.mock('../api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/endpoints')>();
  return {
    ...actual,
    authApi: {
      login: vi.fn(),
      me: vi.fn(),
      logout: vi.fn(),
    },
    dashboardApi: {
      getSummary: vi.fn(),
    },
    fraudRulesApi: {
      list: vi.fn(),
      get: vi.fn(),
      create: vi.fn(),
      update: vi.fn(),
    },
  };
});

const ANALYST_USER: UserOut = {
  id: 'user-analyst-1',
  username: 'analyst1',
  email: 'analyst1@fraudshield.local',
  role: 'ANALYST',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  analyst_profile: {
    id: 'analyst-prof-1',
    user_id: 'user-analyst-1',
    employee_code: 'EMP-101',
    display_name: 'Alice Analyst',
    department: 'SOC Tier 1',
    created_at: '2026-01-01T00:00:00Z',
  },
};

const ADMIN_USER: UserOut = {
  id: 'user-admin-1',
  username: 'admin1',
  email: 'admin1@fraudshield.local',
  role: 'ADMIN',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  analyst_profile: null,
};

const MOCK_SUMMARY: DashboardSummaryOut = {
  open_alerts: 3,
  acknowledged_alerts: 2,
  critical_alerts: 1,
  open_cases: 2,
  in_progress_cases: 1,
  escalated_cases: 0,
  high_risk_customers: 1,
  total_transactions: 120,
  alerts_by_risk_level: { LOW: 1, MEDIUM: 1, HIGH: 1, CRITICAL: 1 },
  cases_by_status: { OPEN: 2, IN_PROGRESS: 1 },
  recent_alerts: [],
  recent_cases: [],
};

describe('Authentication & Role-Based Routing', () => {
  beforeEach(() => {
    vi.mocked(dashboardApi.getSummary).mockResolvedValue(MOCK_SUMMARY);
    vi.mocked(fraudRulesApi.list).mockResolvedValue({
      items: [],
      total: 0,
      limit: 50,
      offset: 0,
    });
  });

  it('redirects an unauthenticated user visiting / to /login', async () => {
    window.history.pushState({}, '', '/');

    render(<App />);

    expect(
      await screen.findByRole('heading', { name: /FraudShield SOC Console/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/login');
  });

  it('submits login credentials, stores token in sessionStorage (not localStorage), loads user, and renders Dashboard', async () => {
    const user = userEvent.setup();
    vi.mocked(authApi.login).mockResolvedValue({
      access_token: 'jwt-session-token-123',
      token_type: 'bearer',
      expires_in: 3600,
    });
    vi.mocked(authApi.me).mockResolvedValue(ANALYST_USER);

    window.history.pushState({}, '', '/login');
    render(<App />);

    const usernameInput = await screen.findByLabelText(/Username/i);
    const passwordInput = screen.getByLabelText(/Password/i);
    const submitButton = screen.getByRole('button', { name: /Sign In/i });

    await user.type(usernameInput, 'analyst1');
    await user.type(passwordInput, 'StrongPass123!');
    await user.click(submitButton);

    await waitFor(() => {
      expect(authApi.login).toHaveBeenCalledWith('analyst1', 'StrongPass123!');
    });

    expect(
      await screen.findByRole('heading', { name: /Operations Overview/i }),
    ).toBeInTheDocument();

    expect(sessionStorage.getItem('fraudshield_access_token')).toBe(
      'jwt-session-token-123',
    );
    expect(localStorage.getItem('fraudshield_access_token')).toBeNull();
    expect(localStorage.length).toBe(0);
    expect(authApi.me).toHaveBeenCalled();
    expect(window.location.pathname).toBe('/');
  });

  it('clears sessionStorage and redirects to /login on logout', async () => {
    const user = userEvent.setup();
    sessionStorage.setItem('fraudshield_access_token', 'existing-token');
    vi.mocked(authApi.me).mockResolvedValue(ANALYST_USER);
    vi.mocked(authApi.logout).mockResolvedValue({
      message: 'Logged out',
      strategy: 'stateless',
    });

    window.history.pushState({}, '', '/');
    render(<App />);

    expect(
      await screen.findByRole('heading', { name: /Operations Overview/i }),
    ).toBeInTheDocument();

    const logoutButton = screen.getByRole('button', { name: /Logout/i });
    await user.click(logoutButton);

    await waitFor(() => {
      expect(authApi.logout).toHaveBeenCalled();
      expect(window.location.pathname).toBe('/login');
    });

    expect(sessionStorage.getItem('fraudshield_access_token')).toBeNull();
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeInTheDocument();
  });

  it('hides Fraud Rules in sidebar for ANALYST and redirects away from /fraud-rules', async () => {
    sessionStorage.setItem('fraudshield_access_token', 'analyst-token');
    vi.mocked(authApi.me).mockResolvedValue(ANALYST_USER);

    window.history.pushState({}, '', '/fraud-rules');
    render(<App />);

    expect(
      await screen.findByRole('heading', { name: /Operations Overview/i }),
    ).toBeInTheDocument();

    expect(window.location.pathname).toBe('/');
    expect(
      screen.queryByRole('link', { name: /Fraud Rules/i }),
    ).not.toBeInTheDocument();
  });

  it('shows Fraud Rules in sidebar for ADMIN and allows access to /fraud-rules', async () => {
    sessionStorage.setItem('fraudshield_access_token', 'admin-token');
    vi.mocked(authApi.me).mockResolvedValue(ADMIN_USER);

    window.history.pushState({}, '', '/fraud-rules');
    render(<App />);

    expect(
      await screen.findByRole('heading', { name: /Fraud Detection Rules/i }),
    ).toBeInTheDocument();

    expect(window.location.pathname).toBe('/fraud-rules');
    expect(
      screen.getByRole('link', { name: /Fraud Rules/i }),
    ).toBeInTheDocument();
  });
});
