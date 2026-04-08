import { useState } from "react";

const CONDITIONS = [
  { value: "", label: "Any Condition" },
  { value: "NEW", label: "New" },
  { value: "USED", label: "Used" },
  { value: "UNSPECIFIED", label: "Unspecified" },
];

export default function Filters({ filters, onChange }) {
  const [local, setLocal] = useState(filters);

  const apply = () => onChange(local);

  const update = (key, val) => setLocal((prev) => ({ ...prev, [key]: val }));

  return (
    <div className="filters">
      <div className="filter-group">
        <label className="filter-label">Condition</label>
        <select
          className="filter-select"
          value={local.condition}
          onChange={(e) => update("condition", e.target.value)}
        >
          {CONDITIONS.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
      </div>

      <div className="filter-group">
        <label className="filter-label">Price Range (USD)</label>
        <div className="price-range">
          <input
            className="filter-input"
            type="number"
            min="0"
            placeholder="Min"
            value={local.minPrice}
            onChange={(e) => update("minPrice", e.target.value)}
          />
          <span className="price-sep">–</span>
          <input
            className="filter-input"
            type="number"
            min="0"
            placeholder="Max"
            value={local.maxPrice}
            onChange={(e) => update("maxPrice", e.target.value)}
          />
        </div>
      </div>

      <button className="filter-apply-btn" onClick={apply}>
        Apply Filters
      </button>
    </div>
  );
}
