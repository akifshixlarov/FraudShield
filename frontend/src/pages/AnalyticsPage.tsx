import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Clock,
  FolderOpen,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ApiError } from '../api/client';
import { analyticsApi, operationsApi, type DateRangeParams } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';

const RISK_LEVEL_COLORS: Record<string, string> = {
  LOW: '#0284c7',
  MEDIUM: '#d97706',
  HIGH: '#e11d48',
  CRITICAL: '#991b1b',
};

const FALLBACK_COLORS = ['#0f172a', '#0284c7', '#d97706', '#059669', '#e11d48', '#64748b'];

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return 'Failed to load analytics data.';
}

function formatMinutes(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'N/A';
  if (value < 60) return `${value.toFixed(1)} min`;
  const hours = value / 60;
  return `${hours.toFixed(1)} hr`;
}

function formatShortDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

interface MetricCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: 'neutral' | 'info' | 'warning' | 'danger' | 'success';
}

const TONE_CLASSES: Record<NonNullable<MetricCardProps['tone']>, string> = {
  neutral: 'bg-slate-100 text-slate-700',
  info: 'bg-sky-50 text-sky-700',
  warning: 'bg-amber-50 text-amber-700',
  danger: 'bg-rose-50 text-rose-700',
  success: 'bg-emerald-50 text-emerald-700',
};

function MetricCard({ label, value, subtitle, icon: Icon, tone = 'neutral' }: MetricCardProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium uppercase tracking-wider text-slate-500">
            {label}
          </p>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {typeof value === 'number' ? value.toLocaleString() : value}
          </p>
          {subtitle && <p className="mt-1 truncate text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md ${TONE_CLASSES[tone]}`}
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>
    </div>
  );
}

