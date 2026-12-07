import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download, FileSpreadsheet, FileText, RefreshCw } from 'lucide-react';
import { ApiError } from '../api/client';
import { reportsApi, type ReportSummaryParams } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import type { ReportPeriod } from '../types/api';

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return 'Failed to process report request.';
}

function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString();
}

function formatMinutes(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'N/A';
  if (value < 60) return `${value.toFixed(1)} min`;
  return `${(value / 60).toFixed(1)} hr`;
}

export function ReportsPage() {
  const [period, setPeriod] = useState<ReportPeriod>('WEEKLY');
  const [startInput, setStartInput] = useState('');
  const [endInput, setEndInput] = useState('');
  const [submittedParams, setSubmittedParams] = useState<ReportSummaryParams>({
    period: 'WEEKLY',
  });
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<'csv' | 'pdf' | null>(null);

  const summaryQuery = useQuery({
    queryKey: ['reports', 'summary', submittedParams],
    queryFn: () => reportsApi.getSummary(submittedParams),
  });

  const buildParams = (): ReportSummaryParams => {
    const params: ReportSummaryParams = { period };
    if (startInput) params.start_date = `${startInput}T00:00:00Z`;
    if (endInput) params.end_date = `${endInput}T23:59:59Z`;
    return params;
  };

  const handleGenerateSummary = (e: React.FormEvent) => {
    e.preventDefault();
    setExportError(null);
    setSubmittedParams(buildParams());
  };

  const handleExport = async (format: 'csv' | 'pdf') => {
    setExportError(null);
    setExportingFormat(format);
    try {
      const params = { ...buildParams(), format };
      const blob = await reportsApi.exportReport(params);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      const dateTag = new Date().toISOString().slice(0, 10);
      anchor.download = `fraudshield_report_${period.toLowerCase()}_${dateTag}.${format}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(getErrorMessage(err));
    } finally {
      setExportingFormat(null);
    }
  };

  const report = summaryQuery.data;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Automated SOC Reports &amp; Exports
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Generate structured daily, weekly, or monthly summaries and export audit-ready CSV or
            PDF reports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={exportingFormat !== null}
            onClick={() => void handleExport('csv')}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-700" />
            {exportingFormat === 'csv' ? 'Exporting CSV...' : 'Export CSV'}
          </button>
          <button
            type="button"
            disabled={exportingFormat !== null}
            onClick={() => void handleExport('pdf')}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <FileText className="h-3.5 w-3.5" />
            {exportingFormat === 'pdf' ? 'Exporting PDF...' : 'Export PDF'}
          </button>
        </div>
      </div>

      {/* Controls */}
      <Card title="Report Parameters" subtitle="Select reporting window and generate summary">
        <form onSubmit={handleGenerateSummary} className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="report-period" className="block text-xs font-medium text-slate-700">
              Reporting Period
            </label>
            <select
              id="report-period"
              value={period}
              onChange={(e) => setPeriod(e.target.value as ReportPeriod)}
              className="mt-1 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
            >
              <option value="DAILY">DAILY</option>
              <option value="WEEKLY">WEEKLY</option>
              <option value="MONTHLY">MONTHLY</option>
            </select>
          </div>
          <div>
            <label htmlFor="report-start" className="block text-xs font-medium text-slate-700">
              Start Date (optional)
            </label>
            <input
              id="report-start"
              type="date"
              value={startInput}
              onChange={(e) => setStartInput(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="report-end" className="block text-xs font-medium text-slate-700">
              End Date (optional)
            </label>
            <input
              id="report-end"
              type="date"
              value={endInput}
              onChange={(e) => setEndInput(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Generate Summary
          </button>
        </form>
      </Card>

      {exportError && (
        <ErrorBanner
          title="Export Error"
          message={exportError}
          onDismiss={() => setExportError(null)}
        />
      )}

      {summaryQuery.error && (
        <ErrorBanner
          title="Report Summary Error"
          message={getErrorMessage(summaryQuery.error)}
          onRetry={() => void summaryQuery.refetch()}
        />
      )}

      {summaryQuery.isLoading ? (
        <LoadingState label="Generating report summary..." />
      ) : !report ? (
        <EmptyState
          title="No report generated"
          description="Select a reporting period and click Generate Summary."
          icon={<Download className="h-5 w-5" />}
        />
      ) : (
        <div className="space-y-6">
          {/* Metadata Banner */}
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600">
              <div className="flex items-center gap-2">
                <Badge variant="info">{report.reporting_period}</Badge>
                <span>
                  Window: <strong className="text-slate-900">{formatDateTime(report.start_date)}</strong>{' '}
                  to <strong className="text-slate-900">{formatDateTime(report.end_date)}</strong>
                </span>
              </div>
              <span>Generated at: {formatDateTime(report.generated_at)}</span>
            </div>
          </Card>

          {/* Summary KPI Grid */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <Card title="Transaction Fraud">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Total Transactions</dt>
                  <dd className="font-semibold text-slate-900">
                    {report.fraud_analytics.total_transactions.toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Suspicious Txns</dt>
                  <dd className="font-semibold text-amber-700">
                    {report.fraud_analytics.suspicious_transactions.toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Fraud Alerts</dt>
                  <dd className="font-semibold text-rose-700">
                    {report.fraud_analytics.transaction_fraud_alerts.toLocaleString()}
                  </dd>
                </div>
              </dl>
            </Card>

            <Card title="Account Takeover (ATO)">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Total Logins</dt>
                  <dd className="font-semibold text-slate-900">
                    {report.ato_analytics.total_login_events.toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Failed / Blocked</dt>
                  <dd className="font-semibold text-amber-700">
                    {report.ato_analytics.failed_or_blocked_logins.toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">ATO Alerts</dt>
                  <dd className="font-semibold text-rose-700">
                    {report.ato_analytics.ato_alerts.toLocaleString()}
                  </dd>
                </div>
              </dl>
            </Card>

            <Card title="False Positives">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">FP Rate</dt>
                  <dd className="font-semibold text-slate-900">
                    {report.false_positive_analytics.false_positive_rate_percent.toFixed(2)}%
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Resolved FP Alerts</dt>
                  <dd className="font-semibold text-emerald-700">
                    {report.false_positive_analytics.resolved_false_positive_alerts.toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Total Alerts</dt>
                  <dd className="font-semibold text-slate-900">
                    {report.false_positive_analytics.total_alerts.toLocaleString()}
                  </dd>
                </div>
              </dl>
            </Card>

            <Card title="Operational SLAs">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Avg Alert Ack</dt>
                  <dd className="font-semibold text-slate-900">
                    {formatMinutes(report.operational_metrics.average_alert_ack_minutes)}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Avg Case Resolve</dt>
                  <dd className="font-semibold text-slate-900">
                    {formatMinutes(report.operational_metrics.average_case_resolve_minutes)}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Alert Backlog</dt>
                  <dd className="font-semibold text-amber-700">
                    {report.operational_metrics.alert_backlog.toLocaleString()}
                  </dd>
                </div>
              </dl>
            </Card>
          </div>

          {/* Executive Explanations */}
          <Card
            title="Report Key Findings & Explanations"
            subtitle="Automated narrative summary derived from underlying telemetry"
          >
            {report.explanations.length > 0 ? (
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-700">
                {report.explanations.map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="No narrative explanations"
                description="No automated findings were generated for this period."
              />
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

export default ReportsPage;
