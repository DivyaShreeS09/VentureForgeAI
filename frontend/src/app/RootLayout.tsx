import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { LanguageSelector } from "../components/language/LanguageSelector";
import { AmbientBackground } from "../components/layout/AmbientBackground";
import { ThemeToggle } from "../components/layout/ThemeToggle";
import { SystemStatusGate } from "../components/status/SystemStatusOverlay";
import { WakingNotice } from "../components/status/WakingNotice";
import { ThemeProvider } from "../theme/ThemeProvider";
import { CommandCapsule, CommandCapsuleProvider } from "../primitives/CommandCapsule";
import { DockActionsProvider } from "../primitives/DockActions";
import { Dock } from "../primitives/Dock";

/** The app-wide frame: theme, backdrop, navigation and the command palette. The landing page
 * brings its own sky and navigation, and the discovery questions show only theme and language. */
export function RootLayout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const discovery = pathname.startsWith("/new/") || pathname.endsWith("/answers");
  const navigated = !discovery && pathname !== "/";

  return (
    <ThemeProvider>
      <SystemStatusGate>
        <CommandCapsuleProvider>
          <DockActionsProvider>
            {pathname !== "/" && <AmbientBackground />}
            <a
              href="#forge-main"
              className="metal-gold fixed left-4 top-4 z-50 -translate-y-20 rounded-forge-sm px-4 py-2 focus:translate-y-0"
            >
              Skip to content
            </a>
            {discovery && (
              <div className="fixed right-4 top-4 z-40 flex items-center gap-2">
                <LanguageSelector />
                <ThemeToggle />
              </div>
            )}
            <div className={navigated ? "lg:flex" : ""}>
              {navigated && <Dock />}
              <div id="forge-main" className="min-w-0 flex-1">{children}</div>
            </div>
            <CommandCapsule />
            <WakingNotice />
          </DockActionsProvider>
        </CommandCapsuleProvider>
      </SystemStatusGate>
    </ThemeProvider>
  );
}
