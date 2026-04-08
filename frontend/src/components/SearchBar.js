import { useState, useEffect, useRef, useCallback } from "react";

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

export default function SearchBar({ onSearch, loading }) {
  const [value, setValue] = useState("");
  const debouncedSearch = useRef(debounce(onSearch, 600)).current;

  const handleChange = (e) => {
    const v = e.target.value;
    setValue(v);
    if (v.trim().length > 1) debouncedSearch(v);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (value.trim()) onSearch(value);
  };

  return (
    <form className="search-form" onSubmit={handleSubmit}>
      <div className="search-input-wrap">
        <svg className="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="11" cy="11" r="8" />
          <path d="M21 21l-4.35-4.35" />
        </svg>
        <input
          className="search-input"
          type="text"
          value={value}
          onChange={handleChange}
          placeholder="Search eBay listings…"
          autoFocus
          aria-label="Search products"
        />
        {value && (
          <button
            type="button"
            className="search-clear"
            onClick={() => setValue("")}
            aria-label="Clear search"
          >
            ×
          </button>
        )}
      </div>
      <button className="search-btn" type="submit" disabled={loading || !value.trim()}>
        {loading ? (
          <span className="spinner" aria-label="Loading" />
        ) : (
          "Search"
        )}
      </button>
    </form>
  );
}
