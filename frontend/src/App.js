import { useState } from "react";
import SearchBar from "./components/SearchBar";
import Filters from "./components/Filters";
import ProductCard from "./components/ProductCard";
import Pagination from "./components/Pagination";
import { useSearch } from "./hooks/useSearch";
import "./App.css";

function SkeletonCard() {
  return (
    <div className="skeleton-card">
      <div className="skeleton-img" />
      <div className="skeleton-body">
        <div className="skeleton-line wide" />
        <div className="skeleton-line medium" />
        <div className="skeleton-line narrow" />
      </div>
    </div>
  );
}

function EmptyState({ query }) {
  return (
    <div className="empty-state">
      <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="1.5">
        <circle cx="28" cy="28" r="20" />
        <path d="M44 44l12 12" strokeLinecap="round" />
        <path d="M20 28h16M28 20v16" />
      </svg>
      <h2>No results for "{query}"</h2>
      <p>Try a different keyword, or adjust your filters.</p>
    </div>
  );
}

function ErrorState({ message }) {
  return (
    <div className="error-state">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
        <circle cx="12" cy="12" r="10" />
        <path d="M12 8v4M12 16h.01" strokeLinecap="round" />
      </svg>
      <h2>Something went wrong</h2>
      <p>{message}</p>
    </div>
  );
}

function HeroState() {
  return (
    <div className="hero-state">
      <div className="hero-icon">
        <svg viewBox="0 0 80 80" fill="none">
          <circle cx="40" cy="40" r="36" stroke="url(#g1)" strokeWidth="1.5" />
          <circle cx="34" cy="34" r="14" stroke="url(#g1)" strokeWidth="2" />
          <path d="M44 44l14 14" stroke="url(#g1)" strokeWidth="2.5" strokeLinecap="round" />
          <defs>
            <linearGradient id="g1" x1="10" y1="10" x2="70" y2="70" gradientUnits="userSpaceOnUse">
              <stop stopColor="#e55a2b" />
              <stop offset="1" stopColor="#f5a623" />
            </linearGradient>
          </defs>
        </svg>
      </div>
      <h2>Find anything on eBay</h2>
      <p>Search millions of listings — electronics, collectibles, fashion, and more.</p>
      <div className="hero-suggestions">
        {["Vintage camera", "Mechanical keyboard", "Lego set", "Air Jordan"].map((s) => (
          <span key={s} className="suggestion-chip">
            {s}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  const {
    query, results, loading, error, pagination, page,
    filters, search, goToPage, updateFilters,
  } = useSearch();

  const [showFilters, setShowFilters] = useState(false);

  const hasResults = results && results.length > 0;
  const isEmpty = results && results.length === 0 && !loading;
  const isIdle = results === null && !loading && !error;

  return (
    <div className="app">
      <header className="app-header">
        <div className="header-inner">
          <div className="logo">
            <span className="logo-mark">e</span>
            <span className="logo-text">BaySearch</span>
          </div>
          <div className="header-search">
            <SearchBar onSearch={search} loading={loading} />
          </div>
          <button
            className={`filter-toggle ${showFilters ? "active" : ""}`}
            onClick={() => setShowFilters((v) => !v)}
            aria-expanded={showFilters}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M3 6h18M7 12h10M11 18h2" strokeLinecap="round" />
            </svg>
            Filters
          </button>
        </div>

        {showFilters && (
          <div className="filters-drawer">
            <Filters filters={filters} onChange={updateFilters} />
          </div>
        )}
      </header>

      <main className="app-main">
        {isIdle && <HeroState />}

        {loading && (
          <div className="results-grid">
            {Array.from({ length: 12 }).map((_, i) => (
              <SkeletonCard key={i} />
            ))}
          </div>
        )}

        {error && !loading && <ErrorState message={error} />}

        {isEmpty && !loading && <EmptyState query={query} />}

        {hasResults && !loading && (
          <>
            <div className="results-header">
              <p className="results-count">
                Showing <strong>{results.length}</strong> of{" "}
                <strong>{pagination.total.toLocaleString()}</strong> results for{" "}
                <em>"{query}"</em>
              </p>
            </div>
            <div className="results-grid">
              {results.map((item) => (
                <ProductCard key={item.item_id} item={item} />
              ))}
            </div>
            <Pagination
              pagination={pagination}
              currentPage={page}
              onPageChange={goToPage}
            />
          </>
        )}
      </main>

      <footer className="app-footer">
        <p>Powered by the <a href="https://developer.ebay.com" target="_blank" rel="noopener noreferrer">eBay Browse API</a></p>
      </footer>
    </div>
  );
}
