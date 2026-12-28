import React from "react";
import { getTermDesc, getTermLabel } from "../i18n/terminology";

/**
 * Displays bilingual agricultural terminology (regional + English technical term)
 * with an optional simple regional explanation underneath.
 */
export default function TermLabel({ termKey, lang = "en", showDesc = false, fallbackLabel = null }) {
  const label = getTermLabel(termKey, lang);
  const desc = showDesc ? getTermDesc(termKey, lang) : "";
  const text = label === termKey && fallbackLabel ? fallbackLabel : label;

  if (!showDesc || !desc) {
    return <span>{text}</span>;
  }

  return (
    <span style={{ display: "inline-grid", gap: "0.1rem" }}>
      <span>{text}</span>
      <span style={{ fontSize: "0.73rem", fontWeight: 400, color: "var(--slate-600)", lineHeight: 1.35 }}>
        {desc}
      </span>
    </span>
  );
}
