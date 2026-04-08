import { useState, useCallback, useRef } from "react";

const BASE_URL = process.env.REACT_APP_API_BASE_URL || "/api";

export function useSearch() {
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState({
    condition: "",
    minPrice: "",
    maxPrice: "",
  });
  const [page, setPage] = useState(1);
  const [pagination, setPagination] = useState(null);
  const abortRef = useRef(null);

  const fetchResults = useCallback(
    async (q, pageNum = 1, currentFilters = filters) => {
      if (!q.trim()) return;

      // Cancel any in-flight request
      if (abortRef.current) abortRef.current.abort();
      abortRef.current = new AbortController();

      setLoading(true);
      setError(null);

      const params = new URLSearchParams({ q, page: pageNum, page_size: 20 });
      if (currentFilters.condition) params.set("condition", currentFilters.condition);
      if (currentFilters.minPrice) params.set("min_price", currentFilters.minPrice);
      if (currentFilters.maxPrice) params.set("max_price", currentFilters.maxPrice);

      try {
        const res = await fetch(`${BASE_URL}/search/?${params}`, {
          signal: abortRef.current.signal,
        });
        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.error || `Server error ${res.status}`);
        }

        setResults(data.items);
        setPagination({
          total: data.total,
          page: data.page,
          pageSize: data.page_size,
          hasMore: data.has_more,
        });
        setPage(pageNum);
      } catch (err) {
        if (err.name === "AbortError") return;
        setError(err.message || "Something went wrong. Please try again.");
        setResults(null);
      } finally {
        setLoading(false);
      }
    },
    [filters]
  );

  const search = useCallback(
    (q, newFilters) => {
      const effectiveFilters = newFilters ?? filters;
      setQuery(q);
      fetchResults(q, 1, effectiveFilters);
    },
    [filters, fetchResults]
  );

  const goToPage = useCallback(
    (pageNum) => fetchResults(query, pageNum),
    [query, fetchResults]
  );

  const updateFilters = useCallback(
    (newFilters) => {
      setFilters(newFilters);
      if (query) search(query, newFilters);
    },
    [query, search]
  );

  return {
    query,
    results,
    loading,
    error,
    pagination,
    page,
    filters,
    search,
    goToPage,
    updateFilters,
  };
}
