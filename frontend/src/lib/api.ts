// Typed client for the AeroSim Pro backend API.

export interface RunParams {
  speed_kph: number;
  yaw_deg: number;
  corner_radius_m?: number | null;
  vehicle_speed_kph?: number | null;
  ride_height_front_mm: number;
  ride_height_rear_mm: number;
  air_density: number;
  wheelbase: number;
}

export interface Coefficients {
  Cd: number;
  Cl_total: number;
  Cl_front: number;
  Cl_rear: number;
  Cs: number;
  Cm: number;
}

export interface RunResults {
  coefficients: Coefficients;
  forces_N: { drag: number; downforce: number };
  balance_pct: { front: number; rear: number };
  solver: { backend: string; iterations: number; residual_p: number; elapsed_s: number };
}

export interface Run {
  run_id: string;
  status: "queued" | "meshing" | "running" | "complete" | "failed";
  stl_filename: string;
  params: Record<string, unknown>;
  results: RunResults | null;
  error: string | null;
  elapsed_s: number;
  created_at: string;
}

const BASE = "/api";

export async function createRun(file: File, params: RunParams): Promise<{ run_id: string }> {
  const form = new FormData();
  form.append("file", file);
  form.append("params", JSON.stringify(params));
  const res = await fetch(`${BASE}/runs`, { method: "POST", body: form });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? res.statusText);
  return res.json();
}

export async function getRun(runId: string): Promise<Run> {
  const res = await fetch(`${BASE}/runs/${runId}`);
  if (!res.ok) throw new Error(res.statusText);
  return res.json();
}

export async function listRuns(pageSize = 20): Promise<{ items: Run[]; total: number }> {
  const res = await fetch(`${BASE}/runs?page=1&page_size=${pageSize}`);
  if (!res.ok) throw new Error(res.statusText);
  return res.json();
}

export async function deleteRun(runId: string): Promise<void> {
  await fetch(`${BASE}/runs/${runId}`, { method: "DELETE" });
}

export function downloadUrl(runId: string, kind: "json" | "csv" | "vtk" | "png"): string {
  return `${BASE}/runs/${runId}/download/${kind}`;
}

export function openResidualStream(runId: string, onLine: (line: string) => void): WebSocket {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}${BASE}/runs/${runId}/stream`);
  ws.onmessage = (ev) => onLine(ev.data as string);
  return ws;
}

// Parse "GAMG: Solving for p, Initial residual = 1.2e-05, ..." lines.
export interface ResidualPoint {
  iter: number;
  p?: number;
  Ux?: number;
  Uy?: number;
}

const FIELD_RE = /Solving for (\w+), Initial residual = ([-+0-9.eE]+)/;
const TIME_RE = /^Time = (\d+)/;

export function parseResidualLine(
  line: string,
  current: ResidualPoint | null,
): { point: ResidualPoint | null; emit: ResidualPoint | null } {
  const timeMatch = line.match(TIME_RE);
  if (timeMatch) {
    const emit = current && current.iter >= 0 ? current : null;
    return { point: { iter: Number(timeMatch[1]) }, emit };
  }
  const fieldMatch = line.match(FIELD_RE);
  if (fieldMatch && current) {
    const [, field, value] = fieldMatch;
    if (field === "p") current.p = Number(value);
    if (field === "Ux") current.Ux = Number(value);
    if (field === "Uy") current.Uy = Number(value);
  }
  return { point: current, emit: null };
}
