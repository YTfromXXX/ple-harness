/** Multi-exposure blend ratio. The value and its label come from the server; without consent that label is DEMO. */
export function RingGauge({ value, label }: { value: number; label: string }) {
  const r = 28, c = 2 * Math.PI * r;
  return (
    <figure className="text-center m-0" aria-label={`blend ratio ${label}`}>
      <svg width="72" height="72" viewBox="0 0 72 72" role="img">
        <circle cx="36" cy="36" r={r} fill="none" stroke="currentColor" strokeOpacity="0.2" strokeWidth="6" />
        <circle cx="36" cy="36" r={r} fill="none" stroke="currentColor" strokeWidth="6" strokeDasharray={`${c * value} ${c}`} transform="rotate(-90 36 36)" />
      </svg>
      <figcaption className="small">{value.toFixed(2)} · {label}</figcaption>
    </figure>
  );
}
