import { useState } from "react";

/** Optional field for a user's own free-tier API key. The key lives only in this component's memory:
 *  it is never written to any browser storage, cookie or file, never logged, and never sent anywhere by this layer.
 *  A page reload clears it. The parent receives it only through `onKey` and should hand it straight to the provider call it makes. */
export function FreeTierKeyField({ onKey }: { onKey: (key: string | null) => void }) {
  const [value, setValue] = useState("");
  return (
    <form className="input-group input-group-sm" autoComplete="off" onSubmit={(e) => { e.preventDefault(); onKey(value || null); }}>
      <input className="form-control" type="password" autoComplete="off" spellCheck={false} value={value} placeholder="your own free-tier key (kept in memory only)"
             aria-label="free-tier API key" onChange={(e) => setValue(e.target.value)} />
      <button className="btn btn-outline-secondary" type="submit">use</button>
      <button className="btn btn-outline-secondary" type="button" onClick={() => { setValue(""); onKey(null); }}>clear</button>
    </form>
  );
}
