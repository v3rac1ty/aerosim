import { useRef } from "react";

interface Props {
  yawDeg: number;
  onChange: (deg: number) => void;
  size?: number;
}

// Interactive SVG wind rose: drag the arrow (or use the numeric input elsewhere)
// to set yaw. 0 deg points up (head-on, +X into the page from the car's nose).
export default function WindRose({ yawDeg, onChange, size = 160 }: Props) {
  const ref = useRef<SVGSVGElement>(null);
  const r = size / 2;
  const inner = r - 18;

  const angleRad = ((yawDeg - 90) * Math.PI) / 180;
  const tipX = r + inner * Math.cos(angleRad);
  const tipY = r + inner * Math.sin(angleRad);

  function pointerToDeg(clientX: number, clientY: number): number {
    const rect = ref.current!.getBoundingClientRect();
    const dx = clientX - rect.left - r;
    const dy = clientY - rect.top - r;
    let deg = (Math.atan2(dy, dx) * 180) / Math.PI + 90;
    deg = ((deg % 360) + 360) % 360;
    return Math.round(deg);
  }

  function handleDrag(e: React.PointerEvent<SVGSVGElement>) {
    if (e.buttons !== 1 && e.type === "pointermove") return;
    onChange(pointerToDeg(e.clientX, e.clientY));
  }

  return (
    <svg
      ref={ref}
      data-testid="wind-rose"
      width={size}
      height={size}
      className="cursor-pointer touch-none mx-auto"
      onPointerDown={handleDrag}
      onPointerMove={handleDrag}
    >
      <circle cx={r} cy={r} r={inner} fill="#0b0e14" stroke="#334155" strokeWidth={2} />
      {["N", "E", "S", "W"].map((label, i) => {
        const a = ((i * 90 - 90) * Math.PI) / 180;
        return (
          <text
            key={label}
            x={r + (inner - 4) * Math.cos(a)}
            y={r + (inner - 4) * Math.sin(a) + 4}
            textAnchor="middle"
            className="fill-slate-500 text-[10px]"
          >
            {label}
          </text>
        );
      })}
      <line x1={r} y1={r} x2={tipX} y2={tipY} stroke="#38bdf8" strokeWidth={3} />
      <circle cx={tipX} cy={tipY} r={7} fill="#38bdf8" />
      <circle cx={r} cy={r} r={4} fill="#94a3b8" />
    </svg>
  );
}
