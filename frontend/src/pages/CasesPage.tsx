import React, { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { FolderKanban, RotateCcw, Search } from 'lucide-react';
import { casesApi, type CaseListParams } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Pagination,
} from '../components/ui';
import type { CasePriority, CaseStatus } from '../types/api';

const PAGE_LIMIT = 20;

const CASE_STATUSES: CaseStatus[] = [
  'OPEN',
  'IN_PROGRESS',
  'PENDING_CUSTOMER',
  'ESCALATED',
  'RESOLVED',
  'CLOSED',
];

const CASE_PRIORITIES: CasePriority[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function formatTimestamp(iso: string): string {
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

function shortId(id: string | null): string {
  if (!id) return 'Unassigned';
  return id.length > 12 ? `${id.slice(0, 8)}...` : id;
}

export function CasesPage() {
  const [searchParams] = useSearchParams();
  const initialCustomerId = searchParams.get('customer_id') ?? '';

  const [searchInput, setSearchInput] = useState<string>(initialCustomerId);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [priorityFilter, setPriorityFilter] = useState<string>('');
  const [offset, setOffset] = useState<number>(0);

  const trimmedSearch = searchInput.trim();
  const isUuidSearch = UUID_REGEX.test(trimmedSearch);

  const queryParams = useMemo<CaseListParams & { search?: string }>(() => {
    const params: CaseListParams & { search?: string } = {
      limit: PAGE_LIMIT,
      offset,
    };
    if (statusFilter) params.status = statusFilter;
    if (priorityFilter) params.priority = priorityFilter;
    if (isUuidSearch) {
      params.customer_id = trimmedSearch;
    } else if (trimmedSearch) {
      params.search = trimmedSearch;
    }
    return params;
  }, [statusFilter, priorityFilter, isUuidSearch, trimmedSearch, offset]);

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['cases', queryParams],
    queryFn: () => casesApi.list(queryParams),
  });

  const filteredItems = useMemo(() => {
    const items = data?.items ?? [];
    if (!trimmedSearch || isUuidSearch) {
      return items;
    }
    const needle = trimmedSearch.toLowerCase();
    return items.filter(
      (c) =>
        c.case_reference.toLowerCase().includes(needle) ||
        c.customer_id.toLowerCase().includes(needle) ||
        c.title.toLowerCase().includes(needle),
    );
  }, [data?.items, trimmedSearch, isUuidSearch]);

  const handleReset = () => {
    setSearchInput('');
    setStatusFilter('');
    setPriorityFilter('');
    setOffset(0);
  };

  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSearchInput(e.target.value);
    setOffset(0);
  };

  const handleStatusChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    setStatusFilter(e.target.value);
    setOffset(0);
  };

  const handlePriorityChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    setPriorityFilter(e.target.value);
    setOffset(0);
  };

  const hasActiveFilters = Boolean(trimmedSearch || statusFilter || priorityFilter);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Investigation Cases
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage fraud investigation cases, analyst assignments, evidence, and
            resolutions.
          </p>
        </div>
      </div>

      <Card>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-2">
            <label
              htmlFor="cases-search"
              className="mb-1 block text-xs font-medium text-slate-600"
            >
              Search (Case Reference, Title, or Customer UUID)
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="cases-search"
                type="text"
                value={searchInput}
                onChange={handleSearchChange}
                placeholder="e.g. CASE-2026-0001 or customer UUID..."
                className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="cases-status"
              className="mb-1 block text-xs font-medium text-slate-600"
            >
              Status
            </label>
            <select
              id="cases-status"
              value={statusFilter}
              onChange={handleStatusChange}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
            >
              <option value="">All Statuses</option>
              {CASE_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status.replace(/_/g, ' ')}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label
                htmlFor="cases-priority"
                className="mb-1 block text-xs font-medium text-slate-600"
              >
                Priority
              </label>
              <select
                id="cases-priority"
                value={priorityFilter}
                onChange={handlePriorityChange}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
              >
                <option value="">All Priorities</option>
                {CASE_PRIORITIES.map((priority) => (
                  <option key={priority} value={priority}>
                    {priority}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={handleReset}
              disabled={!hasActiveFilters}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          </div>
        </div>
      </Card>

      {isError && (
        <ErrorBanner
          title="Failed to load cases"
          message={
            error instanceof Error
              ? error.message
              : 'An unexpected error occurred while fetching cases.'
          }
          onRetry={() => void refetch()}
        />
      )}

      <Card noPadding>
        {isLoading ? (
          <LoadingState label="Loading investigation cases..." />
        ) : filteredItems.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="No cases found"
              description={
                hasActiveFilters
                  ? 'No investigation cases match your current filter criteria.'
                  : 'There are no investigation cases yet. Cases can be created from alerts.'
              }
              action={
                hasActiveFilters ? (
                  <button
                    type="button"
                    onClick={handleReset}
                    className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Clear filters
                  </button>
                ) : undefined
              }
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Case Reference</th>
                    <th className="px-4 py-3">Title</th>
                    <th className="px-4 py-3">Customer ID</th>
                    <th className="px-4 py-3">Assigned Analyst</th>
                    <th className="px-4 py-3">Priority</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {filteredItems.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium">
                        <Link
                          to={`/cases/${c.id}`}
                          className="text-sky-700 hover:text-sky-900 hover:underline"
                        >
                          {c.case_reference}
                        </Link>
                      </td>
                      <td className="max-w-xs truncate px-4 py-3 font-medium text-slate-900">
                        <Link
                          to={`/cases/${c.id}`}
                          className="hover:text-sky-700 hover:underline"
                        >
                          {c.title}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600">
                        <Link
                          to={`/customers/${c.customer_id}`}
                          className="text-slate-700 hover:text-sky-700 hover:underline"
                          title={c.customer_id}
                        >
                          {shortId(c.customer_id)}
                        </Link>
                      </td>
                      <td
                        className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600"
                        title={c.assigned_analyst_id ?? 'Unassigned'}
                      >
                        {c.assigned_analyst_id ? (
                          shortId(c.assigned_analyst_id)
                        ) : (
                          <span className="font-sans italic text-slate-400">
                            Unassigned
                          </span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge value={c.priority}>{c.priority}</Badge>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge value={c.status}>
                          {c.status.replace(/_/g, ' ')}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                        {formatTimestamp(c.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                        {formatTimestamp(c.updated_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <Pagination
              total={data?.total ?? 0}
              limit={data?.limit ?? PAGE_LIMIT}
              offset={data?.offset ?? offset}
              onPageChange={setOffset}
            />
          </>
        )}
      </Card>
    </div>
  );
}

export default CasesPage;
