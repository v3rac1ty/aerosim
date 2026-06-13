import { useState } from "react";
import type { Run } from "../lib/api";

type ViewMode = "Solid" | "Wireframe" | "Pressure" | "Streamlines";

interface Props {
  fileName: string | null;
  run: Run | null;
  yawDeg: number;
}

// Placeholder 3D stage. The Three.js STL mesh + VTK.js streamlines land in the
// next frontend pass; this keeps the layout, toolbar, and status wired.
export default function CenterViewer({ fileName, run, yawDeg }: Props) {
  const [mode, setMode] = useState<ViewMode>("Solid");
  const modes: ViewMode[] = ["Solid", "Wireframe", "Pressure", "Streamlines"];

  return (
    <section className="relative bg-ink flex flex-col">
      <div className="flex gap-1 p-2 border-b border-slate-800">
        {modes.map((m) => (
          <button
            key={m}
            onClick={() => setMode(m)}
            className={`px-3 py-1 rounded text-xs ${
              mode === m ? "bg-accent text-ink" : "bg-panel text-slate-300 hover:bg-slate-700"
            }`}
          >
            {m}
          </button>
        ))}
      </div>

      <div className="flex-1 grid place-items-center text-center p-6">
        {fileName ? (
          <div className="space-y-2">
            <div className="text-6xl">🏎️</div>
            <p className="text-slate-300 font-medium">{fileName}</p>
            <p className="text-slate-500 text-sm">View: {mode}</p>
            {run?.status === "running" && <p className="text-accent animate-pulse">Solving…</p>}
            {run?.status === "complete" && (
              <p className="text-emerald-400">
                Cp surface ready ({run.results?.solver.backend} backend)
              </p>
            )}
          </div>
        ) : (
          <p className="text-slate-600">Upload an STL to preview geometry</p>
        )}
      </div>

      {/* Floating wind direction indicator */}
      <div className="absolute top-14 right-4 bg-panel/80 rounded-full p-2 border border-slate-700">
        <svg width={40} height={40} aria-label="wind direction">
          <line
            x1={20}
            y1={20}
            x2={20 + 14 * Math.cos(((yawDeg - 90) * Math.PI) / 180)}
            y2={20 + 14 * Math.sin(((yawDeg - 90) * Math.PI) / 180)}
            stroke="#38bdf8"
            strokeWidth={3}
          />
        </svg>
      </div>

      {/* Cp legend */}
      <div className="absolute bottom-4 left-4 text-[10px] text-slate-400">
        <div className="h-2 w-40 rounded bg-gradient-to-r from-blue-500 via-white to-red-500" />
        <div className="flex justify-between w-40">
          <span>Cp -4</span>
          <span>+1</span>
        </div>
      </div>
    </section>
  );
}
