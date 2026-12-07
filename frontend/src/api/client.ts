import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';

const SESSION_TOKEN_KEY = 'fraudshield_access_token';

let inMemoryToken: string | null = null;
let onAuthExpiredCallback: (() => void) | null = null;

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly originalError?: unknown;

  constructor(message: string, status = 0, originalError?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = message;
    this.originalError = originalError;
  }
}

export function getAccessToken(): string | null {
  if (inMemoryToken) {
    return inMemoryToken;
  }
  try {
    const stored = sessionStorage.getItem(SESSION_TOKEN_KEY);
    if (stored) {
      inMemoryToken = stored;
      return stored;
    }
  } catch {
    // Ignore sessionStorage access errors in restricted environments
  }
  return null;
}

export function setAccessToken(token: string | null): void {
  inMemoryToken = token;
  try {
    if (token) {
      sessionStorage.setItem(SESSION_TOKEN_KEY, token);
    } else {
      sessionStorage.removeItem(SESSION_TOKEN_KEY);
    }
  } catch {
    // Ignore sessionStorage access errors in restricted environments
  }
}

export function clearAccessToken(): void {
  setAccessToken(null);
}

export function setAuthExpiredHandler(handler: (() => void) | null): void {
  onAuthExpiredCallback = handler;
}

function extractErrorDetail(error: AxiosError): string {
  const data = error.response?.data as { detail?: unknown; message?: string } | undefined;

  if (data?.detail !== undefined) {
    if (typeof data.detail === 'string') {
      return data.detail;
    }
    if (Array.isArray(data.detail)) {
      const messages = data.detail
        .map((item) => {
          if (typeof item === 'string') return item;
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as { msg: unknown }).msg);
          }
          return null;
        })
        .filter((m): m is string => Boolean(m));
      if (messages.length > 0) {
        return messages.join('; ');
      }
    }
  }

  if (typeof data?.message === 'string' && data.message.trim().length > 0) {
    return data.message;
  }

  if (error.message) {
    return error.message;
  }

  return 'An unexpected API error occurred.';
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error),
);

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const status = error.response?.status ?? 0;

    if (status === 401) {
      clearAccessToken();
      if (onAuthExpiredCallback) {
        onAuthExpiredCallback();
      }
    }

    const detail = extractErrorDetail(error);
    return Promise.reject(new ApiError(detail, status, error));
  },
);
