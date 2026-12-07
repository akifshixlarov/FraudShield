import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2, Pencil, Sliders, X } from 'lucide-react';
import { ApiError } from '../api/client';
import { fraudRulesApi } from '../api/endpoints';
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Pagination,
} from '../components/ui';
import type { FraudRuleOut, FraudRuleUpdate } from '../types/api';

const PAGE_LIMIT = 50;

export function FraudRulesPage() {
  const queryClient = useQueryClient();
  const [categoryFilter, setCategoryFilter] = useState('');
  const [enabledFilter, setEnabledFilter] = useState<string>('');
  const [offset, setOffset] = useState(0);

  const [editingRule, setEditingRule] = useState<FraudRuleOut | null>(null);
  const [ruleName, setRuleName] = useState('');
  const [description, setDescription] = useState('');
  const [defaultRiskScore, setDefaultRiskScore] = useState<number>(0);
  const [isEnabled, setIsEnabled] = useState(true);
  const [parametersJson, setParametersJson] = useState('{}');
  const [formError, setFormError] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: [
      'fraud-rules',
      { category: categoryFilter, enabled: enabledFilter, offset },
    ],
    queryFn: () =>
      fraudRulesApi.list({
        limit: PAGE_LIMIT,
        offset,
        rule_category: categoryFilter || undefined,
        is_enabled:
          enabledFilter === ''
            ? undefined
            : enabledFilter === 'true',
      }),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      ruleId,
      payload,
    }: {
      ruleId: string;
      payload: FraudRuleUpdate;
    }) => fraudRulesApi.update(ruleId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['fraud-rules'] });
      setEditingRule(null);
      setFormError(null);
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        const prefix = err.status === 422 ? 'Validation Error (422): ' : '';
        setFormError(`${prefix}${err.detail}`);
      } else if (err instanceof Error) {
        setFormError(err.message);
      } else {
        setFormError('Failed to update fraud rule.');
      }
    },
  });

  const openEditModal = (rule: FraudRuleOut) => {
    setEditingRule(rule);
    setRuleName(rule.rule_name);
    setDescription(rule.description);
    setDefaultRiskScore(rule.default_risk_score);
    setIsEnabled(rule.is_enabled);
    setParametersJson(JSON.stringify(rule.parameters ?? {}, null, 2));
    setFormError(null);
  };

  const closeEditModal = () => {
    setEditingRule(null);
    setFormError(null);
  };

  const handleSaveRule = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingRule) return;
    setFormError(null);

    if (!ruleName.trim()) {
      setFormError('Rule name is required.');
      return;
    }

    if (Number.isNaN(defaultRiskScore) || defaultRiskScore < 0 || defaultRiskScore > 100) {
      setFormError('Default risk score must be a number between 0 and 100.');
      return;
    }

    let parsedParams: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(parametersJson);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setFormError('Parameters must be a valid JSON object.');
        return;
      }
      parsedParams = parsed as Record<string, unknown>;
    } catch {
      setFormError('Parameters contains invalid JSON syntax.');
      return;
    }

    updateMutation.mutate({
      ruleId: editingRule.id,
      payload: {
        rule_name: ruleName.trim(),
        description: description.trim(),
        default_risk_score: defaultRiskScore,
        is_enabled: isEnabled,
        parameters: parsedParams,
      },
    });
  };

  const listErrorMessage =
    error instanceof ApiError
      ? error.detail
      : error instanceof Error
        ? error.message
        : 'Failed to load fraud rules.';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">
          Fraud Detection Rules
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Administrator configuration for rule thresholds, risk weights, and activation
        </p>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-52">
            <label
              htmlFor="rule-category-filter"
              className="block text-xs font-medium text-slate-700"
            >
              Category
            </label>
            <select
              id="rule-category-filter"
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setOffset(0);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="">All Categories</option>
              <option value="TRANSACTION">TRANSACTION</option>
              <option value="ACCOUNT_TAKEOVER">ACCOUNT_TAKEOVER</option>
            </select>
          </div>

          <div className="w-44">
            <label
              htmlFor="rule-enabled-filter"
              className="block text-xs font-medium text-slate-700"
            >
              State
            </label>
            <select
              id="rule-enabled-filter"
              value={enabledFilter}
              onChange={(e) => {
                setEnabledFilter(e.target.value);
                setOffset(0);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="">All States</option>
              <option value="true">Enabled</option>
              <option value="false">Disabled</option>
            </select>
          </div>
        </div>
      </Card>

      {isError && (
        <ErrorBanner message={listErrorMessage} onRetry={() => void refetch()} />
      )}

      <Card noPadding>
        {isLoading ? (
          <LoadingState label="Loading fraud rules..." />
        ) : !data || data.items.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No fraud rules found"
              icon={<Sliders className="h-5 w-5" />}
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Rule Code</th>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Risk Score</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Parameters</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {data.items.map((rule) => (
                    <tr key={rule.id} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3 font-mono font-semibold text-slate-900">
                        {rule.rule_code}
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {rule.rule_name}
                        </div>
                        <div className="mt-0.5 max-w-xs truncate text-[11px] text-slate-500">
                          {rule.description}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge variant="neutral">{rule.rule_category}</Badge>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-900">
                        {rule.default_risk_score}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <Badge value={rule.is_enabled ? 'ENABLED' : 'DISABLED'}>
                          {rule.is_enabled ? 'ENABLED' : 'DISABLED'}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                        <div className="max-w-xs truncate">
                          {JSON.stringify(rule.parameters)}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => openEditModal(rule)}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Pencil className="h-3 w-3" />
                          <span>Edit</span>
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

      {/* Edit Fraud Rule Modal */}
      {editingRule && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-rule-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <div className="flex max-h-[90vh] w-full max-w-xl flex-col rounded-lg border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2
                  id="edit-rule-modal-title"
                  className="text-base font-semibold text-slate-900"
                >
                  Edit Rule: {editingRule.rule_code}
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Category: {editingRule.rule_category}
                </p>
              </div>
              <button
                type="button"
                onClick={closeEditModal}
                aria-label="Close edit rule modal"
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form
              onSubmit={handleSaveRule}
              className="flex flex-1 flex-col overflow-y-auto p-5"
            >
              {formError && (
                <div className="mb-4">
                  <ErrorBanner
                    title="Update Failed"
                    message={formError}
                    onDismiss={() => setFormError(null)}
                  />
                </div>
              )}

              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5">
                  <div>
                    <span className="text-sm font-medium text-slate-900">
                      Rule Enabled
                    </span>
                    <p className="text-xs text-slate-500">
                      Toggle whether this rule participates in detection runs
                    </p>
                  </div>
                  <input
                    id="edit-rule-enabled"
                    type="checkbox"
                    checked={isEnabled}
                    onChange={(e) => setIsEnabled(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
                  />
                </div>

                <div>
                  <label
                    htmlFor="edit-rule-name"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Rule Name
                  </label>
                  <input
                    id="edit-rule-name"
                    type="text"
                    required
                    value={ruleName}
                    onChange={(e) => setRuleName(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
                  />
                </div>

                <div>
                  <label
                    htmlFor="edit-rule-description"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Description
                  </label>
                  <textarea
                    id="edit-rule-description"
                    rows={2}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
                  />
                </div>

                <div>
                  <label
                    htmlFor="edit-rule-score"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Default Risk Score (0–100)
                  </label>
                  <input
                    id="edit-rule-score"
                    type="number"
                    min={0}
                    max={100}
                    required
                    value={defaultRiskScore}
                    onChange={(e) => setDefaultRiskScore(Number(e.target.value))}
                    className="mt-1 w-40 rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
                  />
                </div>

                <div>
                  <label
                    htmlFor="edit-rule-parameters"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Parameters (JSON)
                  </label>
                  <textarea
                    id="edit-rule-parameters"
                    rows={6}
                    value={parametersJson}
                    onChange={(e) => setParametersJson(e.target.value)}
                    spellCheck={false}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-xs text-slate-900 focus:border-slate-900 focus:bg-white focus:outline-none focus:ring-1 focus:ring-slate-900"
                  />
                </div>
              </div>

              <div className="mt-6 flex justify-end gap-2.5 border-t border-slate-200 pt-4">
                <button
                  type="button"
                  onClick={closeEditModal}
                  disabled={updateMutation.isPending}
                  className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updateMutation.isPending}
                  className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:bg-slate-500"
                >
                  {updateMutation.isPending && (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  )}
                  <span>Save Changes</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
