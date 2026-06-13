import { useCallback } from "react";
import type { RunParams } from "../lib/api";
import { lateralG } from "../lib/physics";
import WindRose from "./WindRose";

interface Props {
  params: RunParams;
  setParams: (p: RunParams) => void;
  cornering: boolean;
  setCornering: (v: boolean) => void;
  fileName: string | null;
  onFile: (f: File) => void;
  onRun: () => void;
  running: boolean;
}

const AIR_PRESETS: Record<string, number> = {
  "Sea level": 1.225,
  "500 m": 1.167,
  "1000 m": 1.112,
};

export default function LeftPanel(props: Props) {
  const { params, setParams, cornering, setCornering, fileName, onFile, onRun, running } = props;

  const patch = useCallback(
    (p: Partial<RunParams>) => setParams({ ...params, ...p }),
    [params, setParams],
  );

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f) onFile(f);
  };

  const g = cornering ? lateralG(params.vehicle_speed_kph ?? 0, params.corner_radius_m ?? 0) : 0;

  return (
    <aside className="bg-panel border-r border-slate-800 p-4 space-y-5 overflow-y-auto text-sm">
      <h1 className="text-lg font-semibold tracking-wide text-accent">AeroSim Pro</h1>

      {/* STL dropzone */}
      <div
        data-testid="dropzone"
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
        className="border-2 border-dashed border-slate-700 rounded-lg p-4 text-center hover:border-accent transition"
      >
        <p className="text-slate-400">{fileName ?? "Drop STL here or browse"}</p>
        <input
          data-testid="file-input"
          type="file"
          accept=".stl"
          className="mt-2 block w-full text-xs text-slate-400"
          onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])}
        />
      </div>

      {/* Wind speed */}
      <Field label={`Wind Speed — ${params.speed_kph} km/h`}>
        <div className="flex items-center gap-2">
          <input
            data-testid="speed-slider"
            type="range"
            min={0}
            max={300}
            value={params.speed_kph}
            onChange={(e) => patch({ speed_kph: Number(e.target.value) })}
            className="flex-1"
          />
          <input
            type="number"
            min={0}
            max={300}
            value={params.speed_kph}
            onChange={(e) => patch({ speed_kph: Number(e.target.value) })}
            className="w-16 bg-ink border border-slate-700 rounded px-1 py-0.5"
          />
        </div>
      </Field>

      {/* Wind direction */}
      <Field label={`Wind Direction — ${params.yaw_deg}°`}>
        <WindRose yawDeg={params.yaw_deg} onChange={(d) => patch({ yaw_deg: d })} />
        <input
          data-testid="yaw-input"
          type="number"
          min={0}
          max={359}
          value={params.yaw_deg}
          onChange={(e) => patch({ yaw_deg: Number(e.target.value) % 360 })}
          className="mt-2 w-20 bg-ink border border-slate-700 rounded px-2 py-0.5"
        />
      </Field>

      {/* Cornering */}
      <Field label="Cornering">
        <label className="flex items-center gap-2 mb-2">
          <input
            data-testid="cornering-toggle"
            type="checkbox"
            checked={cornering}
            onChange={(e) => setCornering(e.target.checked)}
          />
          <span>Enable rotating-frame cornering</span>
        </label>
        {cornering && (
          <div className="space-y-2 pl-1">
            <LabeledNumber
              label="Corner radius (m)"
              value={params.corner_radius_m ?? 100}
              onChange={(v) => patch({ corner_radius_m: v })}
            />
            <LabeledNumber
              label="Vehicle speed (km/h)"
              value={params.vehicle_speed_kph ?? params.speed_kph}
              onChange={(v) => patch({ vehicle_speed_kph: v })}
            />
            <p data-testid="lateral-g" className="text-accent">
              Lateral load: {g.toFixed(2)} g
            </p>
          </div>
        )}
      </Field>

      {/* Ride height */}
      <Field label="Ride Height (mm)">
        <div className="grid grid-cols-2 gap-2">
          <LabeledNumber
            label="Front"
            value={params.ride_height_front_mm}
            onChange={(v) => patch({ ride_height_front_mm: v })}
          />
          <LabeledNumber
            label="Rear"
            value={params.ride_height_rear_mm}
            onChange={(v) => patch({ ride_height_rear_mm: v })}
          />
        </div>
      </Field>

      {/* Air preset */}
      <Field label="Air Density">
        <select
          className="w-full bg-ink border border-slate-700 rounded px-2 py-1"
          value={params.air_density}
          onChange={(e) => patch({ air_density: Number(e.target.value) })}
        >
          {Object.entries(AIR_PRESETS).map(([name, rho]) => (
            <option key={name} value={rho}>
              {name} ({rho} kg/m³)
            </option>
          ))}
        </select>
      </Field>

      <button
        data-testid="run-button"
        disabled={!fileName || running}
        onClick={onRun}
        className="w-full py-2 rounded font-semibold bg-accent text-ink disabled:opacity-40 disabled:cursor-not-allowed hover:brightness-110 transition"
      >
        {running ? "Solving…" : "RUN SIMULATION"}
      </button>
    </aside>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-slate-400 mb-1 font-medium">{label}</p>
      {children}
    </div>
  );
}

function LabeledNumber({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <label className="block text-xs text-slate-400">
      {label}
      <input
        type="number"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-0.5 w-full bg-ink border border-slate-700 rounded px-2 py-0.5 text-slate-100"
      />
    </label>
  );
}
