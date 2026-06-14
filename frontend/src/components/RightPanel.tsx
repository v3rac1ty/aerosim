import { useState } from "react";
import { downloadUrl, type ResidualPoint, type Run } from "../lib/api";
import ResidualChart from "./ResidualChart";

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

  // Diff mode: up to two completed runs selected for comparison (spec §09, P1).
  const [diffIds, setDiffIds] = useState<string[]>([]);

  const toggleDiff = (runId: string) => {
    setDiffIds((prev) => {
      if (prev.includes(runId)) return prev.filter((id) => id !== runId);
      if (prev.length >= 2) return [prev[1], runId]; // keep most recent two
      return [...prev, runId];
    });
  };

  const diffRuns = diffIds
    .map((id) => history.find((h) => h.run_id === id))
    .filter((r): r is Run => !!r && r.status === "complete" && !!r.results);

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

      {/* Residual convergence (recharts, fed live from the WebSocket stream) */}
      <div>
        <p className="text-slate-400 mb-1">Residual convergence</p>
        <ResidualChart residuals={residuals} />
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

      {/* Diff overlay between two selected runs */}
      {diffRuns.length === 2 && <DiffTable a={diffRuns[0]} b={diffRuns[1]} />}

      {/* Run history */}
      <div>
        <div className="flex items-center justify-between mb-1">
          <p className="text-slate-400">Run history</p>
          <span className="text-[10px] text-slate-600">✓ = compare</span>
        </div>
        <ul className="space-y-1" data-testid="history">
          {history.slice(0, 20).map((h) => {
            const selectable = h.status === "complete" && !!h.results;
            const selected = diffIds.includes(h.run_id);
            return (
              <li key={h.run_id} className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label={`compare ${h.stl_filename}`}
                  disabled={!selectable}
                  onClick={() => toggleDiff(h.run_id)}
                  className={`shrink-0 w-5 h-5 rounded text-[10px] border ${
                    selected
                      ? "bg-accent text-ink border-accent"
                      : "bg-ink border-slate-700 text-slate-600"
                  } disabled:opacity-30 disabled:cursor-not-allowed`}
                >
                  {selected ? "✓" : ""}
                </button>
                <button
                  onClick={() => onSelectHistory(h.run_id)}
                  className="flex-1 text-left px-2 py-1 rounded bg-ink hover:bg-slate-800 text-xs flex justify-between"
                >
                  <span className="truncate">{h.stl_filename}</span>
                  <span className={statusColor(h.status)}>{h.status}</span>
                </button>
              </li>
            );
          })}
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

// Delta table comparing two completed runs (a = baseline, b = candidate).
function DiffTable({ a, b }: { a: Run; b: Run }) {
  const ca = a.results!.coefficients;
  const cb = b.results!.coefficients;
  const rows: { label: string; a: number; b: number; digits: number }[] = [
    { label: "Cd", a: ca.Cd, b: cb.Cd, digits: 3 },
    { label: "Cl total", a: ca.Cl_total, b: cb.Cl_total, digits: 3 },
    { label: "Cl front", a: ca.Cl_front, b: cb.Cl_front, digits: 3 },
    { label: "Cl rear", a: ca.Cl_rear, b: cb.Cl_rear, digits: 3 },
    { label: "Balance F%", a: a.results!.balance_pct.front, b: b.results!.balance_pct.front, digits: 1 },
  ];
  return (
    <div data-testid="diff-table" className="border border-slate-700 rounded p-2 bg-ink/60">
      <p className="text-slate-400 mb-1">
        Diff <span className="text-slate-500">(Δ = candidate − baseline)</span>
      </p>
      <p className="text-[10px] text-slate-500 mb-2 truncate">
        {a.stl_filename} → {b.stl_filename}
      </p>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-slate-500 text-[10px] uppercase">
            <th className="text-left font-normal">Coef</th>
            <th className="text-right font-normal">Base</th>
            <th className="text-right font-normal">Cand</th>
            <th className="text-right font-normal">Δ</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const delta = r.b - r.a;
            const sign = delta > 0 ? "+" : "";
            const color =
              Math.abs(delta) < Math.pow(10, -r.digits) / 2
                ? "text-slate-500"
                : delta > 0
                  ? "text-emerald-400"
                  : "text-danger";
            return (
              <tr key={r.label} className="text-slate-300">
                <td className="text-left py-0.5">{r.label}</td>
                <td className="text-right tabular-nums">{r.a.toFixed(r.digits)}</td>
                <td className="text-right tabular-nums">{r.b.toFixed(r.digits)}</td>
                <td className={`text-right tabular-nums ${color}`}>
                  {sign}
                  {delta.toFixed(r.digits)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function statusColor(status: string): string {
  if (status === "complete") return "text-emerald-400";
  if (status === "failed") return "text-danger";
  return "text-slate-400";
}
