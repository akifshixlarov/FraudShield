import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Search, Users } from 'lucide-react';
import { ApiError } from '../api/client';
import { customersApi } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Pagination,
} from '../components/ui';

const PAGE_LIMIT = 20;
const STATUS_OPTIONS = ['', 'ACTIVE', 'SUSPENDED', 'FROZEN', 'CLOSED'];

export function CustomersPage() {
  const [searchInput, setSearchInput] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [offset, setOffset] = useState(0);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['customers', { search: appliedSearch, status: statusFilter, offset }],
    queryFn: () =>
      customersApi.list({
        limit: PAGE_LIMIT,
        offset,
        search: appliedSearch || undefined,
        customer_status: statusFilter || undefined,
      }),
  });

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedSearch(searchInput.trim());
  };

  const handleResetFilters = () => {
    setSearchInput('');
    setAppliedSearch('');
    setStatusFilter('');
    setOffset(0);
  };

  const errorMessage =
    error instanceof ApiError
      ? error.detail
      : error instanceof Error
        ? error.message
        : 'Failed to load customers.';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Customers</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Read-only directory of monitored banking customers and risk profiles
          </p>
        </div>
      </div>

      <Card>
        <form
          onSubmit={handleSearchSubmit}
          className="flex flex-wrap items-end gap-3"
        >
          <div className="min-w-[220px] flex-1">
            <label
              htmlFor="customer-search"
              className="block text-xs font-medium text-slate-700"
            >
              Search
            </label>
            <div className="relative mt-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                id="customer-search"
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Reference, name, or email..."
                className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="w-48">
            <label
              htmlFor="customer-status-filter"
              className="block text-xs font-medium text-slate-700"
            >
              Status
            </label>
            <select
              id="customer-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setOffset(0);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="">All Statuses</option>
              {STATUS_OPTIONS.filter(Boolean).map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              Apply
            </button>
            {(appliedSearch || statusFilter) && (
              <button
                type="button"
                onClick={handleResetFilters}
                className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Reset
              </button>
            )}
          </div>
        </form>
      </Card>

      {isError && <ErrorBanner message={errorMessage} onRetry={() => void refetch()} />}

      <Card noPadding>
        {isLoading ? (
          <LoadingState label="Loading customers..." />
        ) : !data || data.items.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No customers found"
              description="Try adjusting your search query or status filter."
              icon={<Users className="h-5 w-5" />}
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Reference</th>
                    <th className="px-4 py-3">Full Name</th>
                    <th className="px-4 py-3">Email</th>
                    <th className="px-4 py-3">Phone</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {data.items.map((customer) => (
                    <tr key={customer.id} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-900">
                        <Link
                          to={`/customers/${customer.id}`}
                          className="text-sky-700 hover:underline"
                        >
                          {customer.customer_reference}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-medium text-slate-900">
                        {customer.first_name} {customer.last_name}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                        {customer.email}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600">
                        {customer.phone_number}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge value={customer.customer_status}>
                          {customer.customer_status}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <Link
                          to={`/customers/${customer.id}`}
                          className="text-xs font-medium text-sky-700 hover:text-sky-900 hover:underline"
                        >
                          Inspect &rarr;
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={data.total}
              limit={data.limit}
              offset={data.offset}
              onPageChange={setOffset}
            />
          </>
        )}
      </Card>
    </div>
  );
}
