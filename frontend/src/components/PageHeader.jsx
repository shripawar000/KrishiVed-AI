import React from "react";

export default function PageHeader({ icon: Icon, title, subtitle, badges, actions }) {
  return (
    <section className="page-header-card">
      <div className="page-header-main">
        {Icon && (
          <span className="page-header-icon" aria-hidden="true">
            <Icon size={23} />
          </span>
        )}
        <div style={{ minInlineSize: 0 }}>
          {badges && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginBlockEnd: "0.45rem" }}>
              {badges}
            </div>
          )}
          <h1>{title}</h1>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
    </section>
  );
}
