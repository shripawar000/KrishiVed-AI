import React from "react";
import { AlertTriangle, Home, RotateCw } from "lucide-react";
import { useApp } from "../context/AppContext";

/**
 * Minimal React Error Boundary wrapping application routes.
 * Displays a clean localized recovery UI without exposing stack traces or internal details.
 */
class ErrorBoundaryInner extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch() {
    // Intentionally suppress stack traces/sensitive details from the UI.
  }

  handleReload = () => {
    window.location.reload();
  };

  handleGoHome = () => {
    this.setState({ hasError: false });
    window.location.assign("/");
  };

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const t = this.props.t;
    const title = t ? t("errorBoundary.title") : "Something went wrong while displaying this page.";
    const message = t
      ? t("errorBoundary.message")
      : "Please reload the page or return to the Dashboard. Your saved account data is safe.";
    const reloadLabel = t ? t("errorBoundary.reloadBtn") : "Reload Page";
    const homeLabel = t ? t("errorBoundary.homeBtn") : "Go to Dashboard";

    return (
      <div className="main-container" style={{ paddingBlock: "2rem" }}>
        <section
          role="alert"
          className="card"
          style={{
            maxWidth: "560px",
            marginInline: "auto",
            display: "grid",
            gap: "0.9rem",
            borderColor: "rgba(245, 158, 11, 0.42)",
            background: "rgba(245, 158, 11, 0.10)",
          }}
        >
          <div style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
            <AlertTriangle size={22} color="#fbbf24" style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            <div style={{ display: "grid", gap: "0.3rem" }}>
              <h1 style={{ margin: 0, fontSize: "1.12rem", color: "#fcd34d" }}>{title}</h1>
              <p style={{ margin: 0, fontSize: "0.88rem", color: "#fef3c7", lineHeight: 1.5 }}>{message}</p>
            </div>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem" }}>
            <button type="button" className="btn btn-primary" onClick={this.handleReload}>
              <RotateCw size={15} aria-hidden="true" />
              <span>{reloadLabel}</span>
            </button>
            <button type="button" className="btn btn-outline" onClick={this.handleGoHome}>
              <Home size={15} aria-hidden="true" />
              <span>{homeLabel}</span>
            </button>
          </div>
        </section>
      </div>
    );
  }
}

export default function ErrorBoundary({ children }) {
  const { t } = useApp();
  return <ErrorBoundaryInner t={t}>{children}</ErrorBoundaryInner>;
}
