import { downloadUrl, type ResidualPoint, type Run } from "../lib/api";

interface Props {
  run: Run | null;
  residuals: ResidualPoint[];
  history: Run[];
  onSelectHistory: (runId: string) => void;
}

export default function RightPanel({ run, residuals, history, onSelectHistory }: Props) {
  const c = run?.results?.coefficients;
  const forces = run?.results?.forces_N;
  const balance = run?.results?.balance_pct;

  return (
    <aside className="bg-panel border-l border-slate-800 p-4 space-y-4 overflow-y-auto text-sm">
      <h2 className="font-semibold text-slate-200">Results</h2>

      <div className="grid grid-cols-2 gap-2" data-testid="kpi-cards">
        <Kpi label="Cd" value={c ? c.Cd.toFixed(3) : "—"} />
        <Kpi label="Cl total" value={c ? c.Cl_total.toFixed(3) : "—"} />
        <Kpi
          label="Balance F/R"
          value={balance ? `${balance.front}/${balance.rear}%` : "—"}
        />
        <Kpi
          label="Downforce"
          value={forces ? `${Math.round(forces.downforce)} N` : "—"}
        />
      </div>

      {/* Residual convergence (lightweight sparkline; recharts in next pass) */}
      <div>
        <p className="text-slate-400 mb-1">Residual convergence (p)</p>
        <Sparkline points={residuals.map((r) => r.p ?? null)} />
        <p className="text-xs text-slate-500">{residuals.length} iterations streamed</p>
      </div>

      {/* Downloads */}
      {run?.status === "complete" && (
        <div>
          <p className="text-slate-400 mb-1">Download</p>
          <div className="flex gap-2">
            {(["json", "csv", "vtk", "png"] as const).map((kind) => (
              <a
                key={kind}
                data-testid={`download-${kind}`}
                href={downloadUrl(run.run_id, kind)}
                className="px-2 py-1 rounded bg-ink border border-slate-700 text-xs uppercase hover:border-accent"
              >
                {kind}
              </a>
            ))}
          </div>
        </div>
      )}

      {/* Run history */}
      <div>
        <p className="text-slate-400 mb-1">Run history</p>
        <ul className="space-y-1" data-testid="history">
          {history.slice(0, 20).map((h) => (
            <li key={h.run_id}>
              <button
                onClick={() => onSelectHistory(h.run_id)}
                className="w-full text-left px-2 py-1 rounded bg-ink hover:bg-slate-800 text-xs flex justify-between"
              >
                <span className="truncate">{h.stl_filename}</span>
                <span className={statusColor(h.status)}>{h.status}</span>
              </button>
            </li>
          ))}
          {history.length === 0 && <li className="text-slate-600 text-xs">No runs yet</li>}
        </ul>
      </div>
    </aside>
  );
}

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-ink rounded-lg p-3 border border-slate-800">
      <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-100">{value}</p>
    </div>
  );
}

function Sparkline({ points }: { points: (number | null)[] }) {
  const valid = points.filter((p): p is number => p !== null && p > 0);
  if (valid.length < 2) {
    return <div className="h-16 bg-ink rounded border border-slate-800" />;
  }
  const logs = valid.map((v) => Math.log10(v));
  const min = Math.min(...logs);
  const max = Math.max(...logs);
  const span = max - min || 1;
  const w = 240;
  const h = 64;
  const path = logs
    .map((v, i) => {
      const x = (i / (logs.length - 1)) * w;
      const y = h - ((v - min) / span) * h;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg width={w} height={h} className="bg-ink rounded border border-slate-800">
      <path d={path} fill="none" stroke="#38bdf8" strokeWidth={1.5} />
    </svg>
  );
}

function statusColor(status: string): string {
  if (status === "complete") return "text-emerald-400";
  if (status === "failed") return "text-danger";
  return "text-slate-400";
}
