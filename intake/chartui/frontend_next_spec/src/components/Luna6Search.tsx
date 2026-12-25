import { useState } from "react";
import { useLuna6Ask } from "../hooks";

/** Offline search box. The answer text is shown as received; it ends with the luna-6 footer line. */
export function Luna6Search() {
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const { data, error, loading } = useLuna6Ask(q);
  return (
    <div className="card mb-3">
      <div className="card-body">
        <form className="input-group mb-2" onSubmit={(e) => { e.preventDefault(); setQ(text); }}>
          <input className="form-control" value={text} onChange={(e) => setText(e.target.value)} placeholder="第7拍 山 / 失敗は数式で" aria-label="luna-6 search" />
          <button className="btn btn-outline-secondary" type="submit">search</button>
        </form>
        {loading && <div className="small">…</div>}
        {error && <div className="alert alert-danger py-1">{error.message}</div>}
        {data && <pre className="small mb-0" style={{ whiteSpace: "pre-wrap" }}>{data.luna6.text}</pre>}
      </div>
    </div>
  );
}
