import React, { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bell,
  Briefcase,
  CheckCircle2,
  FolderOpen,
  RefreshCw,
  ShieldAlert,
  Users,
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
import { dashboardApi } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import type { AlertOut, CaseOut } from '../types/api';

interface CountBucket {
  label: string;
  count: number;
}

interface TimeSeriesBucket {
  date: string;
  count: number;
}

interface DashboardSummaryData {
  total_alerts: number;
  new_alerts: number;
  critical_alerts: number;
  high_risk_customers: number;
  open_cases: number;
  in_progress_cases: number;
  resolved_cases: number;
  total_transactions: number;
  total_login_events: number;
  alerts_by_risk_level: CountBucket[];
  alerts_over_time: TimeSeriesBucket[];
  cases_by_status: CountBucket[];
  recent_alerts: AlertOut[];
  recent_cases: CaseOut[];
}

const RISK_LEVEL_COLORS: Record<string, string> = {
  LOW: '#0284c7',
  MEDIUM: '#d97706',
  HIGH: '#e11d48',
  CRITICAL: '#991b1b',
};

const CASE_STATUS_COLORS: Record<string, string> = {
  OPEN: '#e11d48',
  IN_PROGRESS: '#0284c7',
  PENDING_CUSTOMER: '#d97706',
  ESCALATED: '#991b1b',
  RESOLVED: '#059669',
  CLOSED: '#64748b',
};

const FALLBACK_CHART_COLORS = [
  '#0f172a',
  '#0284c7',
  '#d97706',
  '#059669',
  '#e11d48',
  '#64748b',
];

function toCountBuckets(value: unknown): CountBucket[] {
  if (Array.isArray(value)) {
    return value
      .filter(
        (item): item is { label: unknown; count: unknown } =>
          typeof item === 'object' && item !== null && 'label' in item && 'count' in item,
      )
      .map((item) => ({
        label: String(item.label),
        count: Number(item.count) || 0,
      }));
  }

  if (typeof value === 'object' && value !== null) {
    return Object.entries(value as Record<string, unknown>).map(([label, count]) => ({
      label,
      count: Number(count) || 0,
    }));
  }

  return [];
}

function toTimeSeriesBuckets(value: unknown): TimeSeriesBucket[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .filter(
      (item): item is { date: unknown; count: unknown } =>
        typeof item === 'object' && item !== null && 'date' in item && 'count' in item,
    )
    .map((item) => ({
      date: String(item.date),
      count: Number(item.count) || 0,
    }));
}

function normalizeSummary(raw: unknown): DashboardSummaryData {
  const data = (typeof raw === 'object' && raw !== null ? raw : {}) as Record<string, unknown>;
  const alertsByRisk = toCountBuckets(data.alerts_by_risk_level);
  const casesByStatus = toCountBuckets(data.cases_by_status);

  const computedTotalAlerts = alertsByRisk.reduce((sum, item) => sum + item.count, 0);

  return {
    total_alerts:
      typeof data.total_alerts === 'number' ? data.total_alerts : computedTotalAlerts,
    new_alerts:
      typeof data.new_alerts === 'number'
        ? data.new_alerts
        : typeof data.open_alerts === 'number'
          ? data.open_alerts
          : 0,
    critical_alerts: typeof data.critical_alerts === 'number' ? data.critical_alerts : 0,
    high_risk_customers:
      typeof data.high_risk_customers === 'number' ? data.high_risk_customers : 0,
    open_cases: typeof data.open_cases === 'number' ? data.open_cases : 0,
    in_progress_cases:
      typeof data.in_progress_cases === 'number' ? data.in_progress_cases : 0,
    resolved_cases: typeof data.resolved_cases === 'number' ? data.resolved_cases : 0,
    total_transactions:
      typeof data.total_transactions === 'number' ? data.total_transactions : 0,
    total_login_events:
      typeof data.total_login_events === 'number' ? data.total_login_events : 0,
    alerts_by_risk_level: alertsByRisk,
    alerts_over_time: toTimeSeriesBuckets(data.alerts_over_time),
    cases_by_status: casesByStatus,
    recent_alerts: Array.isArray(data.recent_alerts) ? (data.recent_alerts as AlertOut[]) : [],
    recent_cases: Array.isArray(data.recent_cases) ? (data.recent_cases as CaseOut[]) : [],
  };
}

function hasNonZeroCounts<T extends { count: number }>(items: T[]): boolean {
  return items.length > 0 && items.some((item) => item.count > 0);
}

function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatShortDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
  });
}

