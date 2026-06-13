export const GRAVITY = 9.80665;

export function kphToMs(kph: number): number {
  return kph / 3.6;
}

/** Lateral acceleration in g: a_y = V^2 / R. */
export function lateralG(vehicleSpeedKph: number, radiusM: number): number {
  if (radiusM <= 0) return 0;
  const v = kphToMs(vehicleSpeedKph);
  return (v * v) / radiusM / GRAVITY;
}
