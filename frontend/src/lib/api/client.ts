import axios from 'axios';

export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || '/api/v1').replace(/\/$/, '');

export class ApiIssue extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string, readonly retryAfter?: number, readonly requestId?: string) {
    super(message);
    this.name = 'ApiIssue';
  }
}

const messages: Record<number, string> = {
  400: 'Check the request and try again.',
  401: 'Your session has ended. Sign in to continue.',
  403: 'You do not have permission to do this in this workspace.',
  404: 'This item is unavailable. It may have been removed or you may no longer have access.',
  409: 'This item changed. Reload the latest version before continuing.',
  413: 'The file is too large. Select a smaller file and try again.',
  415: 'This file type is unsupported. Choose PNG, JPEG or WebP for images.',
  422: 'Check the fields and try again.',
  429: 'Too many requests. Wait briefly before trying again.',
  500: 'Something went wrong. Try again in a moment.',
  502: 'An external service could not complete the request. Try again shortly.',
  503: 'A service is temporarily unavailable. Try again in a moment.',
  504: 'The request timed out. Check its status before sending it again.',
};
const guidance: Record<string, string> = {
  DOCUMENT_CHANGED: 'This design was updated elsewhere. Reload the latest version or export your local changes.',
  INVALID_JOB_STATE: 'The job changed state. Refresh its details to see the available actions.',
  QUEUE_FULL: 'The queue is full. Wait for other jobs to finish and try again.',
  ASSET_NOT_FOUND: 'This asset is unavailable. If it was an export, regenerate it from the original design.',
  INVALID_CREDENTIALS: 'Email or password is incorrect.',
  JOB_QUEUE_UNAVAILABLE: 'The generation queue is unavailable. Your request was not queued.',
};

export const api = axios.create({ baseURL: API_BASE_URL, withCredentials: true, timeout: 20000 });
api.interceptors.request.use((config) => {
  if (config.method && !['get', 'head', 'options'].includes(config.method)) config.headers.set('X-CoD-Request', '1');
  return config;
});
api.interceptors.response.use(undefined, (error: unknown) => {
  if (!axios.isAxiosError(error) || axios.isCancel(error)) return Promise.reject(error);
  const status = error.response?.status;
  const details: { code?: string; message?: string; request_id?: string } | undefined = error.response?.data?.error;
  const path = error.config?.url ?? '';
  if (status === 401 && !path.startsWith('/auth/') && path !== '/users/me' && !path.startsWith('/reviews/') && typeof window !== 'undefined') {
    window.dispatchEvent(new Event('codai:session-expired'));
  }
  const seconds = Number(error.response?.headers?.['retry-after']);
  const timeout = error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT';
  const message = (details?.code && guidance[details.code]) ||
    (status && status < 500 ? details?.message : undefined) ||
    (status ? messages[status] : undefined) ||
    (timeout ? messages[504] : 'Could not reach CoD AI. Check the connection and try again.');
  return Promise.reject(new ApiIssue(
    status === 429 && seconds > 0 ? `${message} Try again in ${seconds} seconds.` : message,
    status ?? (timeout ? 504 : undefined), details?.code, seconds > 0 ? seconds : undefined, details?.request_id,
  ));
});

export const errorMessage = (error: unknown, fallback: string): string =>
  error instanceof Error ? error.message : fallback;