function formatStatusLabel(label: string): string {
  return label.replace(/_/g, ' ');
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.detail;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return 'Unable to load dashboard summary.';
}

interface KpiCardProps {
  label: string;
  value: number | string;
  subtitle?: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: 'neutral' | 'info' | 'warning' | 'danger' | 'success';
}

const KPI_ICON_TONES: Record<NonNullable<KpiCardProps['tone']>, string> = {
  neutral: 'bg-slate-100 text-slate-700',
  info: 'bg-sky-50 text-sky-700',
  warning: 'bg-amber-50 text-amber-700',
  danger: 'bg-rose-50 text-rose-700',
  success: 'bg-emerald-50 text-emerald-700',
};

function KpiCard({ label, value, subtitle, icon: Icon, tone = 'neutral' }: KpiCardProps) {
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
          {subtitle && (
            <p className="mt-1 truncate text-xs text-slate-500">{subtitle}</p>
          )}
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md ${KPI_ICON_TONES[tone]}`}
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>
    </div>
  );
}

export function DashboardPage() {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ['dashboard', 'summary'],
    queryFn: () => dashboardApi.getSummary(),
  });

  const summary = useMemo(
    () => (data ? normalizeSummary(data) : null),
    [data],
  );

  const nonZeroCaseBuckets = useMemo(
    () =>
      summary
        ? summary.cases_by_status.filter((bucket) => bucket.count > 0)
        : [],
    [summary],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Operations Overview
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Real-time alert volume, case workload, and customer risk posture.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {isLoading && <LoadingState label="Loading dashboard summary..." />}

      {isError && (
        <ErrorBanner
          title="Failed to load dashboard summary"
          message={getErrorMessage(error)}
          onRetry={() => void refetch()}
        />
      )}

      {summary && (
        <>
          {/* KPI Metric Cards */}
          <section
            aria-label="Key operational metrics"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            <KpiCard
              label="Total Alerts"
              value={summary.total_alerts}
              icon={Bell}
              tone="neutral"
            />
            <KpiCard
              label="New Alerts"
              value={summary.new_alerts}
              icon={AlertTriangle}
              tone="warning"
            />
            <KpiCard
              label="Critical Alerts"
              value={summary.critical_alerts}
              icon={ShieldAlert}
              tone="danger"
            />
            <KpiCard
              label="High-Risk Customers"
              value={summary.high_risk_customers}
              subtitle="HIGH or CRITICAL risk"
              icon={Users}
              tone="danger"
            />
            <KpiCard
              label="Open Cases"
              value={summary.open_cases}
              icon={FolderOpen}
              tone="warning"
            />
            <KpiCard
              label="In Progress Cases"
              value={summary.in_progress_cases}
              icon={Briefcase}
              tone="info"
            />
            <KpiCard
              label="Resolved Cases"
              value={summary.resolved_cases}
              icon={CheckCircle2}
              tone="success"
            />
            <KpiCard
              label="Transactions / Logins"
              value={summary.total_transactions}
              subtitle={`${summary.total_login_events.toLocaleString()} login events`}
              icon={Activity}
              tone="info"
            />
          </section>

          {/* Charts */}
          <section
            aria-label="Analytics charts"
            className="grid grid-cols-1 gap-5 lg:grid-cols-3"
          >
            <Card
              title="Alerts by Risk Level"
              subtitle="Distribution across LOW, MEDIUM, HIGH, and CRITICAL"
            >
              {hasNonZeroCounts(summary.alerts_by_risk_level) ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={summary.alerts_by_risk_level}
                      margin={{ top: 8, right: 12, left: -12, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 11, fill: '#475569' }}
                        axisLine={{ stroke: '#cbd5e1' }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 11, fill: '#475569' }}
                        axisLine={{ stroke: '#cbd5e1' }}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={{
                          fontSize: '12px',
                          borderRadius: '6px',
                          borderColor: '#cbd5e1',
                        }}
                      />
                      <Bar dataKey="count" name="Alerts" radius={[4, 4, 0, 0]}>
                        {summary.alerts_by_risk_level.map((entry, idx) => (
                          <Cell
                            key={entry.label}
                            fill={
                              RISK_LEVEL_COLORS[entry.label.toUpperCase()] ??
                              FALLBACK_CHART_COLORS[idx % FALLBACK_CHART_COLORS.length]
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No alert risk data"
                  description="Alerts by risk level will appear once fraud detection generates alerts."
                />
              )}
            </Card>

            <Card
              title="Alerts Over Time"
              subtitle="Daily UTC alert volume"
            >
              {hasNonZeroCounts(summary.alerts_over_time) ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={summary.alerts_over_time}
                      margin={{ top: 8, right: 12, left: -12, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis
                        dataKey="date"
                        tickFormatter={formatShortDate}
                        tick={{ fontSize: 11, fill: '#475569' }}
                        axisLine={{ stroke: '#cbd5e1' }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 11, fill: '#475569' }}
                        axisLine={{ stroke: '#cbd5e1' }}
                        tickLine={false}
                      />
                      <Tooltip
                        labelFormatter={(label) => formatShortDate(String(label))}
                        contentStyle={{
                          fontSize: '12px',
                          borderRadius: '6px',
                          borderColor: '#cbd5e1',
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="count"
                        name="Alerts"
                        stroke="#0284c7"
                        strokeWidth={2}
                        fill="#bae6fd"
                        fillOpacity={0.55}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No alert timeline data"
                  description="Time-series alert counts will appear once alerts are recorded."
                />
              )}
            </Card>

            <Card
              title="Case Status Distribution"
              subtitle="Current workload breakdown by status"
            >
              {hasNonZeroCounts(summary.cases_by_status) ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={nonZeroCaseBuckets}
                        dataKey="count"
                        nameKey="label"
                        cx="50%"
                        cy="46%"
                        innerRadius={45}
                        outerRadius={76}
                        paddingAngle={2}
                      >
                        {nonZeroCaseBuckets.map((entry, idx) => (
                          <Cell
                            key={entry.label}
                            fill={
                              CASE_STATUS_COLORS[entry.label.toUpperCase()] ??
                              FALLBACK_CHART_COLORS[idx % FALLBACK_CHART_COLORS.length]
                            }
                          />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value, name) => [
                          value,
                          formatStatusLabel(String(name)),
                        ]}
                        contentStyle={{
                          fontSize: '12px',
                          borderRadius: '6px',
                          borderColor: '#cbd5e1',
                        }}
                      />
                      <Legend
                        formatter={(value) => formatStatusLabel(String(value))}
                        wrapperStyle={{ fontSize: '11px' }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No case status data"
                  description="Case distribution will appear once investigation cases are created."
                />
              )}
            </Card>
          </section>

          {/* Recent Alerts & Recent Cases */}
          <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card
              title="Recent Alerts"
              subtitle="Latest fraud alerts requiring triage"
              actions={
                <Link
                  to="/alerts"
                  className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:text-sky-800"
                >
                  View all
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
              noPadding={summary.recent_alerts.length > 0}
            >
              {summary.recent_alerts.length === 0 ? (
                <EmptyState
                  title="No recent alerts"
                  description="New fraud alerts will appear here as rules and risk scoring evaluate activity."
                />
              ) : (
                <ul className="divide-y divide-slate-200">
                  {summary.recent_alerts.map((alert) => (
                    <li key={alert.id}>
                      <Link
                        to={`/alerts/${alert.id}`}
                        className="flex items-center justify-between gap-4 px-5 py-3.5 transition-colors hover:bg-slate-50"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-slate-900">
                            {alert.title}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                            <span>Score {alert.risk_score}</span>
                            <span>•</span>
                            <span>{formatDateTime(alert.created_at)}</span>
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <Badge value={alert.risk_level}>{alert.risk_level}</Badge>
                          <Badge value={alert.status}>{alert.status}</Badge>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card
              title="Recent Cases"
              subtitle="Latest investigation cases in your queue"
              actions={
                <Link
                  to="/cases"
                  className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:text-sky-800"
                >
                  View all
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
              noPadding={summary.recent_cases.length > 0}
            >
              {summary.recent_cases.length === 0 ? (
                <EmptyState
                  title="No recent cases"
                  description="Investigation cases escalated from alerts will appear here."
                />
              ) : (
                <ul className="divide-y divide-slate-200">
                  {summary.recent_cases.map((caseItem) => (
                    <li key={caseItem.id}>
                      <Link
                        to={`/cases/${caseItem.id}`}
                        className="flex items-center justify-between gap-4 px-5 py-3.5 transition-colors hover:bg-slate-50"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-slate-900">
                            <span className="font-mono text-xs text-slate-500">
                              {caseItem.case_reference}
                            </span>{' '}
                            {caseItem.title}
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            Updated {formatDateTime(caseItem.updated_at)}
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <Badge value={caseItem.priority}>{caseItem.priority}</Badge>
                          <Badge value={caseItem.status}>
                            {formatStatusLabel(caseItem.status)}
                          </Badge>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </section>
        </>
      )}
    </div>
  );
}

export default DashboardPage;
