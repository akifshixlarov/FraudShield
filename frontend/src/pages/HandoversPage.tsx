import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardList, Clock, Info, Plus, X } from 'lucide-react';
import { ApiError } from '../api/client';
import { alertsApi, casesApi, handoversApi } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Pagination,
} from '../components/ui';
import type { HandoverCreateRequest, HandoverOut } from '../types/api';

const PAGE_LIMIT = 10;

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return 'An unexpected error occurred.';
}

function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function toLocalDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

export function HandoversPage() {
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [selectedHandover, setSelectedHandover] = useState<HandoverOut | null>(null);

  // Form state
  const now = new Date();
  const eightHoursAgo = new Date(now.getTime() - 8 * 60 * 60 * 1000);
  const [shiftStart, setShiftStart] = useState(() => toLocalDateTimeInput(eightHoursAgo));
  const [shiftEnd, setShiftEnd] = useState(() => toLocalDateTimeInput(now));
  const [incomingAnalystId, setIncomingAnalystId] = useState('');
  const [summary, setSummary] = useState('');
  const [criticalIncidentsSummary, setCriticalIncidentsSummary] = useState('');
  const [outstandingActions, setOutstandingActions] = useState('');
  const [selectedAlertIds, setSelectedAlertIds] = useState<string[]>([]);
  const [selectedCaseIds, setSelectedCaseIds] = useState<string[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const handoversQuery = useQuery({
    queryKey: ['handovers', { limit: PAGE_LIMIT, offset }],
    queryFn: () => handoversApi.list({ limit: PAGE_LIMIT, offset }),
  });

  const activeAlertsQuery = useQuery({
    queryKey: ['alerts', 'handover-picker'],
    queryFn: () => alertsApi.list({ limit: 50 }),
  });

  const activeCasesQuery = useQuery({
    queryKey: ['cases', 'handover-picker'],
    queryFn: () => casesApi.list({ limit: 50 }),
  });

  const createMutation = useMutation({
    mutationFn: (payload: HandoverCreateRequest) => handoversApi.create(payload),
    onSuccess: (created) => {
      setFormError(null);
      setSuccessMessage(`Shift handover ${created.handover_reference} recorded.`);
      setSummary('');
      setCriticalIncidentsSummary('');
      setOutstandingActions('');
      setIncomingAnalystId('');
      setSelectedAlertIds([]);
      setSelectedCaseIds([]);
      setSelectedHandover(created);
      setOffset(0);
      void queryClient.invalidateQueries({ queryKey: ['handovers'] });
    },
    onError: (err) => {
      setSuccessMessage(null);
      setFormError(getErrorMessage(err));
    },
  });

  const toggleAlertId = (id: string) => {
    setSelectedAlertIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const toggleCaseId = (id: string) => {
    setSelectedCaseIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSuccessMessage(null);

    const trimmedSummary = summary.trim();
    if (trimmedSummary.length < 5) {
      setFormError('Shift summary must be at least 5 characters long.');
      return;
    }

    const startIso = new Date(shiftStart).toISOString();
    const endIso = new Date(shiftEnd).toISOString();
    if (new Date(endIso) <= new Date(startIso)) {
      setFormError('Shift end time must be after shift start time.');
      return;
    }

    const payload: HandoverCreateRequest = {
      shift_start: startIso,
      shift_end: endIso,
      summary: trimmedSummary,
      critical_incidents_summary: criticalIncidentsSummary.trim() || null,
      outstanding_actions: outstandingActions.trim() || null,
      incoming_analyst_id: incomingAnalystId.trim() || null,
      alert_ids: selectedAlertIds,
      case_ids: selectedCaseIds,
      important_note_ids: [],
    };

    createMutation.mutate(payload);
  };

  const handovers = handoversQuery.data?.items ?? [];
  const totalHandovers = handoversQuery.data?.total ?? 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Shift Handovers</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Document shift continuity, critical incidents, and outstanding actions for incoming SOC
          analysts.
        </p>
      </div>

      {/* Immutable Audit Notice */}
      <div className="flex items-start gap-2.5 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
        <p>
          <strong>Immutable Handover Record:</strong> Submitting a shift handover preserves an
          audit-ready historical snapshot and <strong>does not alter</strong> the status or
          assignment of any linked alerts or cases.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Create Shift Handover Form */}
        <Card
          title="Create Shift Handover"
          subtitle="Record outgoing shift summary and link relevant alerts or cases"
          className="xl:col-span-5"
        >
          <form onSubmit={handleSubmit} className="space-y-4">
            {formError && (
              <ErrorBanner
                title="Validation / Submission Error"
                message={formError}
                onDismiss={() => setFormError(null)}
              />
            )}

            {successMessage && (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
                {successMessage}
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="handover-shift-start"
                  className="block text-xs font-medium text-slate-700"
                >
                  Shift Start *
                </label>
                <input
                  id="handover-shift-start"
                  type="datetime-local"
                  required
                  value={shiftStart}
                  onChange={(e) => setShiftStart(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                />
              </div>
              <div>
                <label
                  htmlFor="handover-shift-end"
                  className="block text-xs font-medium text-slate-700"
                >
                  Shift End *
                </label>
                <input
                  id="handover-shift-end"
                  type="datetime-local"
                  required
                  value={shiftEnd}
                  onChange={(e) => setShiftEnd(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="handover-incoming-analyst"
                className="block text-xs font-medium text-slate-700"
              >
                Incoming Analyst ID (optional UUID)
              </label>
              <input
                id="handover-incoming-analyst"
                type="text"
                placeholder="e.g. 550e8400-e29b-41d4-a716-446655440000"
                value={incomingAnalystId}
                onChange={(e) => setIncomingAnalystId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="handover-summary"
                className="block text-xs font-medium text-slate-700"
              >
                Shift Summary * (min 5 characters)
              </label>
              <textarea
                id="handover-summary"
                required
                rows={3}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Overall shift activity, alert volume, and key observations..."
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="handover-critical"
                className="block text-xs font-medium text-slate-700"
              >
                Critical Incidents Summary (optional)
              </label>
              <textarea
                id="handover-critical"
                rows={2}
                value={criticalIncidentsSummary}
                onChange={(e) => setCriticalIncidentsSummary(e.target.value)}
                placeholder="High-severity fraud rings or ATO escalations..."
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="handover-actions"
                className="block text-xs font-medium text-slate-700"
              >
                Outstanding Actions (optional)
              </label>
              <textarea
                id="handover-actions"
                rows={2}
                value={outstandingActions}
                onChange={(e) => setOutstandingActions(e.target.value)}
                placeholder="Follow-up verifications, pending escalations..."
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
              />
            </div>

            {/* Active Alerts Multi-Select */}
            <div>
              <span className="block text-xs font-medium text-slate-700">
                Link Alerts ({selectedAlertIds.length} selected)
              </span>
              <div className="mt-1 max-h-32 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-2 text-xs">
                {activeAlertsQuery.isLoading ? (
                  <p className="text-slate-500">Loading alerts...</p>
                ) : (activeAlertsQuery.data?.items ?? []).length === 0 ? (
                  <p className="text-slate-500">No alerts available.</p>
                ) : (
                  <div className="space-y-1">
                    {(activeAlertsQuery.data?.items ?? []).map((alert) => (
                      <label
                        key={alert.id}
                        className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 hover:bg-white"
                      >
                        <input
                          type="checkbox"
                          checked={selectedAlertIds.includes(alert.id)}
                          onChange={() => toggleAlertId(alert.id)}
                          className="rounded border-slate-300"
                        />
                        <Badge value={alert.priority}>{alert.priority}</Badge>
                        <span className="truncate text-slate-800">{alert.title}</span>
                      </label>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Active Cases Multi-Select */}
            <div>
              <span className="block text-xs font-medium text-slate-700">
                Link Cases ({selectedCaseIds.length} selected)
              </span>
              <div className="mt-1 max-h-32 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-2 text-xs">
                {activeCasesQuery.isLoading ? (
                  <p className="text-slate-500">Loading cases...</p>
                ) : (activeCasesQuery.data?.items ?? []).length === 0 ? (
                  <p className="text-slate-500">No cases available.</p>
                ) : (
                  <div className="space-y-1">
                    {(activeCasesQuery.data?.items ?? []).map((c) => (
                      <label
                        key={c.id}
                        className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 hover:bg-white"
                      >
                        <input
                          type="checkbox"
                          checked={selectedCaseIds.includes(c.id)}
                          onChange={() => toggleCaseId(c.id)}
                          className="rounded border-slate-300"
                        />
                        <span className="font-mono text-slate-600">{c.case_reference}</span>
                        <span className="truncate text-slate-800">{c.title}</span>
                      </label>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <button
              type="submit"
              disabled={createMutation.isPending}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              {createMutation.isPending ? 'Submitting Handover...' : 'Submit Shift Handover'}
            </button>
          </form>
        </Card>

        {/* Historical Shift Handovers & Detail Panel */}
        <div className="space-y-6 xl:col-span-7">
          <Card
            title="Historical Shift Handovers"
            subtitle="Select a handover record to inspect full details"
            noPadding
          >
            {handoversQuery.error && (
              <div className="p-4">
                <ErrorBanner
                  title="Handovers Error"
                  message={getErrorMessage(handoversQuery.error)}
                  onRetry={() => void handoversQuery.refetch()}
                />
              </div>
            )}

            {handoversQuery.isLoading ? (
              <LoadingState label="Loading shift handovers..." />
            ) : handovers.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  title="No shift handovers recorded"
                  description="Create the first shift handover using the form on the left."
                  icon={<ClipboardList className="h-5 w-5" />}
                />
              </div>
            ) : (
              <>
                <div className="divide-y divide-slate-200">
                  {handovers.map((item) => {
                    const isSelected = selectedHandover?.id === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setSelectedHandover(item)}
                        className={`flex w-full flex-col gap-1.5 px-5 py-3.5 text-left transition-colors hover:bg-slate-50 ${
                          isSelected ? 'bg-slate-100/80' : 'bg-white'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-semibold text-slate-900">
                              {item.handover_reference}
                            </span>
                            <Badge variant="info">
                              {item.alert_ids.length} Alerts / {item.case_ids.length} Cases
                            </Badge>
                          </div>
                          <span className="flex items-center gap-1 text-xs text-slate-500">
                            <Clock className="h-3 w-3" />
                            {formatDateTime(item.created_at)}
                          </span>
                        </div>
                        <p className="line-clamp-2 text-sm text-slate-700">{item.summary}</p>
                        <p className="text-xs text-slate-500">
                          Shift: {formatDateTime(item.shift_start)} &rarr;{' '}
                          {formatDateTime(item.shift_end)}
                        </p>
                      </button>
                    );
                  })}
                </div>
                <Pagination
                  total={totalHandovers}
                  limit={PAGE_LIMIT}
                  offset={offset}
                  onPageChange={setOffset}
                />
              </>
            )}
          </Card>

          {/* Detail Panel */}
          {selectedHandover && (
            <Card
              title={`Handover Detail: ${selectedHandover.handover_reference}`}
              subtitle={`Recorded ${formatDateTime(selectedHandover.created_at)}`}
              actions={
                <button
                  type="button"
                  onClick={() => setSelectedHandover(null)}
                  aria-label="Close handover detail"
                  className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-4 w-4" />
                </button>
              }
            >
              <div className="space-y-4 text-sm">
                <div className="grid grid-cols-1 gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 sm:grid-cols-2">
                  <div>
                    <p className="text-xs font-medium text-slate-500">Shift Window</p>
                    <p className="mt-0.5 text-xs text-slate-900">
                      {formatDateTime(selectedHandover.shift_start)} &ndash;{' '}
                      {formatDateTime(selectedHandover.shift_end)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs font-medium text-slate-500">Outgoing / Incoming</p>
                    <p className="mt-0.5 font-mono text-xs text-slate-700">
                      Out: {selectedHandover.outgoing_analyst_id}
                    </p>
                    <p className="font-mono text-xs text-slate-700">
                      In: {selectedHandover.incoming_analyst_id ?? 'Unassigned'}
                    </p>
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Shift Summary
                  </h3>
                  <p className="mt-1 whitespace-pre-wrap text-slate-800">
                    {selectedHandover.summary}
                  </p>
                </div>

                {selectedHandover.critical_incidents_summary && (
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-rose-700">
                      Critical Incidents Summary
                    </h3>
                    <p className="mt-1 whitespace-pre-wrap text-slate-800">
                      {selectedHandover.critical_incidents_summary}
                    </p>
                  </div>
                )}

                {selectedHandover.outstanding_actions && (
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
                      Outstanding Actions
                    </h3>
                    <p className="mt-1 whitespace-pre-wrap text-slate-800">
                      {selectedHandover.outstanding_actions}
                    </p>
                  </div>
                )}

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Linked Alert IDs ({selectedHandover.alert_ids.length})
                    </h3>
                    {selectedHandover.alert_ids.length > 0 ? (
                      <ul className="mt-1 space-y-1 font-mono text-xs text-slate-700">
                        {selectedHandover.alert_ids.map((id) => (
                          <li key={id} className="truncate rounded bg-slate-100 px-2 py-1">
                            {id}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs text-slate-500">None linked</p>
                    )}
                  </div>
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Linked Case IDs ({selectedHandover.case_ids.length})
                    </h3>
                    {selectedHandover.case_ids.length > 0 ? (
                      <ul className="mt-1 space-y-1 font-mono text-xs text-slate-700">
                        {selectedHandover.case_ids.map((id) => (
                          <li key={id} className="truncate rounded bg-slate-100 px-2 py-1">
                            {id}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-xs text-slate-500">None linked</p>
                    )}
                  </div>
                </div>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export default HandoversPage;
