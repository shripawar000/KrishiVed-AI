import React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";

export function LoadingCard({ lines = 3 }) {
  return (
    <div className="card" style={{ display: "grid", gap: "0.75rem" }} aria-busy="true">
      <div className="skeleton-line" style={{ width: "38%", height: 24 }} />
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className="skeleton-line"
          style={{ width: `${Math.max(48, 88 - idx * 14)}%` }}
        />
      ))}
    </div>
  );
}

export function ErrorBanner({ title, message, onRetry, retryLabel = "Retry" }) {
  return (
    <div className="smart-alert error" role="alert">
      <AlertCircle size={20} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
      <div style={{ flex: 1 }}>
        {title && <strong style={{ display: "block", marginBlockEnd: "0.15rem" }}>{title}</strong>}
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" className="btn btn-outline" onClick={onRetry} style={{ minBlockSize: "34px" }}>
          <RefreshCw size={14} aria-hidden="true" />
          <span>{retryLabel}</span>
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="empty-state-box">
      {Icon && (
        <span
          style={{
            display: "grid",
            placeItems: "center",
            width: 48,
            height: 48,
            borderRadius: "14px",
            background: "var(--bg-sage)",
            color: "var(--forest-800)",
          }}
          aria-hidden="true"
        >
          <Icon size={24} />
        </span>
      )}
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}
