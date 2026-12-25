import { useState } from "react";
import type { PackageOverviewResult } from "../generated/operations";

type Item = PackageOverviewResult["bookRack"][number];

/** Left: the list of BOOK items (scene keys). Right: script-side details of the selected item. The panel image slot is left empty on purpose
 *  (no artwork is bundled; only your own or licensed art may be placed there). */
export function TwoPaneViewer({ items }: { items: Item[] }) {
  const [sel, setSel] = useState(0);
  const cur = items[sel];
  return (
    <div className="row g-3">
      <div className="col-12 col-md-5">
        <div className="list-group">
          {items.map((it, i) => (
            <button key={it.id} className={`list-group-item list-group-item-action ${i === sel ? "active" : ""}`} onClick={() => setSel(i)}>
              {it.titlePersonaPair}
              {it.bubbleMass !== null && <span className="float-end small">mass {it.bubbleMass} (仮)</span>}
            </button>
          ))}
        </div>
      </div>
      <div className="col-12 col-md-7">
        {cur && (
          <div className="card">
            <div className="card-body">
              <h2 className="h6">{cur.title}</h2>
              <p className="small text-muted">{cur.isProvisional ? "仮 / provisional" : ""}</p>
              <ul className="small">
                {cur.assets.map((a) => (
                  <li key={a.path}><code>{a.kind}</code> {a.path} <span className="text-muted">({a.detail}; sha256 {a.sha256.slice(0, 12)}…)</span></li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
