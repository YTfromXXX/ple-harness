import type { ChannelDoorState } from "../generated/schema-types";
import { useChannelDock } from "../hooks";

const HANGER: Record<ChannelDoorState, { text: string; cls: string }> = {
  AVAILABLE: { text: "AVAILABLE", cls: "btn-outline-success" },
  NO_ENTRY: { text: "NO ENTRY", cls: "btn-outline-danger" },
  DO_NOT_DISTURB: { text: "DO NOT DISTURB", cls: "btn-outline-warning" },
  ZZZ: { text: "ZZZ", cls: "btn-outline-secondary" },
};

/** Bottom dock: channels 1..19, each with its door-hanger state. Only an AVAILABLE or DO_NOT_DISTURB channel can be entered. */
export function ChannelDock({ offline, selected, onZap }: { offline: boolean; selected: number; onZap: (id: number) => void }) {
  const { data, error } = useChannelDock(offline);
  if (error) return <div className="alert alert-danger py-1">{error.message}</div>;
  return (
    <div className="d-flex flex-wrap gap-1" role="toolbar" aria-label="channel dock">
      {data?.channelDock.map((c) => {
        const h = HANGER[c.doorState];
        const enterable = c.doorState === "AVAILABLE" || c.doorState === "DO_NOT_DISTURB";
        return (
          <button key={c.channelId} type="button" className={`btn btn-sm ${h.cls} ${selected === c.channelId ? "active" : ""}`}
                  title={`${c.label} · ${h.text}${c.doorReason ? " · " + c.doorReason : ""}`} disabled={!enterable} onClick={() => onZap(c.channelId)}>
            {c.channelId}<span className="visually-hidden"> {h.text}</span>
          </button>
        );
      })}
    </div>
  );
}
