import React, { useEffect } from "react";
import { AlertTriangle, X } from "lucide-react";

export default function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = true,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") onCancel?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onCancel?.();
      }}
    >
      <div
        className="modal-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
      >
        <div className="modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
            <AlertTriangle size={20} color={destructive ? "#f87171" : "#fbbf24"} aria-hidden="true" />
            <h2 id="confirm-dialog-title" style={{ margin: 0, fontSize: "1.05rem" }}>
              {title}
            </h2>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            aria-label={cancelLabel}
            onClick={onCancel}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <p style={{ margin: "0 0 1.2rem", fontSize: "0.9rem", color: "var(--slate-700)" }}>
          {message}
        </p>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.55rem", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-outline" onClick={onCancel}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={destructive ? "btn btn-danger" : "btn btn-primary"}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
