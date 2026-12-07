import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  CheckCircle2,
  KeyRound,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Sliders,
  Trash2,
  User as UserIcon,
} from 'lucide-react';
import { ApiError } from '../api/client';
import { healthApi, riskApi } from '../api/endpoints';
import {
  Badge,
  Card,
  ErrorBanner,
  LoadingState,
} from '../components/ui';
import { useAuth } from '../features/auth/AuthContext';
import type { RiskScoringConfigData } from '../types/api';

interface OverrideEntry {
  ruleCode: string;
  weight: string;
}

interface RiskConfigFormState {
  low_max: string;
  medium_max: string;
  high_max: string;
  category_cap: string;
  diminishing_factor: string;
  cross_category_bonus: string;
  correlation_bonus_per_pattern: string;
  correlation_bonus_cap: string;
  overrides: OverrideEntry[];
}

function toFormState(config: RiskScoringConfigData): RiskConfigFormState {
  return {
    low_max: String(config.low_max),
    medium_max: String(config.medium_max),
    high_max: String(config.high_max),
    category_cap: String(config.category_cap),
    diminishing_factor: String(config.diminishing_factor),
    cross_category_bonus: String(config.cross_category_bonus),
    correlation_bonus_per_pattern: String(config.correlation_bonus_per_pattern),
    correlation_bonus_cap: String(config.correlation_bonus_cap),
    overrides: Object.entries(config.rule_weight_overrides ?? {}).map(
      ([ruleCode, weight]) => ({
        ruleCode,
        weight: String(weight),
      }),
    ),
  };
}

function validateAndParseForm(
  form: RiskConfigFormState,
): { payload: RiskScoringConfigData; errors: string[] } {
  const errors: string[] = [];

  const parseIntField = (raw: string, label: string): number => {
    const trimmed = raw.trim();
    if (!trimmed || !/^-?\d+$/.test(trimmed)) {
      errors.push(`${label} must be a whole number.`);
      return NaN;
    }
    return Number.parseInt(trimmed, 10);
  };

  const lowMax = parseIntField(form.low_max, 'LOW max threshold');
  const mediumMax = parseIntField(form.medium_max, 'MEDIUM max threshold');
  const highMax = parseIntField(form.high_max, 'HIGH max threshold');
  const categoryCap = parseIntField(form.category_cap, 'Category cap');
  const crossCategoryBonus = parseIntField(
    form.cross_category_bonus,
    'Cross-category bonus',
  );
  const corrBonusPerPattern = parseIntField(
    form.correlation_bonus_per_pattern,
    'Correlation bonus per pattern',
  );
  const corrBonusCap = parseIntField(
    form.correlation_bonus_cap,
    'Correlation bonus cap',
  );

  const diminishingFactor = Number.parseFloat(form.diminishing_factor.trim());
  if (Number.isNaN(diminishingFactor)) {
    errors.push('Diminishing factor must be a valid decimal number.');
  } else if (!(diminishingFactor > 0 && diminishingFactor <= 1)) {
    errors.push('Diminishing factor must be greater than 0 and at most 1.0.');
  }

  if (
    !Number.isNaN(lowMax) &&
    !Number.isNaN(mediumMax) &&
    !Number.isNaN(highMax) &&
    !(0 <= lowMax && lowMax < mediumMax && mediumMax < highMax && highMax < 100)
  ) {
    errors.push(
      'Thresholds must satisfy 0 <= LOW max < MEDIUM max < HIGH max < 100.',
    );
  }

  if (!Number.isNaN(categoryCap) && !(categoryCap >= 1 && categoryCap <= 100)) {
    errors.push('Category cap must be between 1 and 100.');
  }

  if (!Number.isNaN(crossCategoryBonus) && crossCategoryBonus < 0) {
    errors.push('Cross-category bonus must be >= 0.');
  }

  if (!Number.isNaN(corrBonusPerPattern) && corrBonusPerPattern < 0) {
    errors.push('Correlation bonus per pattern must be >= 0.');
  }

  if (!Number.isNaN(corrBonusCap) && corrBonusCap < 0) {
    errors.push('Correlation bonus cap must be >= 0.');
  }

  const ruleWeightOverrides: Record<string, number> = {};
  const seenCodes = new Set<string>();

  form.overrides.forEach((entry, index) => {
    const code = entry.ruleCode.trim();
    if (!code) {
      errors.push(`Rule override #${index + 1} requires a rule code.`);
      return;
    }
    if (seenCodes.has(code)) {
      errors.push(`Duplicate rule code '${code}' in rule weight overrides.`);
      return;
    }
    seenCodes.add(code);

    const trimmedWeight = entry.weight.trim();
    if (!trimmedWeight || !/^-?\d+$/.test(trimmedWeight)) {
      errors.push(`Weight for rule '${code}' must be a whole number.`);
      return;
    }
    const weight = Number.parseInt(trimmedWeight, 10);
    if (weight < 0 || weight > 100) {
      errors.push(`Weight for rule '${code}' must be between 0 and 100.`);
      return;
    }
    ruleWeightOverrides[code] = weight;
  });

  return {
    payload: {
      low_max: lowMax,
      medium_max: mediumMax,
      high_max: highMax,
      category_cap: categoryCap,
      diminishing_factor: diminishingFactor,
      cross_category_bonus: crossCategoryBonus,
      correlation_bonus_per_pattern: corrBonusPerPattern,
      correlation_bonus_cap: corrBonusCap,
      rule_weight_overrides: ruleWeightOverrides,
    },
    errors,
  };
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.detail;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return 'An unexpected error occurred.';
}

function formatDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString();
}

export function SettingsPage() {
  const { user, isAdmin } = useAuth();
  const queryClient = useQueryClient();

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: () => healthApi.check(),
  });

  const riskConfigQuery = useQuery({
    queryKey: ['risk', 'config'],
    queryFn: () => riskApi.getConfig(),
    enabled: isAdmin,
  });

  const [formState, setFormState] = useState<RiskConfigFormState | null>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (riskConfigQuery.data) {
      setFormState(toFormState(riskConfigQuery.data));
      setValidationErrors([]);
    }
  }, [riskConfigQuery.data]);

  const updateConfigMutation = useMutation({
    mutationFn: (payload: RiskScoringConfigData) => riskApi.updateConfig(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(['risk', 'config'], updated);
      setFormState(toFormState(updated));
      setValidationErrors([]);
      setSaveSuccess('Risk scoring configuration saved.');
    },
    onError: () => {
      setSaveSuccess(null);
    },
  });

  const handleFieldChange = (
    field: keyof Omit<RiskConfigFormState, 'overrides'>,
    value: string,
  ) => {
    setSaveSuccess(null);
    setFormState((prev) => (prev ? { ...prev, [field]: value } : prev));
  };

  const handleOverrideChange = (
    index: number,
    key: keyof OverrideEntry,
    value: string,
  ) => {
    setSaveSuccess(null);
    setFormState((prev) => {
      if (!prev) return prev;
      const nextOverrides = prev.overrides.map((item, idx) =>
        idx === index ? { ...item, [key]: value } : item,
      );
      return { ...prev, overrides: nextOverrides };
    });
  };

  const handleAddOverride = () => {
    setSaveSuccess(null);
    setFormState((prev) =>
      prev
        ? {
            ...prev,
            overrides: [...prev.overrides, { ruleCode: '', weight: '25' }],
          }
        : prev,
    );
  };

  const handleRemoveOverride = (index: number) => {
    setSaveSuccess(null);
    setFormState((prev) =>
      prev
        ? {
            ...prev,
            overrides: prev.overrides.filter((_, idx) => idx !== index),
          }
        : prev,
    );
  };

  const handleResetForm = () => {
    if (riskConfigQuery.data) {
      setFormState(toFormState(riskConfigQuery.data));
      setValidationErrors([]);
      setSaveSuccess(null);
      updateConfigMutation.reset();
    }
  };

  const handleSubmitConfig = (event: React.FormEvent) => {
    event.preventDefault();
    if (!formState) return;

    setSaveSuccess(null);
    const { payload, errors } = validateAndParseForm(formState);
    if (errors.length > 0) {
      setValidationErrors(errors);
      return;
    }

    setValidationErrors([]);
    updateConfigMutation.mutate(payload);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Settings &amp; System Status
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Account profile, API health diagnostics, session security, and risk scoring configuration.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Authenticated User Profile */}
        <Card
          title="Authenticated Profile"
          subtitle="Current operator identity and role permissions"
          actions={<UserIcon className="h-4 w-4 text-slate-400" />}
        >
          {user ? (
            <dl className="grid grid-cols-1 gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Username
                </dt>
                <dd className="mt-1 font-medium text-slate-900">{user.username}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Email
                </dt>
                <dd className="mt-1 text-slate-900">{user.email}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Role
                </dt>
                <dd className="mt-1">
                  <Badge value={user.role}>{user.role}</Badge>
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Account Status
                </dt>
                <dd className="mt-1">
                  <Badge value={user.is_active ? 'ACTIVE' : 'INACTIVE'}>
                    {user.is_active ? 'ACTIVE' : 'INACTIVE'}
                  </Badge>
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Created At
                </dt>
                <dd className="mt-1 text-xs text-slate-600">
                  {formatDate(user.created_at)}
                </dd>
              </div>

              {user.analyst_profile && (
                <div className="mt-2 border-t border-slate-200 pt-4 sm:col-span-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Analyst Profile
                  </h3>
                  <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <dt className="text-xs text-slate-500">Display Name</dt>
                      <dd className="mt-0.5 font-medium text-slate-900">
                        {user.analyst_profile.display_name}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Employee Code</dt>
                      <dd className="mt-0.5 font-mono text-xs text-slate-900">
                        {user.analyst_profile.employee_code}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Department</dt>
                      <dd className="mt-0.5 text-slate-900">
                        {user.analyst_profile.department}
                      </dd>
                    </div>
                  </div>
                </div>
              )}
            </dl>
          ) : (
            <p className="text-sm text-slate-500">No active user session loaded.</p>
          )}
        </Card>

        {/* API Health Check */}
        <Card
          title="API Health Check"
          subtitle="Live connectivity to FraudShield backend and database"
          actions={
            <button
              type="button"
              onClick={() => void healthQuery.refetch()}
              disabled={healthQuery.isFetching}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${healthQuery.isFetching ? 'animate-spin' : ''}`}
              />
              Check
            </button>
          }
        >
          {healthQuery.isLoading && (
            <LoadingState compact label="Checking API health..." />
          )}

          {healthQuery.isError && (
            <ErrorBanner
              title="Health check failed"
              message={getErrorMessage(healthQuery.error)}
              onRetry={() => void healthQuery.refetch()}
            />
          )}

          {healthQuery.data && (
            <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
              <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-slate-500">
                  <Activity className="h-3.5 w-3.5" />
                  API Status
                </dt>
                <dd className="mt-2">
                  <Badge
                    variant={
                      healthQuery.data.status.toLowerCase() === 'ok' ||
                      healthQuery.data.status.toLowerCase() === 'healthy'
                        ? 'success'
                        : 'warning'
                    }
                  >
                    {healthQuery.data.status.toUpperCase()}
                  </Badge>
                </dd>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  Database
                </dt>
                <dd className="mt-2">
                  <Badge
                    variant={
                      healthQuery.data.database.toLowerCase() === 'connected' ||
                      healthQuery.data.database.toLowerCase() === 'ok' ||
                      healthQuery.data.database.toLowerCase() === 'healthy'
                        ? 'success'
                        : 'danger'
                    }
                  >
                    {healthQuery.data.database.toUpperCase()}
                  </Badge>
                </dd>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  API Version
                </dt>
                <dd className="mt-2 font-mono text-sm font-semibold text-slate-900">
                  {healthQuery.data.api_version}
                </dd>
              </div>
            </dl>
          )}
        </Card>
      </div>

      {/* Security & Session Lifecycle */}
      <Card
        title="Security &amp; Session Lifecycle"
        subtitle="Token storage, request authentication, and stateless logout behavior"
        actions={<KeyRound className="h-4 w-4 text-slate-400" />}
      >
        <div className="grid grid-cols-1 gap-4 text-xs text-slate-600 md:grid-cols-3">
          <div className="rounded-md border border-slate-200 bg-slate-50/60 p-3.5">
            <p className="font-semibold text-slate-900">
              In-Memory + sessionStorage Token
            </p>
            <p className="mt-1 leading-relaxed">
              Bearer JWTs are cached in memory and mirrored to{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                sessionStorage
              </code>{' '}
              so tab refreshes stay authenticated without persisting credentials in{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                localStorage
              </code>{' '}
              across browser restarts.
            </p>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50/60 p-3.5">
            <p className="font-semibold text-slate-900">
              Automatic 401 Expiry Handling
            </p>
            <p className="mt-1 leading-relaxed">
              Every API call injects the{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                Authorization: Bearer
              </code>{' '}
              header. Any{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                401 Unauthorized
              </code>{' '}
              response immediately clears the token and redirects to{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                /login
              </code>
              .
            </p>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50/60 p-3.5">
            <p className="font-semibold text-slate-900">Stateless Logout Strategy</p>
            <p className="mt-1 leading-relaxed">
              Signing out invokes{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                POST /api/v1/auth/logout
              </code>{' '}
              and unconditionally purges in-memory and{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] text-slate-800">
                sessionStorage
              </code>{' '}
              tokens on the client.
            </p>
          </div>
        </div>
      </Card>

      {/* Admin Risk Scoring Configuration */}
      {isAdmin ? (
        <Card
          title="Risk Scoring Configuration"
          subtitle="Admin-only thresholds, diminishing factor, correlation bonuses, and rule weight overrides"
          actions={<Sliders className="h-4 w-4 text-slate-400" />}
        >
          {riskConfigQuery.isLoading && (
            <LoadingState compact label="Loading risk scoring configuration..." />
          )}

          {riskConfigQuery.isError && (
            <ErrorBanner
              title="Failed to load risk configuration"
              message={getErrorMessage(riskConfigQuery.error)}
              onRetry={() => void riskConfigQuery.refetch()}
            />
          )}

          {formState && (
            <form onSubmit={handleSubmitConfig} className="space-y-6">
              {validationErrors.length > 0 && (
                <ErrorBanner
                  title="Validation error"
                  message={validationErrors.join(' ')}
                  onDismiss={() => setValidationErrors([])}
                />
              )}

              {updateConfigMutation.isError && (
                <ErrorBanner
                  title="Failed to save risk configuration"
                  message={getErrorMessage(updateConfigMutation.error)}
                  onDismiss={() => updateConfigMutation.reset()}
                />
              )}

              {saveSuccess && (
                <div
                  role="status"
                  className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                  <span>{saveSuccess}</span>
                </div>
              )}

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Risk Level Thresholds (0–99)
                </h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Scores above HIGH max are classified as CRITICAL. Must satisfy 0 &le; LOW &lt; MEDIUM &lt; HIGH &lt; 100.
                </p>
                <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <label className="block text-xs font-medium text-slate-700">
                    LOW Max
                    <input
                      type="number"
                      min={0}
                      max={97}
                      value={formState.low_max}
                      onChange={(e) => handleFieldChange('low_max', e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    MEDIUM Max
                    <input
                      type="number"
                      min={1}
                      max={98}
                      value={formState.medium_max}
                      onChange={(e) => handleFieldChange('medium_max', e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    HIGH Max
                    <input
                      type="number"
                      min={2}
                      max={99}
                      value={formState.high_max}
                      onChange={(e) => handleFieldChange('high_max', e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                </div>
              </div>

              <div className="border-t border-slate-200 pt-5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Aggregation &amp; Bonus Weights
                </h3>
                <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  <label className="block text-xs font-medium text-slate-700">
                    Category Cap (1–100)
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={formState.category_cap}
                      onChange={(e) => handleFieldChange('category_cap', e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    Diminishing Factor (0–1)
                    <input
                      type="number"
                      step="0.05"
                      min={0.01}
                      max={1}
                      value={formState.diminishing_factor}
                      onChange={(e) =>
                        handleFieldChange('diminishing_factor', e.target.value)
                      }
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    Cross-Category Bonus
                    <input
                      type="number"
                      min={0}
                      value={formState.cross_category_bonus}
                      onChange={(e) =>
                        handleFieldChange('cross_category_bonus', e.target.value)
                      }
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    Correlation Bonus / Pattern
                    <input
                      type="number"
                      min={0}
                      value={formState.correlation_bonus_per_pattern}
                      onChange={(e) =>
                        handleFieldChange(
                          'correlation_bonus_per_pattern',
                          e.target.value,
                        )
                      }
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs font-medium text-slate-700">
                    Correlation Bonus Cap
                    <input
                      type="number"
                      min={0}
                      value={formState.correlation_bonus_cap}
                      onChange={(e) =>
                        handleFieldChange('correlation_bonus_cap', e.target.value)
                      }
                      className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
                    />
                  </label>
                </div>
              </div>

              <div className="border-t border-slate-200 pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                      Rule Weight Overrides
                    </h3>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Override default rule risk weights (0–100) by rule code.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleAddOverride}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Override
                  </button>
                </div>

                {formState.overrides.length === 0 ? (
                  <p className="mt-3 text-xs italic text-slate-500">
                    No rule weight overrides configured; all rules use their default risk scores.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {formState.overrides.map((entry, index) => (
                      <div
                        key={index}
                        className="flex flex-wrap items-center gap-3 sm:flex-nowrap"
                      >
                        <input
                          type="text"
                          placeholder="RULE_CODE (e.g. TXN_HIGH_AMOUNT)"
                          aria-label={`Override ${index + 1} rule code`}
                          value={entry.ruleCode}
                          onChange={(e) =>
                            handleOverrideChange(index, 'ruleCode', e.target.value)
                          }
                          className="min-w-0 flex-1 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
                        />
                        <input
                          type="number"
                          min={0}
                          max={100}
                          aria-label={`Override ${index + 1} weight`}
                          value={entry.weight}
                          onChange={(e) =>
                            handleOverrideChange(index, 'weight', e.target.value)
                          }
                          className="w-28 rounded-md border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => handleRemoveOverride(index)}
                          aria-label={`Remove override ${index + 1}`}
                          className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-slate-200 pt-4">
                <button
                  type="button"
                  onClick={handleResetForm}
                  disabled={updateConfigMutation.isPending}
                  className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  Reset
                </button>
                <button
                  type="submit"
                  disabled={updateConfigMutation.isPending}
                  className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  {updateConfigMutation.isPending ? 'Saving...' : 'Save Configuration'}
                </button>
              </div>
            </form>
          )}
        </Card>
      ) : (
        <Card
          title="Risk Scoring Configuration"
          subtitle="Restricted to administrators"
          actions={<ShieldCheck className="h-4 w-4 text-slate-400" />}
        >
          <p className="text-xs text-slate-500">
            Your current role (<span className="font-semibold">{user?.role ?? 'ANALYST'}</span>) has read-only operational access. Contact an administrator to adjust risk thresholds or rule weight overrides.
          </p>
        </Card>
      )}
    </div>
  );
}

export default SettingsPage;
