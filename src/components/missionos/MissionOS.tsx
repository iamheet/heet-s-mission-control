/**
 * JARVIS Mission OS — single-page AI command-center dashboard.
 *
 * Layout: fixed 72px navbar; the sidebar is desktop-only (hidden below lg).
 * At xl+ the main region keeps the dense HUD grid (rows 1–2 beside a ~22%
 * right column, row 3 beneath). Below xl everything stacks: cards flow
 * 1-per-row at phone widths and 2-per-row from md, so the page works from
 * 360px up instead of clipping at the old 1060px min-width.
 */
import { Navbar } from "./Navbar";
import { Sidebar } from "./Sidebar";
import { Footer } from "./Footer";
import { GlobalNetworkCard } from "./GlobalNetworkCard";
import { JarvisCore } from "./JarvisCore";
import { AIAssistantCard } from "./AIAssistantCard";
import { SystemHealthCard } from "./SystemHealthCard";
import { GaugeWidget } from "./GaugeWidget";
import { ActiveProcessesCard } from "./ActiveProcessesCard";
import { LiveLogsCard } from "./LiveLogsCard";
import { NotificationsCard } from "./NotificationsCard";
import { PipelineCard } from "./PipelineCard";
import { TerminalCard } from "./TerminalCard";
import { QuickActionsCard } from "./QuickActionsCard";
import { MissionOSStyles } from "./styles";
import { LiveDataProvider, useLiveData } from "./useLiveData";

export function MissionOS() {
  return (
    <LiveDataProvider>
      <Dashboard />
    </LiveDataProvider>
  );
}

function Dashboard() {
  const { gauges } = useLiveData();
  return (
    <div className="mo-root mo-bg-gradient relative min-h-screen overflow-x-hidden bg-[#050816] text-slate-200 antialiased">
      <MissionOSStyles />
      {/* layered background: radial lights → twinkling stars → circuit grid */}
      <div className="mo-bg-lights pointer-events-none fixed inset-0 z-0" />
      <div className="mo-stars pointer-events-none fixed inset-0 z-0 opacity-70" />
      <div className="mo-grid pointer-events-none fixed inset-0 z-0 opacity-60" />

      <Navbar />
      <Sidebar />

      {/* Main region — offset by navbar always, by sidebar only when it
          renders (lg+). Stacks fluidly below xl. */}
      <main className="relative z-10 ml-0 lg:ml-[240px] mt-[72px] px-4 py-4 sm:px-6 sm:py-6">
        <div className="mx-auto max-w-[1760px] space-y-6">
          {/* ── Rows 1 & 2 (left) beside the right column ── */}
          <div className="flex flex-col gap-6 xl:flex-row">
            <div className="min-w-0 flex-1 space-y-6">
              {/* Row 1 — stacks 1 → 2 → 22/34/22/22 */}
              <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-[1.05fr_1.6fr_1.05fr_1.05fr]">
                <GlobalNetworkCard />
                <JarvisCore />
                <AIAssistantCard />
                <SystemHealthCard />
              </div>

              {/* Row 2 — five gauges */}
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 sm:gap-6 xl:grid-cols-5">
                {gauges.map((g) => (
                  <GaugeWidget
                    key={g.id}
                    label={g.label}
                    value={g.value}
                    accent={g.accent}
                    caption={g.caption}
                  />
                ))}
              </div>
            </div>

            {/* Right column — full width when stacked, ~22% at xl+ */}
            <div className="w-full shrink-0 space-y-6 xl:w-[312px] 2xl:w-[352px]">
              <ActiveProcessesCard />
              <LiveLogsCard />
              <NotificationsCard />
            </div>
          </div>

          {/* Row 3 — three equal columns */}
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
            <PipelineCard />
            <TerminalCard />
            <QuickActionsCard />
          </div>

          <Footer />
        </div>
      </main>
    </div>
  );
}
