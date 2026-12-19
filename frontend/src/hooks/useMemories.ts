import { useCallback, useEffect, useRef, useState } from 'react';
import { errorText } from '../lib/errors';
import { getMemory, listMemories, searchMemories } from '../services/memories';
import type { Memory, MemoryCategoryFilter, MemorySort, MemoryStatusFilter } from '../types/memory';

/** Read-only memory browsing: an id-desc list, or one relevance search. */
export function useMemories() {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<MemoryStatusFilter>('active');
  const [sort, setSort] = useState<MemorySort>('relevance');
  const [category, setCategory] = useState<MemoryCategoryFilter>('all');
  const [appliedQueryState, setAppliedQueryState] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [truncated, setTruncated] = useState(false);
  const [total, setTotal] = useState(0);
  const nextCursor = useRef<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A reload from the start bumps this immediately, before React
  // re-renders, so a page already in flight cannot append onto the
  // new query or filter.
  const generation = useRef(0);
  const appliedQuery = useRef('');
  const listSort = useRef<MemorySort>('id_desc');
  const searchSort = useRef<MemorySort>('relevance');
  const reloading = useRef(false);
  const loadingMoreRef = useRef(false);

  const reload = useCallback(
    async (
      nextQuery: string,
      nextStatus: MemoryStatusFilter,
      nextSort: MemorySort = 'relevance',
      nextCategory: MemoryCategoryFilter = 'all',
      signal?: AbortSignal,
    ) => {
      const ticket = ++generation.current;
      const trimmed = nextQuery.trim();
      const previousQuery = appliedQuery.current;
      appliedQuery.current = trimmed;
      setAppliedQueryState(trimmed);
      reloading.current = true;
      loadingMoreRef.current = false;
      setStatus(nextStatus);
      const wasSearching = previousQuery !== '';
      const isSearching = trimmed !== '';
      let effectiveSort = nextSort;
      if (isSearching && !wasSearching) {
        effectiveSort = searchSort.current;
      } else if (!isSearching && wasSearching) {
        effectiveSort = listSort.current;
      }
      if (isSearching) searchSort.current = effectiveSort;
      else listSort.current = effectiveSort === 'relevance' ? 'id_desc' : effectiveSort;
      setSort(effectiveSort);
      setCategory(nextCategory);
      setMemories([]);
      setHasMore(false);
      setTruncated(false);
      nextCursor.current = null;
      setLoadingMore(false);
      setLoading(true);
      try {
        if (trimmed) {
          const result = await searchMemories({
            query: trimmed,
            status: nextStatus,
            category: nextCategory,
            sort: effectiveSort,
            signal,
          });
          if (signal?.aborted || ticket !== generation.current) return;
          setMemories(result.memories);
          setTruncated(result.truncated);
          setTotal(result.total);
          setHasMore(false);
        } else {
          const page = await listMemories({
            status: nextStatus,
            category: nextCategory,
            sort: effectiveSort === 'relevance' ? 'id_desc' : effectiveSort,
            signal,
          });
          if (signal?.aborted || ticket !== generation.current) return;
          setMemories(page.memories);
          setHasMore(page.has_more);
          nextCursor.current = page.next_cursor;
          setTotal(page.total);
        }
        setError(null);
      } catch (caught) {
        if (signal?.aborted || ticket !== generation.current) return;
        const text = errorText(caught);
        if (text) setError(text);
      } finally {
        if (!signal?.aborted && ticket === generation.current) {
          reloading.current = false;
          setLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    const abort = new AbortController();
    void reload('', 'active', 'relevance', 'all', abort.signal);
    return () => abort.abort();
  }, [reload]);

  const search = useCallback(
    (
      nextQuery: string,
      nextStatus: MemoryStatusFilter,
      nextSort: MemorySort = 'relevance',
      nextCategory: MemoryCategoryFilter = 'all',
    ) => reload(nextQuery, nextStatus, nextSort, nextCategory),
    [reload],
  );

  const loadMore = useCallback(async () => {
    if (
      reloading.current ||
      appliedQuery.current ||
      loadingMoreRef.current ||
      !hasMore ||
      loading
    ) {
      return;
    }
    const cursor = nextCursor.current;
    if (!cursor) return;
    const ticket = generation.current;
    const nextStatus = status;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    try {
      const page = await listMemories({
        status: nextStatus,
        category,
        sort: sort === 'relevance' ? 'id_desc' : sort,
        cursor,
      });
      if (ticket !== generation.current) return;
      setMemories((current) => {
        const known = new Set(current.map((row) => row.id));
        return [...current, ...page.memories.filter((row) => !known.has(row.id))];
      });
      setHasMore(page.has_more);
      nextCursor.current = page.next_cursor;
      setError(null);
    } catch (caught) {
      if (ticket !== generation.current) return;
      const text = errorText(caught);
      if (text) setError(text);
    } finally {
      if (ticket === generation.current) {
        loadingMoreRef.current = false;
        setLoadingMore(false);
      }
    }
  }, [category, hasMore, loading, sort, status]);

  return {
    memories,
    query,
    setQuery,
    status,
    sort,
    category,
    appliedQuery: appliedQueryState,
    loading,
    loadingMore,
    hasMore,
    truncated,
    total,
    error,
    search,
    loadMore,
    fetchMemory: getMemory,
  };
}
