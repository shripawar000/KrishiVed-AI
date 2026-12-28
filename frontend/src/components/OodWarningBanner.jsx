import React from "react";
import { AlertTriangle } from "lucide-react";
import { useApp } from "../context/AppContext";
import { pickLang } from "../i18n";

function formatMetric(value, unit) {
  if (value === null || value === undefined) return "—";
  return unit ? `${value} ${unit}` : `${value}`;
}

export default function OodWarningBanner({ oodWarning, style }) {
  const { language, t } = useApp();

  if (!oodWarning || !oodWarning.is_ood) {
    return null;
  }

  const affected = oodWarning.affected_features || [];

  return (
    <div
      role="alert"
      className="ood-warning-banner"
      style={{
        background: "rgba(245, 158, 11, 0.11)",
        border: "1px solid rgba(245, 158, 11, 0.42)",
        borderRadius: "12px",
        padding: "0.9rem 1.05rem",
        marginBlockEnd: "0.95rem",
        color: "#fde68a",
        display: "grid",
        gap: "0.55rem",
        overflowWrap: "anywhere",
        ...style,
      }}
    >
      <div style={{ display: "flex", gap: "0.55rem", alignItems: "flex-start" }}>
        <AlertTriangle
          size={18}
          color="#fbbf24"
          style={{ flexShrink: 0, marginTop: "2px" }}
          aria-hidden="true"
        />
        <div style={{ display: "grid", gap: "0.2rem", minInlineSize: 0 }}>
          <strong style={{ fontSize: "0.88rem", color: "#fcd34d" }}>
            {t("ood.title")}
          </strong>
          <p style={{ margin: 0, fontSize: "0.82rem", lineHeight: 1.45, color: "#fef3c7" }}>
            {pickLang(oodWarning.warning_message, language) || t("ood.defaultMessage")}
          </p>
        </div>
      </div>

      {affected.length > 0 && (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gap: "0.4rem",
          }}
        >
          {affected.map((item) => (
            <li
              key={item.feature}
              style={{
                background: "rgba(18, 27, 36, 0.72)",
                border: "1px solid rgba(245, 158, 11, 0.3)",
                borderRadius: "8px",
                padding: "0.48rem 0.7rem",
                fontSize: "0.79rem",
                display: "flex",
                flexWrap: "wrap",
                gap: "0.35rem 0.75rem",
                alignItems: "center",
              }}
            >
              <strong style={{ color: "#fcd34d" }}>
                {pickLang(item.label, language)}
              </strong>
              <span className="tabular-nums" style={{ color: "#fde68a" }}>
                {t("ood.inputValueLabel")}: <strong>{formatMetric(item.input_value, item.unit)}</strong>
              </span>
              <span className="tabular-nums" style={{ color: "#c5d1dc" }}>
                {t("ood.trainingRangeLabel")}: {formatMetric(item.observed_min, item.unit)} – {formatMetric(item.observed_max, item.unit)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
