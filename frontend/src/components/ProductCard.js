import { useState } from "react";

const CONDITION_COLORS = {
  New: "#22c55e",
  Used: "#f59e0b",
  "Not Specified": "#94a3b8",
};

function PriceTag({ price }) {
  const symbol = price.currency === "USD" ? "$" : price.currency + " ";
  return (
    <span className="price-tag">
      <span className="price-symbol">{symbol}</span>
      {parseFloat(price.value).toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}
    </span>
  );
}

export default function ProductCard({ item }) {
  const [imgError, setImgError] = useState(false);
  const conditionColor = CONDITION_COLORS[item.condition] || "#94a3b8";

  return (
    <a
      className="product-card"
      href={item.item_url}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`View ${item.title} on eBay`}
    >
      <div className="card-image-wrap">
        {item.image_url && !imgError ? (
          <img
            className="card-image"
            src={item.image_url}
            alt={item.title}
            loading="lazy"
            onError={() => setImgError(true)}
          />
        ) : (
          <div className="card-image-placeholder">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <path d="M21 15l-5-5L5 21" />
            </svg>
          </div>
        )}
        <span
          className="condition-badge"
          style={{ backgroundColor: conditionColor }}
        >
          {item.condition}
        </span>
      </div>

      <div className="card-body">
        <h3 className="card-title">{item.title}</h3>

        <div className="card-footer">
          <PriceTag price={item.price} />
          {item.seller_name && (
            <span className="seller-name">by {item.seller_name}</span>
          )}
        </div>

        <span className="view-listing">
          View on eBay →
        </span>
      </div>
    </a>
  );
}
