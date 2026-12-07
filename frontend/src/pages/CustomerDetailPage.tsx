import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CreditCard,
  Laptop,
  Loader2,
  ShieldAlert,
  Wallet,
} from 'lucide-react';
import { ApiError } from '../api/client';
import {
  accountsApi,
  alertsApi,
  cardsApi,
  casesApi,
  customersApi,
  devicesApi,
  loginEventsApi,
  riskApi,
  transactionsApi,
} from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import type { CardOut, RiskEvaluateResponse } from '../types/api';

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.detail;
  if (err instanceof Error) return err.message;
  return fallback;
}

export function CustomerDetailPage() {
  const { customerId } = useParams<{ customerId: string }>();
  const queryClient = useQueryClient();
  const [evalResult, setEvalResult] = useState<RiskEvaluateResponse | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);

  const customerQuery = useQuery({
    queryKey: ['customer', customerId],
    queryFn: () => customersApi.get(customerId!),
    enabled: Boolean(customerId),
  });

  const accountsQuery = useQuery({
    queryKey: ['customer-accounts', customerId],
    queryFn: () => accountsApi.list({ customer_id: customerId, limit: 50 }),
    enabled: Boolean(customerId),
  });

  const accountIds = accountsQuery.data?.items.map((a) => a.id) ?? [];

  const cardsQuery = useQuery({
    queryKey: ['customer-cards', customerId, accountIds],
    queryFn: async (): Promise<CardOut[]> => {
      if (accountIds.length === 0) return [];
      const responses = await Promise.all(
        accountIds.map((accountId) =>
          cardsApi.list({ account_id: accountId, limit: 50 }),
        ),
      );
      return responses.flatMap((res) => res.items);
    },
    enabled: accountsQuery.isSuccess,
  });

  const devicesQuery = useQuery({
    queryKey: ['customer-devices', customerId],
    queryFn: () => devicesApi.list({ customer_id: customerId, limit: 50 }),
    enabled: Boolean(customerId),
  });

  const transactionsQuery = useQuery({
    queryKey: ['customer-transactions', customerId],
    queryFn: () => transactionsApi.list({ customer_id: customerId, limit: 10 }),
    enabled: Boolean(customerId),
  });

  const loginEventsQuery = useQuery({
    queryKey: ['customer-login-events', customerId],
    queryFn: () => loginEventsApi.list({ customer_id: customerId, limit: 10 }),
    enabled: Boolean(customerId),
  });

  const alertsQuery = useQuery({
    queryKey: ['customer-alerts', customerId],
    queryFn: () => alertsApi.list({ customer_id: customerId, limit: 10 }),
    enabled: Boolean(customerId),
  });

  const casesQuery = useQuery({
    queryKey: ['customer-cases', customerId],
    queryFn: () => casesApi.list({ customer_id: customerId, limit: 10 }),
    enabled: Boolean(customerId),
  });

  const latestRiskQuery = useQuery({
    queryKey: ['customer-risk-latest', customerId],
    queryFn: async () => {
      try {
        return await riskApi.getCustomerLatest(customerId!);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          return null;
        }
        throw err;
      }
    },
    enabled: Boolean(customerId),
  });

  const evaluateRiskMutation = useMutation({
    mutationFn: () => riskApi.evaluateCustomer(customerId!),
    onMutate: () => {
      setEvalError(null);
    },
    onSuccess: (result) => {
      setEvalResult(result);
      void queryClient.invalidateQueries({
        queryKey: ['customer-risk-latest', customerId],
      });
      void queryClient.invalidateQueries({
        queryKey: ['customer-alerts', customerId],
      });
    },
    onError: (err) => {
      setEvalError(getErrorMessage(err, 'Risk evaluation failed.'));
    },
  });

  if (customerQuery.isLoading) {
    return <LoadingState label="Loading customer profile..." />;
  }

  if (customerQuery.isError || !customerQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/customers"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Customers
        </Link>
        <ErrorBanner
          title="Unable to load customer"
          message={getErrorMessage(customerQuery.error, 'Customer not found.')}
          onRetry={() => void customerQuery.refetch()}
        />
      </div>
    );
  }

  const customer = customerQuery.data;
  const latestRisk = latestRiskQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/customers"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Customers
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold text-slate-900">
              {customer.first_name} {customer.last_name}
            </h1>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
              {customer.customer_reference}
            </span>
            <Badge value={customer.customer_status}>
              {customer.customer_status}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {customer.email} &bull; {customer.phone_number} &bull; Created{' '}
            {formatTimestamp(customer.created_at)}
          </p>
        </div>

        <button
          type="button"
          onClick={() => evaluateRiskMutation.mutate()}
          disabled={evaluateRiskMutation.isPending}
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-500"
        >
          {evaluateRiskMutation.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Activity className="h-4 w-4" />
          )}
          <span>
            {evaluateRiskMutation.isPending
              ? 'Running Risk Evaluation...'
              : 'Run Risk Evaluation'}
          </span>
        </button>
      </div>

      {evalError && (
        <ErrorBanner
          title="Risk Evaluation Error"
          message={evalError}
          onDismiss={() => setEvalError(null)}
        />
      )}

      {evalResult && (
        <Card
          title="Latest Risk Evaluation Result"
          subtitle={`Evaluated at ${formatTimestamp(evalResult.scoring.evaluated_at)}`}
          actions={
            <Badge value={evalResult.scoring.risk_level}>
              {evalResult.scoring.risk_level} ({evalResult.scoring.overall_score})
            </Badge>
          }
        >
          <div className="space-y-3 text-sm">
            <p className="text-slate-700">{evalResult.scoring.explanation}</p>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Overall Score</p>
                <p className="mt-1 text-lg font-semibold text-slate-900">
                  {evalResult.scoring.overall_score}
                </p>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Contributing Rules</p>
                <p className="mt-1 font-mono text-xs text-slate-800">
                  {evalResult.scoring.contributing_rule_codes.length > 0
                    ? evalResult.scoring.contributing_rule_codes.join(', ')
                    : 'None'}
                </p>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Alert Outcome</p>
                <div className="mt-1 text-xs text-slate-800">
                  {evalResult.alert ? (
                    <div className="flex items-center gap-2">
                      <span>
                        {evalResult.alert_created
                          ? 'New alert created'
                          : evalResult.alert_deduplicated
                            ? 'Deduplicated existing alert'
                            : 'Alert linked'}
                      </span>
                      <Link
                        to={`/alerts/${evalResult.alert.id}`}
                        className="font-medium text-sky-700 hover:underline"
                      >
                        View Alert &rarr;
                      </Link>
                    </div>
                  ) : (
                    <span>No alert triggered</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        </Card>
      )}

      {!evalResult && latestRisk && (
        <Card
          title="Stored Risk Assessment"
          subtitle={`Last evaluated ${formatTimestamp(latestRisk.evaluated_at)}`}
          actions={
            <Badge value={latestRisk.risk_level}>
              {latestRisk.risk_level} ({latestRisk.overall_score})
            </Badge>
          }
        >
          <p className="text-sm text-slate-700">{latestRisk.explanation}</p>
        </Card>
      )}

      {/* Accounts & Masked Cards */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="Accounts"
          subtitle="Read-only customer banking accounts"
          noPadding
        >
          {accountsQuery.isLoading ? (
            <LoadingState compact label="Loading accounts..." />
          ) : !accountsQuery.data || accountsQuery.data.items.length === 0 ? (
            <div className="p-4">
              <EmptyState
                title="No accounts"
                icon={<Wallet className="h-5 w-5" />}
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Account Ref</th>
                    <th className="px-4 py-2.5">Type</th>
                    <th className="px-4 py-2.5">Currency</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {accountsQuery.data.items.map((acc) => (
                    <tr key={acc.id}>
                      <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                        {acc.account_reference}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{acc.account_type}</td>
                      <td className="px-4 py-2.5 text-slate-700">{acc.currency}</td>
                      <td className="px-4 py-2.5">
                        <Badge value={acc.account_status}>{acc.account_status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card
          title="Cards (Masked References Only)"
          subtitle="PCI-safe masked card references — no PAN, CVV, or PIN stored"
          noPadding
        >
          {cardsQuery.isLoading ? (
            <LoadingState compact label="Loading cards..." />
          ) : !cardsQuery.data || cardsQuery.data.length === 0 ? (
            <div className="p-4">
              <EmptyState
                title="No cards"
                icon={<CreditCard className="h-5 w-5" />}
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Card Reference</th>
                    <th className="px-4 py-2.5">Type</th>
                    <th className="px-4 py-2.5">Expires</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {cardsQuery.data.map((card) => (
                    <tr key={card.id}>
                      <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                        {card.card_reference}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">{card.card_type}</td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {formatTimestamp(card.expires_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={card.card_status}>{card.card_status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {/* Devices */}
      <Card title="Registered Devices" noPadding>
        {devicesQuery.isLoading ? (
          <LoadingState compact label="Loading devices..." />
        ) : !devicesQuery.data || devicesQuery.data.items.length === 0 ? (
          <div className="p-4">
            <EmptyState
              title="No devices recorded"
              icon={<Laptop className="h-5 w-5" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-2.5">Device Ref</th>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">OS / Browser</th>
                  <th className="px-4 py-2.5">Trust</th>
                  <th className="px-4 py-2.5">Last Seen</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {devicesQuery.data.items.map((dev) => (
                  <tr key={dev.id}>
                    <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                      {dev.device_reference}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{dev.device_type}</td>
                    <td className="px-4 py-2.5 text-slate-600">
                      {dev.operating_system} / {dev.browser}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={dev.is_trusted ? 'success' : 'warning'}>
                        {dev.is_trusted ? 'TRUSTED' : 'UNTRUSTED'}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-slate-600">
                      {formatTimestamp(dev.last_seen_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Recent Transactions & Login Events */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="Recent Transactions"
          actions={
            <Link
              to={`/transactions?customer_id=${customer.id}`}
              className="text-xs font-medium text-sky-700 hover:underline"
            >
              View All &rarr;
            </Link>
          }
          noPadding
        >
          {transactionsQuery.isLoading ? (
            <LoadingState compact label="Loading transactions..." />
          ) : !transactionsQuery.data ||
            transactionsQuery.data.items.length === 0 ? (
            <div className="p-4">
              <EmptyState title="No recent transactions" />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Reference</th>
                    <th className="px-4 py-2.5">Amount</th>
                    <th className="px-4 py-2.5">Merchant</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {transactionsQuery.data.items.map((tx) => (
                    <tr key={tx.id}>
                      <td className="px-4 py-2.5 font-mono text-slate-900">
                        {tx.transaction_reference}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-900">
                        {tx.amount} {tx.currency}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">
                        {tx.merchant_name}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={tx.transaction_status}>
                          {tx.transaction_status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Recent Login Events" noPadding>
          {loginEventsQuery.isLoading ? (
            <LoadingState compact label="Loading login events..." />
          ) : !loginEventsQuery.data ||
            loginEventsQuery.data.items.length === 0 ? (
            <div className="p-4">
              <EmptyState title="No login events" />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">IP / Location</th>
                    <th className="px-4 py-2.5">Method</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {loginEventsQuery.data.items.map((ev) => (
                    <tr key={ev.id}>
                      <td className="px-4 py-2.5 text-slate-800">
                        <span className="font-mono">{ev.ip_address}</span>
                        <span className="ml-1.5 text-slate-500">
                          ({ev.city}, {ev.country_code})
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-slate-700">
                        {ev.authentication_method}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={ev.authentication_status}>
                          {ev.authentication_status}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {formatTimestamp(ev.event_timestamp)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {/* Related Alerts & Cases */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Related Alerts" noPadding>
          {alertsQuery.isLoading ? (
            <LoadingState compact label="Loading alerts..." />
          ) : !alertsQuery.data || alertsQuery.data.items.length === 0 ? (
            <div className="p-4">
              <EmptyState
                title="No related alerts"
                icon={<AlertTriangle className="h-5 w-5" />}
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Title</th>
                    <th className="px-4 py-2.5">Risk</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {alertsQuery.data.items.map((alert) => (
                    <tr key={alert.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-medium">
                        <Link
                          to={`/alerts/${alert.id}`}
                          className="text-sky-700 hover:underline"
                        >
                          {alert.title}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={alert.risk_level}>
                          {alert.risk_level} ({alert.risk_score})
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={alert.status}>{alert.status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Related Cases" noPadding>
          {casesQuery.isLoading ? (
            <LoadingState compact label="Loading cases..." />
          ) : !casesQuery.data || casesQuery.data.items.length === 0 ? (
            <div className="p-4">
              <EmptyState
                title="No related cases"
                icon={<ShieldAlert className="h-5 w-5" />}
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-2.5">Case Ref</th>
                    <th className="px-4 py-2.5">Title</th>
                    <th className="px-4 py-2.5">Priority</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {casesQuery.data.items.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono">
                        <Link
                          to={`/cases/${c.id}`}
                          className="text-sky-700 hover:underline"
                        >
                          {c.case_reference}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5 text-slate-800">{c.title}</td>
                      <td className="px-4 py-2.5">
                        <Badge value={c.priority}>{c.priority}</Badge>
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge value={c.status}>{c.status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