export function AnalyticsPage() {
  const [startInput, setStartInput] = useState('');
  const [endInput, setEndInput] = useState('');
  const [appliedRange, setAppliedRange] = useState<DateRangeParams>({});

  const queryParams = useMemo<DateRangeParams | undefined>(() => {
    const params: DateRangeParams = {};
    if (appliedRange.start_date) params.start_date = appliedRange.start_date;
    if (appliedRange.end_date) params.end_date = appliedRange.end_date;
    return Object.keys(params).length > 0 ? params : undefined;
  }, [appliedRange]);

  const opsQuery = useQuery({
    queryKey: ['operations', 'metrics', queryParams],
    queryFn: () => operationsApi.getMetrics(queryParams),
  });

  const fraudQuery = useQuery({
    queryKey: ['analytics', 'fraud', queryParams],
    queryFn: () => analyticsApi.getFraud(queryParams),
  });

  const atoQuery = useQuery({
    queryKey: ['analytics', 'ato', queryParams],
    queryFn: () => analyticsApi.getAto(queryParams),
  });

  const riskQuery = useQuery({
    queryKey: ['analytics', 'risk', queryParams],
    queryFn: () => analyticsApi.getRisk(queryParams),
  });

  const fpQuery = useQuery({
    queryKey: ['analytics', 'false-positives', queryParams],
    queryFn: () => analyticsApi.getFalsePositives(queryParams),
  });

  const rulesQuery = useQuery({
    queryKey: ['analytics', 'rules', queryParams],
    queryFn: () => analyticsApi.getRules(queryParams),
  });

  const handleApplyFilter = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedRange({
      start_date: startInput ? `${startInput}T00:00:00Z` : undefined,
      end_date: endInput ? `${endInput}T23:59:59Z` : undefined,
    });
  };

  const handleResetFilter = () => {
    setStartInput('');
    setEndInput('');
    setAppliedRange({});
  };

  const handleRefreshAll = () => {
    void opsQuery.refetch();
    void fraudQuery.refetch();
    void atoQuery.refetch();
    void riskQuery.refetch();
    void fpQuery.refetch();
    void rulesQuery.refetch();
  };

  const isLoading =
    opsQuery.isLoading ||
    fraudQuery.isLoading ||
    atoQuery.isLoading ||
    riskQuery.isLoading ||
    fpQuery.isLoading ||
    rulesQuery.isLoading;

  const firstError =
    opsQuery.error ||
    fraudQuery.error ||
    atoQuery.error ||
    riskQuery.error ||
    fpQuery.error ||
    rulesQuery.error;

  const combinedTrends = useMemo(() => {
    const map = new Map<string, { date: string; fraud_alerts: number; ato_alerts: number }>();
    for (const item of fraudQuery.data?.fraud_alerts_over_time ?? []) {
      const existing = map.get(item.date) ?? { date: item.date, fraud_alerts: 0, ato_alerts: 0 };
      existing.fraud_alerts = item.count;
      map.set(item.date, existing);
    }
    for (const item of atoQuery.data?.ato_trends_over_time ?? []) {
      const existing = map.get(item.date) ?? { date: item.date, fraud_alerts: 0, ato_alerts: 0 };
      existing.ato_alerts = item.count;
      map.set(item.date, existing);
    }
    return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
  }, [fraudQuery.data, atoQuery.data]);

  const hasRiskLevels = (riskQuery.data?.alerts_by_risk_level ?? []).some((b) => b.count > 0);
  const hasScoreDist = (riskQuery.data?.risk_score_distribution ?? []).some((b) => b.count > 0);
  const hasTrends = combinedTrends.some((t) => t.fraud_alerts > 0 || t.ato_alerts > 0);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Fraud Analytics &amp; Operational Metrics
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            SLA performance, fraud &amp; ATO telemetry, risk distributions, false positive rates,
            and rule effectiveness.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefreshAll}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Date-Range Filter */}
      <Card>
        <form onSubmit={handleApplyFilter} className="flex flex-wrap items-end gap-4">
          <div>
            <label
              htmlFor="analytics-start-date"
              className="block text-xs font-medium text-slate-700"
            >
              Start Date
            </label>
            <input
              id="analytics-start-date"
              type="date"
              value={startInput}
              onChange={(e) => setStartInput(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
            />
          </div>
          <div>
            <label
              htmlFor="analytics-end-date"
              className="block text-xs font-medium text-slate-700"
            >
              End Date
            </label>
            <input
              id="analytics-end-date"
              type="date"
              value={endInput}
              onChange={(e) => setEndInput(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
            >
              Apply
            </button>
            <button
              type="button"
              onClick={handleResetFilter}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset
            </button>
          </div>
        </form>
      </Card>

      {firstError && (
        <ErrorBanner
          title="Analytics Error"
          message={getErrorMessage(firstError)}
          onRetry={handleRefreshAll}
        />
      )}

      {isLoading ? (
        <LoadingState label="Loading analytics & operational metrics..." />
      ) : (
        <>
          {/* Operational Performance Metrics */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-600">
              Operational Performance Metrics
            </h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <MetricCard
                label="Avg Alert Ack Time"
                value={formatMinutes(opsQuery.data?.average_alert_ack_minutes)}
                subtitle="Time to first acknowledgement"
                icon={Clock}
                tone="info"
              />
              <MetricCard
                label="Avg Alert Resolve Time"
                value={formatMinutes(opsQuery.data?.average_alert_resolve_minutes)}
                subtitle="Time to alert resolution"
                icon={Clock}
                tone="success"
              />
              <MetricCard
                label="Avg Case Resolve Time"
                value={formatMinutes(opsQuery.data?.average_case_resolve_minutes)}
                subtitle="Time to case resolution"
                icon={Activity}
                tone="neutral"
              />
              <MetricCard
                label="Alert Backlog"
                value={opsQuery.data?.alert_backlog ?? 0}
                subtitle="Open & acknowledged alerts"
                icon={AlertTriangle}
                tone="warning"
              />
              <MetricCard
                label="Open Cases"
                value={opsQuery.data?.open_and_unresolved_cases ?? 0}
                subtitle="Active unresolved cases"
                icon={FolderOpen}
                tone="danger"
              />
            </div>
          </section>

          {/* Fraud & ATO Telemetry Summary */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card
              title="Transaction Fraud Summary"
              subtitle="Volume and alert breakdown for transaction monitoring"
            >
              {fraudQuery.data ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <div>
                    <p className="text-xs text-slate-500">Total Txns</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {fraudQuery.data.total_transactions.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Suspicious</p>
                    <p className="mt-1 text-lg font-semibold text-amber-700">
                      {fraudQuery.data.suspicious_transactions.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Fraud Alerts</p>
                    <p className="mt-1 text-lg font-semibold text-rose-700">
                      {fraudQuery.data.transaction_fraud_alerts.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">High Risk Txns</p>
                    <p className="mt-1 text-lg font-semibold text-red-800">
                      {fraudQuery.data.high_risk_transactions.toLocaleString()}
                    </p>
                  </div>
                </div>
              ) : (
                <EmptyState title="No fraud telemetry" />
              )}
            </Card>

            <Card
              title="Account Takeover (ATO) Telemetry"
              subtitle="Authentication anomalies, untrusted devices, and ATO alerts"
            >
              {atoQuery.data ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                  <div>
                    <p className="text-xs text-slate-500">Logins</p>
                    <p className="mt-1 text-lg font-semibold text-slate-900">
                      {atoQuery.data.total_login_events.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Failed/Blocked</p>
                    <p className="mt-1 text-lg font-semibold text-amber-700">
                      {atoQuery.data.failed_or_blocked_logins.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">ATO Alerts</p>
                    <p className="mt-1 text-lg font-semibold text-rose-700">
                      {atoQuery.data.ato_alerts.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Untrusted Dev</p>
                    <p className="mt-1 text-lg font-semibold text-slate-800">
                      {atoQuery.data.untrusted_device_logins.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Pwd Changes</p>
                    <p className="mt-1 text-lg font-semibold text-sky-700">
                      {atoQuery.data.password_change_events.toLocaleString()}
                    </p>
                  </div>
                </div>
              ) : (
                <EmptyState title="No ATO telemetry" />
              )}
            </Card>
          </div>

          {/* Recharts Visualizations */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Risk Level Distribution */}
            <Card
              title="Alerts by Risk Level"
              subtitle="Distribution of alerts across risk tiers"
            >
              {hasRiskLevels ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={riskQuery.data?.alerts_by_risk_level ?? []}
                        dataKey="count"
                        nameKey="label"
                        cx="50%"
                        cy="50%"
                        innerRadius={52}
                        outerRadius={84}
                        paddingAngle={2}
                      >
                        {(riskQuery.data?.alerts_by_risk_level ?? []).map((entry, idx) => (
                          <Cell
                            key={entry.label}
                            fill={
                              RISK_LEVEL_COLORS[entry.label.toUpperCase()] ??
                              FALLBACK_COLORS[idx % FALLBACK_COLORS.length]
                            }
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No risk level data"
                  description="No alerts matched the selected date range."
                  icon={<ShieldAlert className="h-5 w-5" />}
                />
              )}
            </Card>

            {/* Risk Score Distribution */}
            <Card
              title="Risk Score Distribution"
              subtitle="Customer risk assessment score buckets"
            >
              {hasScoreDist ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={riskQuery.data?.risk_score_distribution ?? []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Assessments" fill="#0284c7" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No risk score distribution"
                  description="No risk assessments recorded for the selected period."
                  icon={<BarChart3 className="h-5 w-5" />}
                />
              )}
            </Card>
          </div>

          {/* Fraud & ATO Trends Over Time */}
          <Card
            title="Fraud & ATO Alert Trends"
            subtitle="Daily UTC trend of transaction fraud and account takeover alerts"
          >
            {hasTrends ? (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={combinedTrends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatShortDate}
                      tick={{ fontSize: 12 }}
                    />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                    <Tooltip labelFormatter={(val) => formatShortDate(String(val))} />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey="fraud_alerts"
                      name="Transaction Fraud Alerts"
                      stroke="#e11d48"
                      fill="#ffe4e6"
                      strokeWidth={2}
                    />
                    <Area
                      type="monotone"
                      dataKey="ato_alerts"
                      name="ATO Alerts"
                      stroke="#0284c7"
                      fill="#e0f2fe"
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState
                title="No alert trend data"
                description="No fraud or ATO alerts recorded in the selected date range."
                icon={<TrendingUp className="h-5 w-5" />}
              />
            )}
          </Card>

          {/* False Positive Analysis */}
          <Card
            title="False Positive Analysis"
            subtitle={fpQuery.data?.formula_description ?? 'Derived from resolved FALSE_POSITIVE cases'}
          >
            {fpQuery.data ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      False Positive Rate
                    </p>
                    <p className="mt-1 text-2xl font-semibold text-slate-900">
                      {fpQuery.data.false_positive_rate_percent.toFixed(2)}%
                    </p>
                  </div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Resolved False Positives
                    </p>
                    <p className="mt-1 text-2xl font-semibold text-slate-900">
                      {fpQuery.data.resolved_false_positive_alerts.toLocaleString()}
                    </p>
                  </div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Total Alerts Evaluated
                    </p>
                    <p className="mt-1 text-2xl font-semibold text-slate-900">
                      {fpQuery.data.total_alerts.toLocaleString()}
                    </p>
                  </div>
                </div>

                {fpQuery.data.by_rule.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-sm">
                      <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-4 py-2.5">Rule Code</th>
                          <th className="px-4 py-2.5">Rule Name</th>
                          <th className="px-4 py-2.5 text-right">Alerts</th>
                          <th className="px-4 py-2.5 text-right">False Positives</th>
                          <th className="px-4 py-2.5 text-right">FP Rate</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 bg-white">
                        {fpQuery.data.by_rule.map((rule) => (
                          <tr key={rule.rule_code}>
                            <td className="px-4 py-2.5 font-mono text-xs text-slate-700">
                              {rule.rule_code}
                            </td>
                            <td className="px-4 py-2.5 text-slate-900">{rule.rule_name}</td>
                            <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                              {rule.alert_count}
                            </td>
                            <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                              {rule.false_positive_count}
                            </td>
                            <td className="px-4 py-2.5 text-right font-medium tabular-nums text-slate-900">
                              {rule.false_positive_rate_percent.toFixed(2)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <EmptyState
                    title="No per-rule false positive data"
                    description="No rule-level false positive records found for this period."
                  />
                )}
              </div>
            ) : (
              <EmptyState title="No false positive data" />
            )}
          </Card>

          {/* Detection Rule Effectiveness & Analyst Workload */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card
              title="Detection Rule Effectiveness"
              subtitle={`All configured rules (${rulesQuery.data?.total_rules ?? 0})`}
              className="xl:col-span-2"
              noPadding
            >
              {rulesQuery.data && rulesQuery.data.rules.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Rule</th>
                        <th className="px-4 py-2.5">Category</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5 text-right">Alerts</th>
                        <th className="px-4 py-2.5 text-right">Cases</th>
                        <th className="px-4 py-2.5 text-right">Confirmed Fraud</th>
                        <th className="px-4 py-2.5 text-right">False Pos</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {rulesQuery.data.rules.map((rule) => (
                        <tr key={rule.rule_code}>
                          <td className="px-4 py-2.5">
                            <div className="font-medium text-slate-900">{rule.rule_name}</div>
                            <div className="font-mono text-xs text-slate-500">{rule.rule_code}</div>
                          </td>
                          <td className="px-4 py-2.5">
                            <Badge value={rule.rule_category}>{rule.rule_category}</Badge>
                          </td>
                          <td className="px-4 py-2.5">
                            <Badge value={rule.is_enabled ? 'ENABLED' : 'DISABLED'}>
                              {rule.is_enabled ? 'ENABLED' : 'DISABLED'}
                            </Badge>
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                            {rule.alert_count}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                            {rule.linked_case_count}
                          </td>
                          <td className="px-4 py-2.5 text-right font-medium tabular-nums text-rose-700">
                            {rule.confirmed_fraud_count}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-emerald-700">
                            {rule.false_positive_count}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="p-5">
                  <EmptyState title="No rules found" />
                </div>
              )}
            </Card>

            <Card
              title="Analyst Workload"
              subtitle="Active and resolved cases per analyst"
              noPadding
            >
              {opsQuery.data && opsQuery.data.analyst_workload.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Analyst</th>
                        <th className="px-4 py-2.5 text-right">Active</th>
                        <th className="px-4 py-2.5 text-right">Resolved</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {opsQuery.data.analyst_workload.map((item) => (
                        <tr key={item.analyst_id}>
                          <td className="px-4 py-2.5 font-medium text-slate-900">
                            {item.username}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-amber-700">
                            {item.active_cases}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-emerald-700">
                            {item.resolved_cases}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="p-5">
                  <EmptyState
                    title="No analyst workload data"
                    description="No cases are currently assigned to analysts."
                  />
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

export default AnalyticsPage;
