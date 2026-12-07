import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeftRight, CheckCircle2, Loader2, Play, X, XCircle } from 'lucide-react';
import { ApiError } from '../api/client';
import {
  detectionApi,
  transactionsApi,
  type TransactionListParams,
} from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Pagination,
} from '../components/ui';
import type { DetectionEvaluationResponse, TransactionOut } from '../types/api';

const PAGE_LIMIT = 20;
const TRANSACTION_STATUSES = ['', 'COMPLETED', 'PENDING', 'DECLINED', 'REVERSED', 'FLAGGED'];
const TRANSACTION_TYPES = ['', 'CARD_PAYMENT', 'WIRE_TRANSFER', 'ACH_TRANSFER', 'ATM_WITHDRAWAL', 'P2P_TRANSFER'];

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export function TransactionsPage() {
  const [searchParams] = useSearchParams();
  const initialCustomerId = searchParams.get('customer_id') ?? '';

  const [customerIdInput, setCustomerIdInput] = useState(initialCustomerId);
  const [appliedCustomerId, setAppliedCustomerId] = useState(initialCustomerId);
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [offset, setOffset] = useState(0);

  const [selectedTx, setSelectedTx] = useState<TransactionOut | null>(null);
  const [evaluationData, setEvaluationData] =
    useState<DetectionEvaluationResponse | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: [
      'transactions',
      {
        customerId: appliedCustomerId,
        status: statusFilter,
        type: typeFilter,
        offset,
      },
    ],
    queryFn: () => {
      const params: TransactionListParams & { transaction_type?: string } = {
        limit: PAGE_LIMIT,
        offset,
        customer_id: appliedCustomerId || undefined,
        transaction_status: statusFilter || undefined,
        transaction_type: typeFilter || undefined,
      };
      return transactionsApi.list(params);
    },
  });

  const evaluateMutation = useMutation({
    mutationFn: (tx: TransactionOut) => detectionApi.evaluateTransaction(tx.id),
    onMutate: (tx) => {
      setSelectedTx(tx);
      setEvaluationData(null);
      setEvalError(null);
    },
    onSuccess: (res) => {
      setEvaluationData(res);
    },
    onError: (err) => {
      setEvalError(
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Rule evaluation failed.',
      );
    },
  });

  const handleApplyFilters = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedCustomerId(customerIdInput.trim());
  };

  const handleResetFilters = () => {
    setCustomerIdInput('');
    setAppliedCustomerId('');
    setStatusFilter('');
    setTypeFilter('');
    setOffset(0);
  };

  const closeEvalModal = () => {
    setSelectedTx(null);
    setEvaluationData(null);
    setEvalError(null);
  };

  const listErrorMessage =
    error instanceof ApiError
      ? error.detail
      : error instanceof Error
        ? error.message
        : 'Failed to load transactions.';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Transactions</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Read-only transaction ledger with on-demand fraud rule evaluation
        </p>
      </div>

      <Card>
        <form
          onSubmit={handleApplyFilters}
          className="flex flex-wrap items-end gap-3"
        >
          <div className="min-w-[240px] flex-1">
            <label
              htmlFor="tx-customer-id"
              className="block text-xs font-medium text-slate-700"
            >
              Customer ID (UUID)
            </label>
            <input
              id="tx-customer-id"
              type="text"
              value={customerIdInput}
              onChange={(e) => setCustomerIdInput(e.target.value)}
              placeholder="Filter by customer UUID..."
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900 placeholder-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>

          <div className="w-44">
            <label
              htmlFor="tx-status-filter"
              className="block text-xs font-medium text-slate-700"
            >
              Status
            </label>
            <select
              id="tx-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setOffset(0);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="">All Statuses</option>
              {TRANSACTION_STATUSES.filter(Boolean).map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div className="w-48">
            <label
              htmlFor="tx-type-filter"
              className="block text-xs font-medium text-slate-700"
            >
              Type
            </label>
            <select
              id="tx-type-filter"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setOffset(0);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="">All Types</option>
              {TRANSACTION_TYPES.filter(Boolean).map((t) => (
                <option key={t} value={t}>
                  {t}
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
            {(appliedCustomerId || statusFilter || typeFilter) && (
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

      {isError && (
        <ErrorBanner message={listErrorMessage} onRetry={() => void refetch()} />
      )}

      <Card noPadding>
        {isLoading ? (
          <LoadingState label="Loading transactions..." />
        ) : !data || data.items.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No transactions found"
              description="Try adjusting your customer ID, status, or type filters."
              icon={<ArrowLeftRight className="h-5 w-5" />}
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Reference</th>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Amount</th>
                    <th className="px-4 py-3">Merchant</th>
                    <th className="px-4 py-3">Type / Channel</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Location</th>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3 text-right">Detection</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {data.items.map((tx) => (
                    <tr key={tx.id} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3 font-mono font-medium text-slate-900">
                        {tx.transaction_reference}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono">
                        <Link
                          to={`/customers/${tx.customer_id}`}
                          className="text-sky-700 hover:underline"
                          title={tx.customer_id}
                        >
                          {tx.customer_id.slice(0, 8)}&hellip;
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-900">
                        {tx.amount} {tx.currency}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                        {tx.merchant_name}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                        <div>{tx.transaction_type}</div>
                        <div className="text-[11px] text-slate-400">
                          {tx.transaction_channel}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge value={tx.transaction_status}>
                          {tx.transaction_status}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                        {tx.city}, {tx.country_code}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                        {formatTimestamp(tx.transaction_timestamp)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => evaluateMutation.mutate(tx)}
                          disabled={
                            evaluateMutation.isPending &&
                            selectedTx?.id === tx.id
                          }
                          className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                        >
                          <Play className="h-3 w-3" />
                          <span>Evaluate Rules</span>
                        </button>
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

      {/* Explainable Rule Evaluation Modal */}
      {selectedTx && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="tx-eval-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-lg border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2
                  id="tx-eval-modal-title"
                  className="text-base font-semibold text-slate-900"
                >
                  Rule Evaluation: {selectedTx.transaction_reference}
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {selectedTx.amount} {selectedTx.currency} at{' '}
                  {selectedTx.merchant_name} ({selectedTx.city},{' '}
                  {selectedTx.country_code})
                </p>
              </div>
              <button
                type="button"
                onClick={closeEvalModal}
                aria-label="Close evaluation modal"
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5">
              {evaluateMutation.isPending ? (
                <div className="flex flex-col items-center justify-center py-10 text-slate-500">
                  <Loader2 className="h-6 w-6 animate-spin text-slate-700" />
                  <p className="mt-2 text-sm">Evaluating transaction rules...</p>
                </div>
              ) : evalError ? (
                <ErrorBanner title="Evaluation Failed" message={evalError} />
              ) : evaluationData ? (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
                    <span>
                      Evaluated:{' '}
                      <strong className="text-slate-900">
                        {evaluationData.evaluated_count}
                      </strong>
                    </span>
                    <span>
                      Matched:{' '}
                      <strong className="text-slate-900">
                        {evaluationData.matched_count}
                      </strong>
                    </span>
                  </div>

                  {evaluationData.results.length === 0 ? (
                    <EmptyState title="No rules evaluated" />
                  ) : (
                    <div className="space-y-3">
                      {evaluationData.results.map((res) => (
                        <div
                          key={res.rule_code}
                          className={`rounded-lg border p-4 ${
                            res.matched
                              ? 'border-rose-200 bg-rose-50/40'
                              : 'border-slate-200 bg-white'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              {res.matched ? (
                                <CheckCircle2 className="h-4 w-4 text-rose-600" />
                              ) : (
                                <XCircle className="h-4 w-4 text-slate-400" />
                              )}
                              <span className="font-mono text-xs font-semibold text-slate-900">
                                {res.rule_code}
                              </span>
                              <span className="text-sm font-medium text-slate-800">
                                {res.rule_name}
                              </span>
                            </div>
                            <div className="flex items-center gap-2">
                              <Badge variant="neutral">{res.rule_category}</Badge>
                              <Badge variant={res.matched ? 'danger' : 'neutral'}>
                                {res.matched ? 'MATCHED' : 'NOT MATCHED'}
                              </Badge>
                            </div>
                          </div>

                          <p className="mt-2 text-xs text-slate-700">
                            {res.explanation}
                          </p>

                          {Object.keys(res.evidence).length > 0 && (
                            <details className="mt-2">
                              <summary className="cursor-pointer text-[11px] font-medium text-slate-500 hover:text-slate-800">
                                Evidence &amp; Evaluated Parameters
                              </summary>
                              <pre className="mt-1.5 overflow-x-auto rounded bg-slate-900 p-2.5 text-[11px] text-slate-100">
                                {JSON.stringify(
                                  {
                                    evidence: res.evidence,
                                    evaluated_parameters: res.evaluated_parameters,
                                  },
                                  null,
                                  2,
                                )}
                              </pre>
                            </details>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            <div className="flex justify-end border-t border-slate-200 px-5 py-3">
              <button
                type="button"
                onClick={closeEvalModal}
                className="rounded-md border border-slate-300 bg-white px-4 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
