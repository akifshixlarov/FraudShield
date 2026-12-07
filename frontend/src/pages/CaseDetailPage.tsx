import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FileText,
  Link2,
  MessageSquarePlus,
  PhoneCall,
  ShieldAlert,
  UserCheck,
  UserPlus,
} from 'lucide-react';
import { casesApi, usersApi } from '../api/endpoints';
import {
  Badge,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import { useAuth } from '../features/auth/AuthContext';
import type {
  CaseOut,
  CaseStatus,
  EvidenceType,
  NoteCategory,
  ResolutionOutcome,
  VerificationMethod,
  VerificationOutcome,
  VerificationOut,
} from '../types/api';

type TabKey = 'overview' | 'notes' | 'evidence' | 'verification' | 'timeline';

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: 'overview', label: 'Overview' },
  { key: 'notes', label: 'Investigation Notes' },
  { key: 'evidence', label: 'Evidence' },
  { key: 'verification', label: 'Customer Verification' },
  { key: 'timeline', label: 'Activity Timeline' },
];

const NOTE_CATEGORIES: NoteCategory[] = [
  'INITIAL_REVIEW',
  'TRANSACTION_REVIEW',
  'ACCOUNT_SECURITY_REVIEW',
  'CUSTOMER_CONTACT',
  'EVIDENCE_REVIEW',
  'ESCALATION',
  'FINAL_DECISION',
];

const EVIDENCE_TYPES: EvidenceType[] = [
  'TRANSACTION',
  'LOGIN_EVENT',
  'DETECTION_RESULT',
  'CORRELATION_RESULT',
  'ALERT',
  'SECURITY_EVENT',
];

const RESOLUTION_OUTCOMES: ResolutionOutcome[] = [
  'FRAUD_CONFIRMED',
  'FALSE_POSITIVE',
  'LEGITIMATE_ACTIVITY',
  'INSUFFICIENT_EVIDENCE',
  'ESCALATED',
  'CUSTOMER_UNREACHABLE',
];

const VERIFICATION_METHODS: VerificationMethod[] = [
  'SIMULATED_PHONE_CALL',
  'SIMULATED_EMAIL',
  'SIMULATED_IN_APP_CONFIRMATION',
];

const VERIFICATION_OUTCOMES: VerificationOutcome[] = [
  'CONFIRMED_LEGITIMATE',
  'CONFIRMED_FRAUD',
  'CUSTOMER_UNREACHABLE',
  'INCONCLUSIVE',
];

const STATUS_TRANSITIONS: Record<string, CaseStatus[]> = {
  OPEN: ['IN_PROGRESS', 'PENDING_CUSTOMER', 'ESCALATED'],
  IN_PROGRESS: ['PENDING_CUSTOMER', 'ESCALATED', 'RESOLVED'],
  PENDING_CUSTOMER: ['IN_PROGRESS', 'ESCALATED', 'RESOLVED'],
  ESCALATED: ['IN_PROGRESS', 'PENDING_CUSTOMER', 'RESOLVED'],
  RESOLVED: ['CLOSED', 'IN_PROGRESS'],
  CLOSED: [],
};

function formatTimestamp(iso: string | null): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatLabel(value: string): string {
  return value.replace(/_/g, ' ');
}

function getErrorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  return 'An unexpected error occurred.';
}

type ConfirmActionState =
  | { type: 'claim'; analystId: string }
  | { type: 'assign'; analystId: string; reason: string }
  | { type: 'status'; nextStatus: CaseStatus }
  | {
      type: 'resolve';
      resolution_outcome: ResolutionOutcome;
      resolution_explanation: string;
      close_immediately: boolean;
    }
  | null;

