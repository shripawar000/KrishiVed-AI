import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppProvider } from "./context/AppContext";
import AppShell from "./components/AppShell";
import ErrorBoundary from "./components/ErrorBoundary";
import { LoadingCard } from "./components/StatusState";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const CropAnalysisPage = lazy(() => import("./pages/CropAnalysisPage"));
const CropAdvisoryPage = lazy(() => import("./pages/CropAdvisoryPage"));
const WeatherPage = lazy(() => import("./pages/WeatherPage"));
const MarketPricesPage = lazy(() => import("./pages/MarketPricesPage"));
const SchemesPage = lazy(() => import("./pages/SchemesPage"));
const LoansPage = lazy(() => import("./pages/LoansPage"));
const MyFarmsPage = lazy(() => import("./pages/MyFarmsPage"));
const SavedReportsPage = lazy(() => import("./pages/SavedReportsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));

function RouteFallback() {
  return (
    <div className="main-container">
      <LoadingCard lines={4} />
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <AppShell>
          <ErrorBoundary>
            <Suspense fallback={<RouteFallback />}>
              <Routes>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/advisory/:cropKey" element={<CropAdvisoryPage />} />
                <Route path="/analysis" element={<CropAnalysisPage />} />
                <Route path="/weather" element={<WeatherPage />} />
                <Route path="/market" element={<MarketPricesPage />} />
                <Route path="/schemes" element={<SchemesPage />} />
                <Route path="/loans" element={<LoansPage />} />
                <Route path="/farms" element={<MyFarmsPage />} />
                <Route path="/reports" element={<SavedReportsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/register" element={<RegisterPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </ErrorBoundary>
        </AppShell>
      </BrowserRouter>
    </AppProvider>
  );
}
