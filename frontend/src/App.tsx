import { useCallback, useEffect, useRef, useState } from "react";
import LeftPanel from "./components/LeftPanel";
import CenterViewer from "./components/CenterViewer";
import RightPanel from "./components/RightPanel";
import {
  createRun,
  getRun,
  listRuns,
  openResidualStream,
  parseResidualLine,
  type ResidualPoint,
  type Run,
  type RunParams,
} from "./lib/api";

const DEFAULT_PARAMS: RunParams = {
  speed_kph: 200,
  yaw_deg: 0,
  corner_radius_m: null,
  vehicle_speed_kph: null,
  ride_height_front_mm: 30,
  ride_height_rear_mm: 40,
  air_density: 1.225,
  wheelbase: 3.6,
};

export default function App() {
  const [params, setParams] = useState<RunParams>(DEFAULT_PARAMS);
  const [cornering, setCornering] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [residuals, setResiduals] = useState<ResidualPoint[]>([]);
  const [history, setHistory] = useState<Run[]>([]);
  const [running, setRunning] = useState(false);
  const pointRef = useRef<ResidualPoint | null>(null);

  const refreshHistory = useCallback(async () => {
    try {
      setHistory((await listRuns()).items);
    } catch {
      /* backend may be offline in standalone preview */
    }
  }, []);

  useEffect(() => {
    void refreshHistory();
  }, [refreshHistory]);

  const handleRun = useCallback(async () => {
    if (!file) return;
    setRunning(true);
    setResiduals([]);
    pointRef.current = null;

    const payload: RunParams = {
      ...params,
      corner_radius_m: cornering ? params.corner_radius_m ?? 100 : null,
      vehicle_speed_kph: cornering ? params.vehicle_speed_kph ?? params.speed_kph : null,
    };

    try {
      const { run_id } = await createRun(file, payload);

      const ws = openResidualStream(run_id, (line) => {
        const { point, emit } = parseResidualLine(line, pointRef.current);
        pointRef.current = point;
        if (emit) setResiduals((prev) => [...prev, emit]);
      });

      // Poll until terminal state.
      // eslint-disable-next-line no-constant-condition
      while (true) {
        await new Promise((r) => setTimeout(r, 400));
        const latest = await getRun(run_id);
        setRun(latest);
        if (latest.status === "complete" || latest.status === "failed") {
          ws.close();
          break;
        }
      }
      await refreshHistory();
    } catch (err) {
      alert(`Run failed: ${(err as Error).message}`);
    } finally {
      setRunning(false);
    }
  }, [file, params, cornering, refreshHistory]);

  const selectHistory = useCallback(async (runId: string) => {
    setResiduals([]);
    setRun(await getRun(runId));
  }, []);

  return (
    <div className="h-full grid grid-cols-1 xl:grid-cols-[22%_52%_26%] lg:grid-cols-[60px_1fr_320px]">
      <LeftPanel
        params={params}
        setParams={setParams}
        cornering={cornering}
        setCornering={setCornering}
        fileName={file?.name ?? null}
        onFile={setFile}
        onRun={handleRun}
        running={running}
      />
      <CenterViewer fileName={file?.name ?? null} run={run} yawDeg={params.yaw_deg} />
      <RightPanel
        run={run}
        residuals={residuals}
        history={history}
        onSelectHistory={selectHistory}
      />
    </div>
  );
}
