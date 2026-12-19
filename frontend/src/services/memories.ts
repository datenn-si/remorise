import type {
  Memory,
  MemoryPage,
  MemorySearchResult,
  MemoryCategoryFilter,
  MemorySort,
  MemoryStatusFilter,
} from '../types/memory';
import { request } from './api';

const LIST_LIMIT = 50;
// The search engine used to clamp every caller at 50. This passes the
// API's own maximum through, so a search can return that many.
const SEARCH_LIMIT = 100;

/** Memories are read-only from the client (writes happen in the front stage only). */
export function listMemories(
  options: {
    status?: MemoryStatusFilter;
    category?: MemoryCategoryFilter;
    beforeId?: number;
    cursor?: string;
    sort?: MemorySort;
    limit?: number;
    signal?: AbortSignal;
  } = {},
): Promise<MemoryPage> {
  const params = new URLSearchParams();
  params.set('status', options.status ?? 'active');
  if (options.category) params.set('category', options.category);
  params.set('limit', String(options.limit ?? LIST_LIMIT));
  if (options.sort) params.set('sort', options.sort);
  if (options.cursor) params.set('cursor', options.cursor);
  else if (options.beforeId != null) params.set('before_id', String(options.beforeId));
  return request<MemoryPage>(`/api/memories?${params.toString()}`, { signal: options.signal });
}

export function searchMemories(options: {
  query: string;
  status?: MemoryStatusFilter;
  category?: MemoryCategoryFilter;
  sort?: MemorySort;
  limit?: number;
  signal?: AbortSignal;
}): Promise<MemorySearchResult> {
  const params = new URLSearchParams();
  params.set('query', options.query);
  params.set('status', options.status ?? 'active');
  if (options.category) params.set('category', options.category);
  params.set('limit', String(options.limit ?? SEARCH_LIMIT));
  if (options.sort) params.set('sort', options.sort);
  return request<MemorySearchResult>(`/api/memories/search?${params.toString()}`, {
    signal: options.signal,
  });
}

export function getMemory(id: number, signal?: AbortSignal): Promise<Memory> {
  return request<Memory>(`/api/memories/${id}`, { signal });
}
