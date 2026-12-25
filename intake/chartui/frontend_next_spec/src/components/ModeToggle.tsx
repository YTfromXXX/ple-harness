import { LUNA6_FOOTER, type ChairMode } from "../constants";

export function ModeToggle({ mode, onChange }: { mode: ChairMode; onChange: (m: ChairMode) => void }) {
  const offline = mode === "luna6";
  return (
    <div>
      <div className="form-check form-switch">
        <input className="form-check-input" type="checkbox" id="luna6" checked={offline} onChange={(e) => onChange(e.target.checked ? "luna6" : "chair")} />
        <label className="form-check-label" htmlFor="luna6">luna-6 offline mode</label>
      </div>
      {offline && <div className="alert alert-secondary py-1 my-1 small">{LUNA6_FOOTER}</div>}
    </div>
  );
}
