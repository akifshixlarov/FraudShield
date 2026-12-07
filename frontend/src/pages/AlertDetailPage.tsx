import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Briefcase,
  CheckCircle2,
  Clock,
  ExternalLink,
  GitBranch,
  ShieldAlert,
  User,
} from 'lucide-react';
import {
  alertsApi,
  casesApi,
  correlationApi,
  customersApi,
  riskApi,
} from '../api/endpoints';
import { ApiError } from '../api/client';
import {
  Badge,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import type { CorrelationResultOut } from '../types/api';

type DialogAction = 'acknowledge' | 'resolve' | 'create_case' | null;

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

function getStatusBadgeVariant(status: string): 'danger' | undefined {
  return status.toUpperCase() === 'NEW' ? 'danger' : undefined;
}

function extractApiErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.detail;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return fallback;
}

function formatEvidenceValue(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export default function AlertDetailPage() {
  const { alertId = '' } = useParams<{ alertId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [activeDialog, setActiveDialog] = useState<DialogAction>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [feedbackSuccess, setFeedbackSuccess] = useState<string | null>(null);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);

  const alertQuery = useQuery({
    queryKey: ['alert', alertId],
    queryFn: () => alertsApi.get(alertId),
    enabled: Boolean(alertId),
  });

  const alert = alertQuery.data;
  const customerId = alert?.customer_id ?? '';

  const customerQuery = useQuery({
    queryKey: ['customer', customerId],
    queryFn: () => customersApi.get(customerId),
    enabled: Boolean(customerId),
  });

  const riskQuery = useQuery({
    queryKey: ['risk', 'latest', customerId],
    queryFn: () => riskApi.getCustomerLatest(customerId),
    enabled: Boolean(customerId),
    retry: false,
  });

  const correlationQuery = useQuery({
    queryKey: ['correlation', 'customer', customerId],
    queryFn: () => correlationApi.listCustomerResults(customerId, { limit: 10, offset: 0 }),
    enabled: Boolean(customerId),
  });

  const acknowledgeMutation = useMutation({
    mutationFn: () => alertsApi.acknowledge(alertId),
    onSuccess: (updatedAlert) => {
      queryClient.setQueryData(['alert', alertId], updatedAlert);
      void queryClient.invalidateQueries({ queryKey: ['alerts'] });
      setActiveDialog(null);
      setFeedbackError(null);
      setFeedbackSuccess('Alert acknowledged successfully.');
    },
    onError: (err) => {
      setActiveDialog(null);
      setFeedbackSuccess(null);
      setFeedbackError(extractApiErrorMessage(err, 'Failed to acknowledge alert.'));
    },
  });

  const resolveMutation = useMutation({
    mutationFn: (note: string) =>
      alertsApi.resolve(alertId, {
        resolution_note: note.trim() ? note.trim() : null,
      }),
    onSuccess: (updatedAlert) => {
      queryClient.setQueryData(['alert', alertId], updatedAlert);
      void queryClient.invalidateQueries({ queryKey: ['alerts'] });
      setActiveDialog(null);
      setResolutionNote('');
      setFeedbackError(null);
      setFeedbackSuccess('Alert resolved successfully.');
    },
    onError: (err) => {
      setActiveDialog(null);
      setFeedbackSuccess(null);
      setFeedbackError(extractApiErrorMessage(err, 'Failed to resolve alert.'));
    },
  });

  const createCaseMutation = useMutation({
    mutationFn: () => casesApi.create({ alert_id: alertId }),
    onSuccess: (createdCase) => {
      void queryClient.invalidateQueries({ queryKey: ['cases'] });
      setActiveDialog(null);
      navigate(`/cases/${createdCase.id}`);
    },
    onError: (err) => {
      setActiveDialog(null);
      setFeedbackSuccess(null);
      if (err instanceof ApiError && err.status === 409) {
        setFeedbackError(
          `A case already exists for this alert (${err.detail}). Please inspect existing cases instead of creating a duplicate.`,
        );
        return;
      }
      setFeedbackError(extractApiErrorMessage(err, 'Failed to create case from alert.'));
    },
  });

  if (alertQuery.isLoading) {
    return <LoadingState label="Loading alert details..." />;
  }

  if (alertQuery.isError || !alert) {
    return (
      <div className="space-y-4">
        <Link
          to="/alerts"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Alerts
        </Link>
        <ErrorBanner
          title="Unable to load alert"
          message={extractApiErrorMessage(alertQuery.error, 'Alert could not be retrieved.')}
          onRetry={() => void alertQuery.refetch()}
        />
      </div>
    );
  }

  const evidenceEntries = Object.entries(alert.evidence ?? {});
  const correlations: CorrelationResultOut[] = correlationQuery.data?.items ?? [];
  const customer = customerQuery.data;
  const latestRisk = riskQuery.data;
  const isActionLoading =
    acknowledgeMutation.isPending ||
    resolveMutation.isPending ||
    createCaseMutation.isPending;

  function handleConfirmDialog() {
    if (activeDialog === 'acknowledge') {
      acknowledgeMutation.mutate();
    } else if (activeDialog === 'resolve') {
      resolveMutation.mutate(resolutionNote);
    } else if (activeDialog === 'create_case') {
      createCaseMutation.mutate();
    }
  }

  const dialogConfig = (() => {
    if (activeDialog === 'acknowledge') {
      return {
        title: 'Acknowledge Alert',
        description:
          'Confirm acknowledging this alert. Its status will transition from NEW to ACKNOWLEDGED and record your user ID.',
        confirmLabel: 'Acknowledge Alert',
      };
    }
    if (activeDialog === 'resolve') {
      return {
        title: 'Resolve Alert',
        description: resolutionNote.trim()
          ? `Confirm resolving this alert with note: "${resolutionNote.trim()}"`
          : 'Confirm resolving this alert without a resolution note.',
        confirmLabel: 'Resolve Alert',
      };
    }
    return {
      title: 'Create Case from Alert',
      description:
        'Confirm creating a formal investigation case linked to this alert. You will be redirected to the new case.',
      confirmLabel: 'Create Case',
    };
  })();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to="/alerts"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Alerts
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
              <ShieldAlert className="h-5 w-5 text-rose-600" />
              {alert.title}
            </h1>
            <Badge
              variant={getStatusBadgeVariant(alert.status)}
              value={alert.status}
            >
              {alert.status}
            </Badge>
            <Badge value={alert.priority}>{alert.priority} PRIORITY</Badge>
          </div>
          <p className="mt-1 font-mono text-xs text-slate-500">Alert ID: {alert.id}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {alert.status === 'NEW' && (
            <button
              type="button"
              disabled={isActionLoading}
              onClick={() => setActiveDialog('acknowledge')}
              className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-50 px-3.5 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              Acknowledge Alert
            </button>
          )}
          <button
            type="button"
            disabled={isActionLoading}
            onClick={() => setActiveDialog('create_case')}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Briefcase className="h-4 w-4" />
            Create Case from Alert
          </button>
        </div>
      </div>

      {feedbackSuccess && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{feedbackSuccess}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedbackSuccess(null)}
            className="text-xs font-medium text-emerald-700 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {feedbackError && (
        <ErrorBanner
          title="Action Failed"
          message={feedbackError}
          onDismiss={() => setFeedbackError(null)}
        />
      )}

      {alert.status === 'ACKNOWLEDGED' && (
        <Card
          title="Resolve Alert"
          subtitle="Provide an optional resolution note before closing this acknowledged alert."
        >
          <div className="space-y-3">
            <div>
              <label
                htmlFor="resolution-note"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Resolution Note (optional)
              </label>
              <textarea
                id="resolution-note"
                rows={3}
                maxLength={1000}
                value={resolutionNote}
                onChange={(e) => setResolutionNote(e.target.value)}
                placeholder="Document findings, false positive rationale, or escalation reference..."
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
              />
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                disabled={isActionLoading}
                onClick={() => setActiveDialog('resolve')}
                className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" />
                Resolve Alert
              </button>
            </div>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Alert Summary" className="lg:col-span-2">
          <p className="text-sm leading-relaxed text-slate-700">{alert.description}</p>
          <dl className="mt-5 grid grid-cols-1 gap-4 border-t border-slate-200 pt-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium text-slate-500">Deduplication Key</dt>
              <dd className="mt-1 break-all font-mono text-xs text-slate-800">
                {alert.dedup_key}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Risk Assessment ID</dt>
              <dd className="mt-1 break-all font-mono text-xs text-slate-800">
                {alert.risk_assessment_id ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Correlation Result ID</dt>
              <dd className="mt-1 break-all font-mono text-xs text-slate-800">
                {alert.correlation_result_id ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Resolution Note</dt>
              <dd className="mt-1 text-xs text-slate-800">
                {alert.resolution_note ?? '—'}
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="Risk Score & Customer">
          <div className="space-y-4">
            <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
              <div>
                <p className="text-xs font-medium text-slate-500">Alert Risk Score</p>
                <p className="mt-0.5 text-2xl font-bold text-slate-900">{alert.risk_score}</p>
              </div>
              <Badge value={alert.risk_level}>{alert.risk_level}</Badge>
            </div>

            {latestRisk && (
              <div className="rounded-lg border border-slate-200 px-3.5 py-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700">
                    Latest Customer Risk Assessment
                  </span>
                  <Badge value={latestRisk.risk_level}>{latestRisk.risk_level}</Badge>
                </div>
                <p className="mt-1 text-slate-600">
                  Score: <span className="font-semibold text-slate-900">{latestRisk.overall_score}</span>
                  {' · '}
                  Evaluated {formatTimestamp(latestRisk.evaluated_at)}
                </p>
                {latestRisk.explanation && (
                  <p className="mt-1.5 text-slate-500">{latestRisk.explanation}</p>
                )}
              </div>
            )}

            <div className="border-t border-slate-200 pt-4">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <User className="h-3.5 w-3.5 text-slate-400" />
                  Customer Reference
                </span>
                <Link
                  to={`/customers/${alert.customer_id}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:underline"
                >
                  View Profile
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
              {customerQuery.isLoading ? (
                <p className="mt-2 text-xs text-slate-500">Loading customer...</p>
              ) : customer ? (
                <div className="mt-2 space-y-1 text-xs text-slate-600">
                  <p className="font-semibold text-slate-900">
                    {customer.first_name} {customer.last_name} ({customer.customer_reference})
                  </p>
                  <p>{customer.email}</p>
                  <p>
                    Status: <Badge value={customer.customer_status}>{customer.customer_status}</Badge>
                  </p>
                </div>
              ) : (
                <p className="mt-2 font-mono text-xs text-slate-600">{alert.customer_id}</p>
              )}
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card
          title="Triggered Rule Codes"
          subtitle="Detection rules that contributed to this alert"
        >
          {alert.related_rule_codes.length === 0 ? (
            <EmptyState
              title="No rule codes recorded"
              description="This alert does not list individual triggered rule codes."
            />
          ) : (
            <div className="flex flex-wrap gap-2">
              {alert.related_rule_codes.map((ruleCode) => (
                <span
                  key={ruleCode}
                  className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-xs font-medium text-slate-800"
                >
                  {ruleCode}
                </span>
              ))}
            </div>
          )}
        </Card>

        <Card
          title="Related Transaction IDs"
          subtitle="Transactions associated with this alert"
        >
          {alert.related_transaction_ids.length === 0 ? (
            <EmptyState
              title="No related transactions"
              description="No specific transaction IDs are linked to this alert."
            />
          ) : (
            <ul className="divide-y divide-slate-200 rounded-md border border-slate-200">
              {alert.related_transaction_ids.map((txId) => (
                <li
                  key={txId}
                  className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
                >
                  <span className="truncate font-mono text-slate-800">{txId}</span>
                  <Link
                    to={`/transactions?customer_id=${encodeURIComponent(alert.customer_id)}`}
                    className="inline-flex shrink-0 items-center gap-1 font-medium text-sky-700 hover:underline"
                  >
                    Transactions
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card
        title="Detection Evidence"
        subtitle="Structured evidence captured when the alert was raised"
      >
        {evidenceEntries.length === 0 ? (
          <EmptyState
            title="No evidence payload"
            description="No structured evidence attributes were attached to this alert."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                <tr>
                  <th scope="col" className="w-1/4 px-3 py-2.5">
                    Attribute
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Value
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 bg-white">
                {evidenceEntries.map(([key, value]) => (
                  <tr key={key}>
                    <td className="align-top px-3 py-2.5 font-mono font-medium text-slate-800">
                      {key}
                    </td>
                    <td className="px-3 py-2.5 text-slate-700">
                      {typeof value === 'object' && value !== null ? (
                        <pre className="overflow-x-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-800">
                          {formatEvidenceValue(value)}
                        </pre>
                      ) : (
                        <span className="font-mono">{formatEvidenceValue(value)}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card
        title="Correlated Events"
        subtitle="Multi-signal correlation patterns detected for this customer"
      >
        {correlationQuery.isLoading ? (
          <LoadingState compact label="Loading correlated events..." />
        ) : correlationQuery.isError ? (
          <ErrorBanner
            title="Unable to load correlated events"
            message={extractApiErrorMessage(
              correlationQuery.error,
              'Failed to fetch customer correlation results.',
            )}
            onRetry={() => void correlationQuery.refetch()}
          />
        ) : correlations.length === 0 ? (
          <EmptyState
            title="No correlated events"
            description="No correlation patterns have been recorded for this customer."
          />
        ) : (
          <div className="space-y-3">
            {correlations.map((corr) => {
              const isLinked = alert.correlation_result_id === corr.id;
              return (
                <div
                  key={corr.id}
                  className={`rounded-lg border p-4 ${
                    isLinked
                      ? 'border-sky-300 bg-sky-50/40'
                      : 'border-slate-200 bg-white'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <GitBranch className="h-4 w-4 text-slate-500" />
                      <span className="text-sm font-semibold text-slate-900">
                        {corr.pattern_name}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">
                        {corr.pattern_code}
                      </span>
                      {isLinked && <Badge variant="info">Linked to Alert</Badge>}
                    </div>
                    <span className="text-xs text-slate-500">
                      Window: {corr.window_minutes}m · {formatTimestamp(corr.correlation_timestamp)}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-slate-600">{corr.explanation}</p>
                  {corr.matched_rule_codes.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {corr.matched_rule_codes.map((code) => (
                        <span
                          key={code}
                          className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-700"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <Card
        title="Audit Trail & Timestamps"
        subtitle="Lifecycle timestamps and actor identifiers"
      >
        <dl className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-md border border-slate-200 p-3">
            <dt className="flex items-center gap-1 font-medium text-slate-500">
              <Clock className="h-3.5 w-3.5" />
              Created At
            </dt>
            <dd className="mt-1 font-medium text-slate-900">
              {formatTimestamp(alert.created_at)}
            </dd>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <dt className="flex items-center gap-1 font-medium text-slate-500">
              <Clock className="h-3.5 w-3.5" />
              Last Updated
            </dt>
            <dd className="mt-1 font-medium text-slate-900">
              {formatTimestamp(alert.updated_at)}
            </dd>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <dt className="font-medium text-slate-500">Acknowledged At</dt>
            <dd className="mt-1 font-medium text-slate-900">
              {formatTimestamp(alert.acknowledged_at)}
            </dd>
            <dt className="mt-2 font-medium text-slate-500">Acknowledged By</dt>
            <dd className="mt-0.5 break-all font-mono text-slate-700">
              {alert.acknowledged_by ?? '—'}
            </dd>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <dt className="font-medium text-slate-500">Resolved At</dt>
            <dd className="mt-1 font-medium text-slate-900">
              {formatTimestamp(alert.resolved_at)}
            </dd>
            <dt className="mt-2 font-medium text-slate-500">Resolved By</dt>
            <dd className="mt-0.5 break-all font-mono text-slate-700">
              {alert.resolved_by ?? '—'}
            </dd>
          </div>
        </dl>
      </Card>

      <ConfirmDialog
        isOpen={activeDialog !== null}
        title={dialogConfig.title}
        description={dialogConfig.description}
        confirmLabel={dialogConfig.confirmLabel}
        isLoading={isActionLoading}
        onConfirm={handleConfirmDialog}
        onCancel={() => {
          if (!isActionLoading) setActiveDialog(null);
        }}
      />
    </div>
  );
}
