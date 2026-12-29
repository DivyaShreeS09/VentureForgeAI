import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { RootLayout } from "./app/RootLayout";
import { BareLayout } from "./app/BareLayout";
import { DiscoveryLayout } from "./app/DiscoveryLayout";
import { RouteLoadingFallback } from "./app/RouteLoadingFallback";
import { RootErrorBoundary } from "./app/RootErrorBoundary";
import { RequireAuth } from "./app/RequireAuth";
import { AuthProvider } from "./context/AuthContext";
import { useLanguage } from "./context/LanguageContext";
import { setConflictQuestion } from "./services/api";

import { SceneTransition } from "./motion/SceneTransition";
import { useTransitionTier } from "./motion/act";

import { ThresholdPage } from "./pages/ThresholdPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { TranslationNotice } from "./components/language/TranslationNotice";

// Route-level code splitting: ThresholdPage (the landing page every visitor hits first) stays in
// the main bundle; every other page — especially AnalysisResultPage, which pulls in all 8 Reveal
// scene components — loads only once the founder actually navigates there.
const IdeaSubmissionPage = lazy(() => import("./pages/IdeaSubmissionPage").then((m) => ({ default: m.IdeaSubmissionPage })));
const AnalysisStatusPage = lazy(() => import("./pages/AnalysisStatusPage").then((m) => ({ default: m.AnalysisStatusPage })));
const AnalysisResultPage = lazy(() => import("./pages/AnalysisResultPage").then((m) => ({ default: m.AnalysisResultPage })));
const HomePage = lazy(() => import("./pages/HomePage").then((m) => ({ default: m.HomePage })));
const NetworkPage = lazy(() => import("./pages/NetworkPage").then((m) => ({ default: m.NetworkPage })));
const HistoryPage = lazy(() => import("./pages/HistoryPage").then((m) => ({ default: m.HistoryPage })));
const SignInPage = lazy(() => import("./pages/SignInPage").then((m) => ({ default: m.SignInPage })));
const AccountPage = lazy(() => import("./pages/AccountPage").then((m) => ({ default: m.AccountPage })));
const VenturesPage = lazy(() => import("./pages/VenturesPage").then((m) => ({ default: m.VenturesPage })));
const AssistantPage = lazy(() => import("./pages/AssistantPage").then((m) => ({ default: m.AssistantPage })));
const WorkspacePage = lazy(() => import("./pages/WorkspacePage").then((m) => ({ default: m.WorkspacePage })));

function AppRoutes() {
  const location = useLocation();

  const tier = useTransitionTier(location.pathname);

  return (
    <Suspense fallback={<RouteLoadingFallback />}>
      <SceneTransition
        transitionKey={location.pathname}
        tier={tier}
      >
        <Routes location={location}>

          {/* Landing Page */}

          <Route
            path="/"
            element={
              <BareLayout>
                <ThresholdPage />
              </BareLayout>
            }
          />


          {/* Idea Submission */}

          <Route
            path="/new/idea"
            element={
              <RequireAuth>
                <DiscoveryLayout>
                  <IdeaSubmissionPage />
                </DiscoveryLayout>
              </RequireAuth>
            }
          />
          <Route
            path="/ventures/:startupId/answers"
            element={
              <RequireAuth>
                <DiscoveryLayout>
                  <IdeaSubmissionPage />
                </DiscoveryLayout>
              </RequireAuth>
            }
          />
          {/* An old address, kept so a bookmark still works. */}
          <Route path="/new/evidence" element={<Navigate to="/new/idea" replace />} />


          {/* Ventures and the conversational assistant */}

          <Route
            path="/ventures"
            element={
              <RequireAuth>
                <BareLayout>
                  <VenturesPage />
                </BareLayout>
              </RequireAuth>
            }
          />
          <Route
            path="/ventures/:startupId/plan"
            element={
              <RequireAuth>
                <BareLayout>
                  <WorkspacePage />
                </BareLayout>
              </RequireAuth>
            }
          />
          <Route
            path="/ventures/:startupId/assistant"
            element={
              <RequireAuth>
                <BareLayout>
                  <AssistantPage />
                </BareLayout>
              </RequireAuth>
            }
          />


          {/* Analysis Status */}

          <Route
            path="/startups/:startupId/status"
            element={
              <RequireAuth>
                <BareLayout>
                  <AnalysisStatusPage />
                </BareLayout>
              </RequireAuth>
            }
          />


          {/* Analysis Results */}

          <Route
            path="/analyses/:analysisId"
            element={
              <RequireAuth>
                <BareLayout>
                  <AnalysisResultPage />
                </BareLayout>
              </RequireAuth>
            }
          />


          {/* Each role's home */}

          <Route
            path="/home"
            element={
              <RequireAuth>
                <BareLayout>
                  <HomePage />
                </BareLayout>
              </RequireAuth>
            }
          />

          {/* Network */}

          <Route
            path="/network"
            element={
              <RequireAuth>
                <BareLayout>
                  <NetworkPage />
                </BareLayout>
              </RequireAuth>
            }
          />

          {/* History */}

          <Route
            path="/history"
            element={
              <RequireAuth>
                <BareLayout>
                  <HistoryPage />
                </BareLayout>
              </RequireAuth>
            }
          />


          {/* Accounts */}

          <Route
            path="/sign-in"
            element={
              <BareLayout>
                <SignInPage />
              </BareLayout>
            }
          />
          <Route
            path="/account"
            element={
              <RequireAuth>
                <BareLayout>
                  <AccountPage />
                </BareLayout>
              </RequireAuth>
            }
          />


          {/* 404 */}

          <Route
            path="*"
            element={
              <BareLayout>
                <NotFoundPage />
              </BareLayout>
            }
          />

        </Routes>
      </SceneTransition>
    </Suspense>
  );
}


function App() {
  const { t } = useLanguage();
  useEffect(() => setConflictQuestion(() => window.confirm(t("A newer version was saved after you opened this page. Save yours as the latest anyway? The other one stays in the history."))));
  return (
    <RootErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <RootLayout>

            <TranslationNotice />

            <AppRoutes />

          </RootLayout>
        </AuthProvider>
      </BrowserRouter>
    </RootErrorBoundary>
  );
}

export default App;