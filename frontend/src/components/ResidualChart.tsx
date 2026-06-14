import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { ResidualPoint } from "../lib/api";

interface Props {
  residuals: ResidualPoint[];
}

// Recharts log scale breaks on zero / negative values. Replace those with null
// so recharts renders a gap (connectNulls={false} is the default).
function sanitize(value: number | undefined): number | null {
  if (value === undefined || value === null || !isFinite(value) || value <= 0) {
    return null;
  }
  return value;
}

export default function ResidualChart({ residuals }: Props) {
  // Determine whether we have enough data to render a meaningful chart.
  const validPCount = residuals.filter((r) => sanitize(r.p) !== null).length;

  if (validPCount < 2) {
    return (
      <div
        data-testid="residual-chart"
        className="bg-ink rounded border border-slate-800"
        style={{
          height: 140,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <span style={{ color: "#475569", fontSize: 12 }}>Waiting for solver…</span>
      </div>
    );
  }

  // Build the dataset recharts will consume, replacing bad values with null.
  const data = residuals.map((r) => ({
    iter: r.iter,
    p: sanitize(r.p),
    Ux: sanitize(r.Ux),
    Uy: sanitize(r.Uy),
  }));

  return (
    <div data-testid="residual-chart" style={{ width: "100%", height: 140 }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={data}
          margin={{ top: 4, right: 8, left: -16, bottom: 0 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="iter"
            tick={{ fill: "#64748b", fontSize: 10 }}
            axisLine={{ stroke: "#1e293b" }}
            tickLine={false}
            minTickGap={20}
          />
          <YAxis
            scale="log"
            domain={["auto", "auto"]}
            tick={{ fill: "#64748b", fontSize: 10 }}
            axisLine={{ stroke: "#1e293b" }}
            tickLine={false}
            tickFormatter={(v: number) => {
              if (v === 0) return "0";
              const exp = Math.floor(Math.log10(Math.abs(v)));
              return `1e${exp}`;
            }}
            allowDataOverflow
          />
          <Tooltip
            contentStyle={{
              background: "#0f172a",
              border: "1px solid #1e293b",
              borderRadius: 4,
              fontSize: 11,
              color: "#94a3b8",
            }}
            formatter={(value) => {
              const n = typeof value === "number" ? value : null;
              return n !== null ? n.toExponential(2) : "—";
            }}
          />
          <Legend
            wrapperStyle={{ fontSize: 10, color: "#64748b", paddingTop: 2 }}
            iconType="plainline"
          />
          <Line
            type="monotone"
            dataKey="p"
            stroke="#38bdf8"
            strokeWidth={1.5}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="Ux"
            stroke="#34d399"
            strokeWidth={1.5}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="Uy"
            stroke="#f472b6"
            strokeWidth={1.5}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