export function CaseDetailPage() {
  const { caseId = '' } = useParams<{ caseId: string }>();
  const { user, isAdmin } = useAuth();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<TabKey>('overview');
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<ConfirmActionState>(null);

  // Assign modal state (Admin)
  const [isAssignModalOpen, setIsAssignModalOpen] = useState(false);
  const [assignAnalystId, setAssignAnalystId] = useState('');
  const [assignReason, setAssignReason] = useState('');

  // Resolve modal state
  const [isResolveModalOpen, setIsResolveModalOpen] = useState(false);
  const [resolutionOutcome, setResolutionOutcome] =
    useState<ResolutionOutcome>('FRAUD_CONFIRMED');
  const [resolutionExplanation, setResolutionExplanation] = useState('');
  const [closeImmediately, setCloseImmediately] = useState(false);

  const {
    data: caseData,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => casesApi.get(caseId),
    enabled: Boolean(caseId),
  });

  const usersQuery = useQuery({
    queryKey: ['users', 'assign-list'],
    queryFn: () => usersApi.list({ limit: 100 }),
    enabled: isAdmin && isAssignModalOpen,
  });

  const invalidateCaseQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['case', caseId] }),
      queryClient.invalidateQueries({ queryKey: ['case-timeline', caseId] }),
      queryClient.invalidateQueries({ queryKey: ['cases'] }),
    ]);
  };

  const assignMutation = useMutation({
    mutationFn: (payload: { assigned_analyst_id: string; reason?: string }) =>
      casesApi.assign(caseId, payload),
    onSuccess: async () => {
      setActionError(null);
      setConfirmAction(null);
      setIsAssignModalOpen(false);
      setAssignReason('');
      await invalidateCaseQueries();
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionError(getErrorMessage(err));
    },
  });

  const statusMutation = useMutation({
    mutationFn: (nextStatus: CaseStatus) =>
      casesApi.updateStatus(caseId, { status: nextStatus }),
    onSuccess: async () => {
      setActionError(null);
      setConfirmAction(null);
      await invalidateCaseQueries();
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionError(getErrorMessage(err));
    },
  });

  const resolveMutation = useMutation({
    mutationFn: (payload: {
      resolution_outcome: ResolutionOutcome;
      resolution_explanation: string;
      close_immediately: boolean;
    }) => casesApi.resolve(caseId, payload),
    onSuccess: async () => {
      setActionError(null);
      setConfirmAction(null);
      setIsResolveModalOpen(false);
      setResolutionExplanation('');
      setCloseImmediately(false);
      await invalidateCaseQueries();
    },
    onError: (err) => {
      setConfirmAction(null);
      setActionError(getErrorMessage(err));
    },
  });

  const isMutatingHeader =
    assignMutation.isPending ||
    statusMutation.isPending ||
    resolveMutation.isPending;

  const handleConfirmExecute = () => {
    if (!confirmAction) return;
    if (confirmAction.type === 'claim') {
      assignMutation.mutate({
        assigned_analyst_id: confirmAction.analystId,
        reason: 'Self-claimed by analyst',
      });
    } else if (confirmAction.type === 'assign') {
      assignMutation.mutate({
        assigned_analyst_id: confirmAction.analystId,
        reason: confirmAction.reason || undefined,
      });
    } else if (confirmAction.type === 'status') {
      statusMutation.mutate(confirmAction.nextStatus);
    } else if (confirmAction.type === 'resolve') {
      resolveMutation.mutate({
        resolution_outcome: confirmAction.resolution_outcome,
        resolution_explanation: confirmAction.resolution_explanation,
        close_immediately: confirmAction.close_immediately,
      });
    }
  };

  const getConfirmDialogProps = (): {
    title: string;
    description: string;
    confirmLabel: string;
    tone: 'primary' | 'danger';
  } => {
    if (!confirmAction) {
      return {
        title: '',
        description: '',
        confirmLabel: 'Confirm',
        tone: 'primary',
      };
    }
    switch (confirmAction.type) {
      case 'claim':
        return {
          title: 'Claim Investigation Case',
          description: `Assign case ${caseData?.case_reference ?? caseId} to yourself (${user?.username ?? confirmAction.analystId})?`,
          confirmLabel: 'Claim Case',
          tone: 'primary',
        };
      case 'assign':
        return {
          title: 'Assign Case Analyst',
          description: `Assign case ${caseData?.case_reference ?? caseId} to analyst ${confirmAction.analystId}?`,
          confirmLabel: 'Assign Analyst',
          tone: 'primary',
        };
      case 'status':
        return {
          title: 'Confirm Status Transition',
          description: `Transition case ${caseData?.case_reference ?? caseId} from ${caseData?.status} to ${confirmAction.nextStatus}?`,
          confirmLabel: `Move to ${formatLabel(confirmAction.nextStatus)}`,
          tone: confirmAction.nextStatus === 'ESCALATED' ? 'danger' : 'primary',
        };
      case 'resolve':
        return {
          title: confirmAction.close_immediately
            ? 'Resolve & Close Case'
            : 'Resolve Case',
          description: `Mark case ${caseData?.case_reference ?? caseId} as ${formatLabel(confirmAction.resolution_outcome)}${confirmAction.close_immediately ? ' and close it immediately (case will become read-only)' : ''}?`,
          confirmLabel: confirmAction.close_immediately
            ? 'Resolve & Close'
            : 'Resolve Case',
          tone:
            confirmAction.resolution_outcome === 'FRAUD_CONFIRMED' ||
            confirmAction.close_immediately
              ? 'danger'
              : 'primary',
        };
    }
  };

  if (isLoading) {
    return <LoadingState label="Loading case details..." />;
  }

  if (isError || !caseData) {
    return (
      <div className="space-y-4">
        <Link
          to="/cases"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Cases
        </Link>
        <ErrorBanner
          title="Unable to load case"
          message={error ? getErrorMessage(error) : 'Case not found.'}
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  const isClosed = caseData.status === 'CLOSED';
  const availableTransitions = STATUS_TRANSITIONS[caseData.status] ?? [];
  const confirmProps = getConfirmDialogProps();

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/cases"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Cases
        </Link>
      </div>

      {actionError && (
        <ErrorBanner
          title="Action Failed"
          message={actionError}
          onDismiss={() => setActionError(null)}
        />
      )}

      {/* Case Header */}
      <Card>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                {caseData.case_reference}
              </span>
              <Badge value={caseData.priority}>{caseData.priority}</Badge>
              <Badge value={caseData.status}>
                {formatLabel(caseData.status)}
              </Badge>
            </div>
            <h1 className="text-xl font-semibold text-slate-900">
              {caseData.title}
            </h1>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-600">
              <span>
                Customer:{' '}
                <Link
                  to={`/customers/${caseData.customer_id}`}
                  className="font-mono font-medium text-sky-700 hover:underline"
                >
                  {caseData.customer_id}
                </Link>
              </span>
              <span>
                Assigned Analyst:{' '}
                <span className="font-mono font-medium text-slate-800">
                  {caseData.assigned_analyst_id ?? 'Unassigned'}
                </span>
              </span>
              <span>Created: {formatTimestamp(caseData.created_at)}</span>
            </div>
          </div>

          {/* Header Actions */}
          {!isClosed && (
            <div className="flex flex-wrap items-center gap-2">
              {!caseData.assigned_analyst_id && user?.id && (
                <button
                  type="button"
                  onClick={() =>
                    setConfirmAction({ type: 'claim', analystId: user.id })
                  }
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <UserCheck className="h-3.5 w-3.5" />
                  Claim Case
                </button>
              )}

              {isAdmin && (
                <button
                  type="button"
                  onClick={() => {
                    setAssignAnalystId(caseData.assigned_analyst_id ?? '');
                    setIsAssignModalOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  Assign Analyst
                </button>
              )}

              {availableTransitions.map((nextStatus) => {
                if (nextStatus === 'RESOLVED') {
                  return (
                    <button
                      key={nextStatus}
                      type="button"
                      onClick={() => setIsResolveModalOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Resolve / Close
                    </button>
                  );
                }

                const isEscalate = nextStatus === 'ESCALATED';
                return (
                  <button
                    key={nextStatus}
                    type="button"
                    onClick={() =>
                      setConfirmAction({ type: 'status', nextStatus })
                    }
                    className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                      isEscalate
                        ? 'bg-rose-600 text-white hover:bg-rose-700'
                        : 'bg-slate-900 text-white hover:bg-slate-800'
                    }`}
                  >
                    Move to {formatLabel(nextStatus)}
                  </button>
                );
              })}

              {caseData.status !== 'RESOLVED' &&
                !availableTransitions.includes('RESOLVED') && (
                  <button
                    type="button"
                    onClick={() => setIsResolveModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Resolve / Close
                  </button>
                )}
            </div>
          )}
        </div>
      </Card>

      {/* Tabs Navigation */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex flex-wrap gap-6" aria-label="Case sections">
          {TABS.map((tab) => {
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`border-b-2 px-1 pb-3 text-sm font-medium transition-colors ${
                  isActive
                    ? 'border-slate-900 text-slate-900'
                    : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Tab Content */}
      {activeTab === 'overview' && <OverviewTab caseData={caseData} />}
      {activeTab === 'notes' && (
        <NotesTab caseId={caseId} isClosed={isClosed} />
      )}
      {activeTab === 'evidence' && (
        <EvidenceTab caseId={caseId} isClosed={isClosed} />
      )}
      {activeTab === 'verification' && (
        <VerificationTab caseId={caseId} isClosed={isClosed} />
      )}
      {activeTab === 'timeline' && <TimelineTab caseId={caseId} />}

      {/* Admin Assign Analyst Modal */}
      {isAssignModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="assign-modal-title"
          className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 shadow-lg">
            <h3
              id="assign-modal-title"
              className="text-base font-semibold text-slate-900"
            >
              Assign Analyst
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Select an analyst from the directory or enter an analyst UUID
              directly.
            </p>
            <div className="mt-4 space-y-3">
              {usersQuery.data && usersQuery.data.items.length > 0 && (
                <div>
                  <label
                    htmlFor="assign-user-select"
                    className="mb-1 block text-xs font-medium text-slate-700"
                  >
                    Select User
                  </label>
                  <select
                    id="assign-user-select"
                    value={assignAnalystId}
                    onChange={(e) => setAssignAnalystId(e.target.value)}
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                  >
                    <option value="">-- Choose user --</option>
                    {usersQuery.data.items.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.username} ({u.role}
                        {u.analyst_profile
                          ? ` · ${u.analyst_profile.display_name}`
                          : ''}
                        )
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label
                  htmlFor="assign-analyst-uuid"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Analyst UUID
                </label>
                <input
                  id="assign-analyst-uuid"
                  type="text"
                  value={assignAnalystId}
                  onChange={(e) => setAssignAnalystId(e.target.value)}
                  placeholder="Enter analyst UUID..."
                  className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="assign-reason"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Reason (optional)
                </label>
                <input
                  id="assign-reason"
                  type="text"
                  value={assignReason}
                  onChange={(e) => setAssignReason(e.target.value)}
                  placeholder="Workload balancing, escalation, etc."
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsAssignModalOpen(false)}
                className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!assignAnalystId.trim()}
                onClick={() =>
                  setConfirmAction({
                    type: 'assign',
                    analystId: assignAnalystId.trim(),
                    reason: assignReason.trim(),
                  })
                }
                className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                Continue
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Resolve / Close Modal */}
      {isResolveModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="resolve-modal-title"
          className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <div className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-5 shadow-lg">
            <h3
              id="resolve-modal-title"
              className="text-base font-semibold text-slate-900"
            >
              Resolve Investigation Case
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Record the final investigation outcome and explanation.
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label
                  htmlFor="resolve-outcome"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Resolution Outcome
                </label>
                <select
                  id="resolve-outcome"
                  value={resolutionOutcome}
                  onChange={(e) =>
                    setResolutionOutcome(e.target.value as ResolutionOutcome)
                  }
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                >
                  {RESOLUTION_OUTCOMES.map((outcome) => (
                    <option key={outcome} value={outcome}>
                      {formatLabel(outcome)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="resolve-explanation"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Resolution Explanation
                </label>
                <textarea
                  id="resolve-explanation"
                  rows={4}
                  value={resolutionExplanation}
                  onChange={(e) => setResolutionExplanation(e.target.value)}
                  placeholder="Summarize findings, customer verification results, and decision rationale..."
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                />
              </div>

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={closeImmediately}
                  onChange={(e) => setCloseImmediately(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-500"
                />
                <span>
                  Close case immediately (prevents further notes, evidence, or
                  verifications)
                </span>
              </label>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsResolveModalOpen(false)}
                className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!resolutionExplanation.trim()}
                onClick={() =>
                  setConfirmAction({
                    type: 'resolve',
                    resolution_outcome: resolutionOutcome,
                    resolution_explanation: resolutionExplanation.trim(),
                    close_immediately: closeImmediately,
                  })
                }
                className="rounded-md bg-emerald-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                Review & Confirm
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Shared ConfirmDialog */}
      <ConfirmDialog
        isOpen={confirmAction !== null}
        title={confirmProps.title}
        description={confirmProps.description}
        confirmLabel={confirmProps.confirmLabel}
        tone={confirmProps.tone}
        isLoading={isMutatingHeader}
        onConfirm={handleConfirmExecute}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Tab 1: Overview                                                            */
/* -------------------------------------------------------------------------- */

function OverviewTab({ caseData }: { caseData: CaseOut }) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <Card title="Case Summary" className="lg:col-span-2">
        <div className="space-y-4">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Description
            </h3>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">
              {caseData.description || 'No description provided.'}
            </p>
          </div>

          {caseData.resolution_outcome && (
            <div className="rounded-md border border-slate-200 bg-slate-50 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Resolution Details
                </h3>
                <Badge value={caseData.resolution_outcome}>
                  {formatLabel(caseData.resolution_outcome)}
                </Badge>
              </div>
              <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">
                {caseData.resolution_explanation || 'No explanation provided.'}
              </p>
              <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-500">
                <span>
                  Resolved by:{' '}
                  <span className="font-mono text-slate-700">
                    {caseData.resolved_by ?? '—'}
                  </span>
                </span>
                <span>Resolved at: {formatTimestamp(caseData.resolved_at)}</span>
                {caseData.closed_at && (
                  <span>Closed at: {formatTimestamp(caseData.closed_at)}</span>
                )}
              </div>
            </div>
          )}
        </div>
      </Card>

      <Card title="Metadata & References">
        <dl className="space-y-3 text-sm">
          <div>
            <dt className="text-xs font-medium text-slate-500">
              Case Reference
            </dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-900">
              {caseData.case_reference}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Customer ID</dt>
            <dd className="mt-0.5 font-mono text-xs">
              <Link
                to={`/customers/${caseData.customer_id}`}
                className="text-sky-700 hover:underline"
              >
                {caseData.customer_id}
              </Link>
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">
              Primary Alert
            </dt>
            <dd className="mt-0.5 font-mono text-xs">
              {caseData.primary_alert_id ? (
                <Link
                  to={`/alerts?alert_id=${caseData.primary_alert_id}`}
                  className="text-sky-700 hover:underline"
                >
                  {caseData.primary_alert_id}
                </Link>
              ) : (
                <span className="font-sans text-slate-400">None</span>
              )}
            </dd>
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 pt-3">
            <dt className="text-xs font-medium text-slate-500">Priority</dt>
            <dd>
              <Badge value={caseData.priority}>{caseData.priority}</Badge>
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="text-xs font-medium text-slate-500">Status</dt>
            <dd>
              <Badge value={caseData.status}>
                {formatLabel(caseData.status)}
              </Badge>
            </dd>
          </div>
          <div className="border-t border-slate-100 pt-3">
            <dt className="text-xs font-medium text-slate-500">
              Assigned Analyst
            </dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-800">
              {caseData.assigned_analyst_id ?? 'Unassigned'}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Created By</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-800">
              {caseData.created_by ?? 'System'}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Created At</dt>
            <dd className="mt-0.5 text-xs text-slate-700">
              {formatTimestamp(caseData.created_at)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Last Updated</dt>
            <dd className="mt-0.5 text-xs text-slate-700">
              {formatTimestamp(caseData.updated_at)}
            </dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Tab 2: Investigation Notes (Append-Only)                                   */
/* -------------------------------------------------------------------------- */

function NotesTab({ caseId, isClosed }: { caseId: string; isClosed: boolean }) {
  const queryClient = useQueryClient();
  const [category, setCategory] = useState<NoteCategory>('INITIAL_REVIEW');
  const [content, setContent] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const notesQuery = useQuery({
    queryKey: ['case-notes', caseId],
    queryFn: () => casesApi.listNotes(caseId, { limit: 100 }),
  });

  const addNoteMutation = useMutation({
    mutationFn: () =>
      casesApi.addNote(caseId, { category, content: content.trim() }),
    onSuccess: async () => {
      setContent('');
      setFormError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['case-notes', caseId] }),
        queryClient.invalidateQueries({ queryKey: ['case-timeline', caseId] }),
      ]);
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!content.trim() || isClosed) return;
    addNoteMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <Card
        title="Add Investigation Note"
        subtitle="Notes are append-only and permanently recorded in the audit trail."
      >
        {isClosed && (
          <div className="mb-3 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            This case is CLOSED. Investigation notes are read-only.
          </div>
        )}
        {formError && (
          <div className="mb-3">
            <ErrorBanner
              message={formError}
              onDismiss={() => setFormError(null)}
            />
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label
              htmlFor="note-category"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Category
            </label>
            <select
              id="note-category"
              disabled={isClosed}
              value={category}
              onChange={(e) => setCategory(e.target.value as NoteCategory)}
              className="w-full max-w-xs rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
            >
              {NOTE_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {formatLabel(cat)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label
              htmlFor="note-content"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Note Content
            </label>
            <textarea
              id="note-content"
              rows={3}
              disabled={isClosed}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Document investigation findings, observations, or next steps..."
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={isClosed || !content.trim() || addNoteMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              {addNoteMutation.isPending ? 'Adding...' : 'Add Note'}
            </button>
          </div>
        </form>
      </Card>

      <Card title="Notes History">
        {notesQuery.isLoading ? (
          <LoadingState compact label="Loading notes..." />
        ) : notesQuery.isError ? (
          <ErrorBanner
            message={getErrorMessage(notesQuery.error)}
            onRetry={() => void notesQuery.refetch()}
          />
        ) : (notesQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="No investigation notes yet"
            description="Add the first note above to begin documenting the investigation."
          />
        ) : (
          <ul className="space-y-3">
            {notesQuery.data?.items.map((note) => (
              <li
                key={note.id}
                className="rounded-md border border-slate-200 bg-slate-50/60 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge variant="info">{formatLabel(note.category)}</Badge>
                  <div className="text-xs text-slate-500">
                    Author:{' '}
                    <span className="font-mono text-slate-700">
                      {note.author_id ?? 'System'}
                    </span>{' '}
                    · {formatTimestamp(note.created_at)}
                  </div>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">
                  {note.content}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Tab 3: Evidence                                                            */
/* -------------------------------------------------------------------------- */

function EvidenceTab({
  caseId,
  isClosed,
}: {
  caseId: string;
  isClosed: boolean;
}) {
  const queryClient = useQueryClient();
  const [evidenceType, setEvidenceType] = useState<EvidenceType>('TRANSACTION');
  const [referenceId, setReferenceId] = useState('');
  const [summary, setSummary] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const evidenceQuery = useQuery({
    queryKey: ['case-evidence', caseId],
    queryFn: () => casesApi.listEvidence(caseId, { limit: 100 }),
  });

  const addEvidenceMutation = useMutation({
    mutationFn: () =>
      casesApi.addEvidence(caseId, {
        evidence_type: evidenceType,
        reference_id: referenceId.trim(),
        summary: summary.trim(),
      }),
    onSuccess: async () => {
      setReferenceId('');
      setSummary('');
      setFormError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['case-evidence', caseId] }),
        queryClient.invalidateQueries({ queryKey: ['case-timeline', caseId] }),
      ]);
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!referenceId.trim() || !summary.trim() || isClosed) return;
    addEvidenceMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <Card
        title="Link Evidence Reference"
        subtitle="Attach transactions, login events, detection results, or alerts to this case."
      >
        {isClosed && (
          <div className="mb-3 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            This case is CLOSED. Evidence linking is disabled.
          </div>
        )}
        {formError && (
          <div className="mb-3">
            <ErrorBanner
              message={formError}
              onDismiss={() => setFormError(null)}
            />
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="evidence-type"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Evidence Type
              </label>
              <select
                id="evidence-type"
                disabled={isClosed}
                value={evidenceType}
                onChange={(e) =>
                  setEvidenceType(e.target.value as EvidenceType)
                }
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
              >
                {EVIDENCE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {formatLabel(type)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label
                htmlFor="evidence-reference-id"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Reference ID (UUID)
              </label>
              <input
                id="evidence-reference-id"
                type="text"
                disabled={isClosed}
                value={referenceId}
                onChange={(e) => setReferenceId(e.target.value)}
                placeholder="e.g. 550e8400-e29b-41d4-a716-446655440000"
                className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 disabled:bg-slate-100"
              />
            </div>
          </div>
          <div>
            <label
              htmlFor="evidence-summary"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Summary
            </label>
            <textarea
              id="evidence-summary"
              rows={2}
              disabled={isClosed}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Explain why this entity is relevant to the investigation..."
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={
                isClosed ||
                !referenceId.trim() ||
                !summary.trim() ||
                addEvidenceMutation.isPending
              }
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Link2 className="h-3.5 w-3.5" />
              {addEvidenceMutation.isPending ? 'Linking...' : 'Link Evidence'}
            </button>
          </div>
        </form>
      </Card>

      <Card title="Linked Evidence">
        {evidenceQuery.isLoading ? (
          <LoadingState compact label="Loading linked evidence..." />
        ) : evidenceQuery.isError ? (
          <ErrorBanner
            message={getErrorMessage(evidenceQuery.error)}
            onRetry={() => void evidenceQuery.refetch()}
          />
        ) : (evidenceQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            icon={<Link2 className="h-5 w-5" />}
            title="No evidence linked"
            description="Link transactions, login events, or alerts to build the case evidence record."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Reference ID</th>
                  <th className="px-4 py-2.5">Summary</th>
                  <th className="px-4 py-2.5">Added By</th>
                  <th className="px-4 py-2.5">Linked At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 bg-white">
                {evidenceQuery.data?.items.map((item) => (
                  <tr key={item.id}>
                    <td className="whitespace-nowrap px-4 py-3">
                      <Badge variant="neutral">
                        {formatLabel(item.evidence_type)}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-800">
                      {item.reference_id}
                    </td>
                    <td className="px-4 py-3 text-sm text-slate-700">
                      {item.summary}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600">
                      {item.added_by ?? 'System'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {formatTimestamp(item.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Tab 4: Customer Verification (SIMULATION ONLY)                             */
/* -------------------------------------------------------------------------- */

function VerificationTab({
  caseId,
  isClosed,
}: {
  caseId: string;
  isClosed: boolean;
}) {
  const queryClient = useQueryClient();
  const [method, setMethod] = useState<VerificationMethod>(
    'SIMULATED_PHONE_CALL',
  );
  const [initNotes, setInitNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const verificationsQuery = useQuery({
    queryKey: ['case-verifications', caseId],
    queryFn: () => casesApi.listVerifications(caseId, { limit: 100 }),
  });

  const initiateMutation = useMutation({
    mutationFn: () =>
      casesApi.initiateVerification(caseId, {
        verification_method: method,
        analyst_notes: initNotes.trim() || undefined,
      }),
    onSuccess: async () => {
      setInitNotes('');
      setFormError(null);
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['case-verifications', caseId],
        }),
        queryClient.invalidateQueries({ queryKey: ['case', caseId] }),
        queryClient.invalidateQueries({ queryKey: ['case-timeline', caseId] }),
      ]);
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  });

  const handleInitiate = (e: React.FormEvent) => {
    e.preventDefault();
    if (isClosed) return;
    initiateMutation.mutate();
  };

  return (
    <div className="space-y-6">
      {/* Explicit Simulation Banner */}
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-amber-950"
      >
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
        <div className="text-sm">
          <p className="font-semibold">
            SIMULATION ONLY — No real phone, email, or SMS contact occurs
          </p>
          <p className="mt-0.5 text-xs text-amber-800">
            Customer verification actions in FraudShield simulate outbound
            contact workflows for investigation tracking and audit logging only.
          </p>
        </div>
      </div>

      <Card title="Initiate Simulated Verification">
        {isClosed && (
          <div className="mb-3 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            This case is CLOSED. New verifications cannot be initiated.
          </div>
        )}
        {formError && (
          <div className="mb-3">
            <ErrorBanner
              message={formError}
              onDismiss={() => setFormError(null)}
            />
          </div>
        )}
        <form onSubmit={handleInitiate} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="verification-method"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Simulated Contact Method
              </label>
              <select
                id="verification-method"
                disabled={isClosed}
                value={method}
                onChange={(e) =>
                  setMethod(e.target.value as VerificationMethod)
                }
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
              >
                {VERIFICATION_METHODS.map((m) => (
                  <option key={m} value={m}>
                    {formatLabel(m)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label
                htmlFor="verification-init-notes"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Analyst Notes (optional)
              </label>
              <input
                id="verification-init-notes"
                type="text"
                disabled={isClosed}
                value={initNotes}
                onChange={(e) => setInitNotes(e.target.value)}
                placeholder="Reason or context for simulated outreach..."
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={isClosed || initiateMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <PhoneCall className="h-3.5 w-3.5" />
              {initiateMutation.isPending
                ? 'Initiating...'
                : 'Initiate Simulated Verification'}
            </button>
          </div>
        </form>
      </Card>

      <Card title="Verification History">
        {verificationsQuery.isLoading ? (
          <LoadingState compact label="Loading verifications..." />
        ) : verificationsQuery.isError ? (
          <ErrorBanner
            message={getErrorMessage(verificationsQuery.error)}
            onRetry={() => void verificationsQuery.refetch()}
          />
        ) : (verificationsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" />}
            title="No simulated verifications yet"
            description="Initiate a simulated verification above to record customer outreach."
          />
        ) : (
          <div className="space-y-4">
            {verificationsQuery.data?.items.map((v) => (
              <VerificationItem
                key={v.id}
                caseId={caseId}
                verification={v}
                isClosed={isClosed}
              />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

function VerificationItem({
  caseId,
  verification,
  isClosed,
}: {
  caseId: string;
  verification: VerificationOut;
  isClosed: boolean;
}) {
  const queryClient = useQueryClient();
  const [outcome, setOutcome] = useState<VerificationOutcome>(
    'CONFIRMED_LEGITIMATE',
  );
  const [notes, setNotes] = useState('');
  const [updateCaseStatus, setUpdateCaseStatus] = useState(true);
  const [completeError, setCompleteError] = useState<string | null>(null);

  const isPending = verification.verification_status !== 'COMPLETED';

  const completeMutation = useMutation({
    mutationFn: () =>
      casesApi.completeVerification(caseId, verification.id, {
        outcome,
        analyst_notes: notes.trim() || undefined,
        update_case_status: updateCaseStatus,
      }),
    onSuccess: async () => {
      setCompleteError(null);
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['case-verifications', caseId],
        }),
        queryClient.invalidateQueries({ queryKey: ['case', caseId] }),
        queryClient.invalidateQueries({ queryKey: ['case-timeline', caseId] }),
      ]);
    },
    onError: (err) => setCompleteError(getErrorMessage(err)),
  });

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="info">
            {formatLabel(verification.verification_method)}
          </Badge>
          <Badge value={verification.verification_status}>
            {formatLabel(verification.verification_status)}
          </Badge>
          {verification.outcome && (
            <Badge value={verification.outcome}>
              {formatLabel(verification.outcome)}
            </Badge>
          )}
        </div>
        <div className="text-xs text-slate-500">
          Initiated: {formatTimestamp(verification.initiated_at)}
          {verification.completed_at &&
            ` · Completed: ${formatTimestamp(verification.completed_at)}`}
        </div>
      </div>

      {verification.analyst_notes && (
        <p className="mt-2 text-sm text-slate-700">
          {verification.analyst_notes}
        </p>
      )}

      {isPending && !isClosed && (
        <div className="mt-4 border-t border-slate-200 pt-3">
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-600">
            Complete Simulated Verification
          </h4>
          {completeError && (
            <div className="mb-2">
              <ErrorBanner
                message={completeError}
                onDismiss={() => setCompleteError(null)}
              />
            </div>
          )}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor={`outcome-${verification.id}`}
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Verification Outcome
              </label>
              <select
                id={`outcome-${verification.id}`}
                value={outcome}
                onChange={(e) =>
                  setOutcome(e.target.value as VerificationOutcome)
                }
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
              >
                {VERIFICATION_OUTCOMES.map((o) => (
                  <option key={o} value={o}>
                    {formatLabel(o)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label
                htmlFor={`notes-${verification.id}`}
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Completion Notes (optional)
              </label>
              <input
                id={`notes-${verification.id}`}
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Customer response summary..."
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
              />
            </div>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={updateCaseStatus}
                onChange={(e) => setUpdateCaseStatus(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-slate-900"
              />
              <span>Automatically update case status based on outcome</span>
            </label>
            <button
              type="button"
              disabled={completeMutation.isPending}
              onClick={() => completeMutation.mutate()}
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {completeMutation.isPending
                ? 'Completing...'
                : 'Complete Verification'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Tab 5: Activity Timeline                                                   */
/* -------------------------------------------------------------------------- */

function TimelineTab({ caseId }: { caseId: string }) {
  const timelineQuery = useQuery({
    queryKey: ['case-timeline', caseId],
    queryFn: () => casesApi.getTimeline(caseId, { limit: 100 }),
  });

  return (
    <Card title="Activity Timeline">
      {timelineQuery.isLoading ? (
        <LoadingState compact label="Loading case timeline..." />
      ) : timelineQuery.isError ? (
        <ErrorBanner
          message={getErrorMessage(timelineQuery.error)}
          onRetry={() => void timelineQuery.refetch()}
        />
      ) : (timelineQuery.data?.items.length ?? 0) === 0 ? (
        <EmptyState
          icon={<Clock className="h-5 w-5" />}
          title="No activity recorded"
          description="Case actions, status changes, and notes will appear here chronologically."
        />
      ) : (
        <ol className="relative space-y-4 border-l border-slate-200 pl-5">
          {timelineQuery.data?.items.map((entry) => {
            const hasDetails =
              entry.details && Object.keys(entry.details).length > 0;
            return (
              <li key={entry.id} className="relative">
                <span className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-slate-400" />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral">
                      {formatLabel(entry.activity_type)}
                    </Badge>
                    <span className="text-xs text-slate-500">
                      by{' '}
                      <span className="font-mono text-slate-700">
                        {entry.actor_id ?? 'System'}
                      </span>
                    </span>
                  </div>
                  <time className="text-xs text-slate-500">
                    {formatTimestamp(entry.created_at)}
                  </time>
                </div>
                <p className="mt-1 text-sm text-slate-800">
                  {entry.description}
                </p>
                {hasDetails && (
                  <pre className="mt-2 overflow-x-auto rounded bg-slate-50 p-2.5 font-mono text-xs text-slate-600">
                    {JSON.stringify(entry.details, null, 2)}
                  </pre>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}

export default CaseDetailPage;
