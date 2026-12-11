import { motion, AnimatePresence } from "framer-motion";
import { SectionHeader, Panel } from "./primitives";
import { useState } from "react";
import { Search, Terminal, Filter } from "lucide-react";
import { useJarvisHighlight } from "@/hooks/useJarvisHighlight";

interface LogLine {
  lvl: "OK" | "INFO" | "WARN";
  msg: string;
  date: string;
}

const HISTORICAL_LOGS: LogLine[] = [
  { lvl: "INFO", date: "2025-07-07", msg: "Joined Softedge Infotech as Software & DevOps Engineer" },
  { lvl: "OK",   date: "2025-08-14", msg: "Provisioned and administered AWS EC2 environments for production applications" },
  { lvl: "OK",   date: "2025-09-22", msg: "Configured Nginx reverse proxies with HTTP-to-HTTPS redirects and TLS termination" },
  { lvl: "OK",   date: "2025-11-10", msg: "Containerized services with Docker multi-stage builds" },
  { lvl: "OK",   date: "2026-01-15", msg: "Built GitHub Actions CI/CD pipelines automating build, lint, and deploy on every merge" },
  { lvl: "INFO", date: "2026-04-01", msg: "Joined Strivedge as DevOps Engineer" },
  { lvl: "OK",   date: "2026-04-20", msg: "Provisioned AWS infrastructure across prod and staging with Terraform (remote state, versioned modules)" },
  { lvl: "OK",   date: "2026-05-18", msg: "Automated server configuration and deployments with Ansible playbooks" },
  { lvl: "OK",   date: "2026-06-25", msg: "Built and maintained Jenkins pipelines triggering automated build/test/deploy on every commit" },
  { lvl: "OK",   date: "2026-08-02", msg: "Managed Docker-based deployments, troubleshot production incidents using logs and metrics" },
  { lvl: "INFO", date: "2026-09-01", msg: "Joined QRYX as DevOps Engineer (Contract)" },
  { lvl: "OK",   date: "2026-09-20", msg: "Built a GitHub Actions CD pipeline with OIDC-based AWS authentication — no static keys" },
  { lvl: "OK",   date: "2026-10-15", msg: "Added release safety: migration dry-run, automatic RDS snapshot, Playwright smoke test, automatic rollback" },
  { lvl: "OK",   date: "2026-11-10", msg: "Developing and deploying full-stack web and mobile applications for client projects" },
  { lvl: "INFO", date: "2026-12-11", msg: "System uplink nominal. Awaiting next software or DevOps mission" },
];

export function History() {
  const [search, setSearch] = useState("");
  const [filterLvl, setFilterLvl] = useState<"ALL" | "OK" | "INFO">("ALL");

  const filteredLogs = HISTORICAL_LOGS.filter(log => {
    const matchesSearch = log.msg.toLowerCase().includes(search.toLowerCase()) || 
                          log.date.includes(search) || 
                          log.lvl.toLowerCase().includes(search.toLowerCase());
    const matchesLvl = filterLvl === "ALL" || log.lvl === filterLvl;
    return matchesSearch && matchesLvl;
  });

  const highlighted = useJarvisHighlight("history");
  return (
    <section style={highlighted ? { outline: "1.5px solid color-mix(in oklch, var(--rp) 70%, transparent)", outlineOffset: "8px", boxShadow: "0 0 20px color-mix(in oklch, var(--rp) 20%, transparent)", borderRadius: "0.75rem", transition: "all 0.4s ease" } : { transition: "all 0.4s ease" }}>
      <SectionHeader 
        id="history" 
        kicker="// section 08" 
        title="Mission History" 
        desc="Operational chronology and achievements. Audit the journal logs using queries or level filters." 
      />
      
      <Panel title="journalctl -u career.service --since '18m ago'" badge={<span className="text-muted-foreground font-mono">live logs tail</span>}>
        {/* Terminal toolbar header */}
        <div className="flex flex-col md:flex-row gap-3 items-center justify-between border-b border-border/20 pb-3 mb-4 select-none">
          {/* Level filters */}
          <div className="flex items-center gap-1.5 self-start md:self-auto">
            <Filter size={11} className="text-muted-foreground/45 mr-1" />
            {(["ALL", "OK", "INFO"] as const).map(lvl => (
              <button
                key={lvl}
                onClick={() => setFilterLvl(lvl)}
                className={`px-2 py-0.5 rounded text-[9px] font-mono border cursor-pointer transition-colors ${
                  filterLvl === lvl 
                    ? "r-chip r-text-glow shadow-glow" 
                    : "border-border/30 hover:r-border text-muted-foreground/60 hover:text-foreground"
                }`}
              >
                [{lvl}]
              </button>
            ))}
          </div>

          {/* Search bar inside the terminal console */}
          <div className="flex items-center gap-2 bg-black/40 border border-border/40 rounded px-2.5 py-1.5 w-full md:w-64 self-end md:self-auto">
            <Search size={11} className="text-muted-foreground/40" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Filter logs (e.g. aws, docker)..."
              className="bg-transparent border-none outline-none font-mono text-[10px] text-foreground flex-1 min-w-0 placeholder:text-muted-foreground/30"
            />
          </div>
        </div>

        {/* Logs Output */}
        <div className="rounded bg-black/55 border border-border/40 p-4 font-mono text-[11.5px] min-h-[300px] max-h-[450px] overflow-y-auto flex flex-col gap-2 relative shadow-inner">
          <div className="absolute inset-0 hudo-grid opacity-5 pointer-events-none" />
          
          <div className="r-text mb-2 border-b border-border/10 pb-1.5 select-none flex items-center gap-2">
            <Terminal size={12} className="r-text-glow" />
            <span>┌─ career.service · Software &amp; DevOps Engineer</span>
          </div>
          
          <div className="space-y-1.5 flex-1">
            <AnimatePresence mode="popLayout">
              {filteredLogs.length > 0 ? (
                filteredLogs.map((log, i) => (
                  <motion.div 
                    key={log.date + log.msg} 
                    initial={{ opacity: 0, x: -6 }} 
                    animate={{ opacity: 1, x: 0 }} 
                    exit={{ opacity: 0, x: 6 }}
                    transition={{ duration: 0.25, delay: i * 0.04 }}
                    className="flex flex-col sm:flex-row gap-1.5 sm:gap-4 leading-relaxed"
                  >
                    <span className="text-muted-foreground/50 select-none">{log.date}</span>
                    <span className={log.lvl === "OK" ? "text-success font-semibold" : "r-text font-semibold"}>
                      [{log.lvl}]
                    </span>
                    <span className="text-foreground/90">{log.msg}</span>
                  </motion.div>
                ))
              ) : (
                <div className="text-muted-foreground/30 text-center py-12 select-none">
                  NO LOG ROWS MATCHED CURRENT SEARCH QUERY OR LEVEL FILTERS
                </div>
              )}
            </AnimatePresence>
          </div>
          
          <div className="text-muted-foreground/40 mt-3 pt-2 border-t border-border/10 select-none">
            └─ end of stream · system idling · awaiting new connection ▌
          </div>
        </div>
      </Panel>
    </section>
  );
}
