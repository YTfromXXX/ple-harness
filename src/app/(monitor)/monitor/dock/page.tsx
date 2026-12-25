import Link from "next/link";
// The door dock as one animated picture (public/monitor/dock.svg, made by ChartUI tools/render_dock_svg.py). A plain <img>: no script, no framework CSS in the picture.
export default function Dock() {
  return (
    <main className="container py-3">
      <p className="small mb-2"><Link href="/monitor">Interactive monitor</Link> · <Link href="/">Site</Link></p>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/monitor/dock.svg" alt="Channel door dock: 19 channels and the luna-6 slot with their door states (DEMO / PROVISIONAL)" width={920} height={560} className="img-fluid" />
      <p className="small text-secondary mt-2">DEMO / PROVISIONAL: simulated door states. Reduced-motion settings show the still picture.</p>
    </main>
  );
}
