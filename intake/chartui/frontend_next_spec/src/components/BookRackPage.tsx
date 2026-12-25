import { useState } from "react";
import { ApolloProvider } from "@apollo/client";
import { makeClient } from "../client";
import type { ChairMode } from "../constants";
import { useOverlayRing, usePackageOverview, useSignatureBadges, useZapChannel } from "../hooks";
import { ChannelDock } from "./ChannelDock";
import { FreeTierKeyField } from "./FreeTierKeyField";
import { KeyPairSlot } from "./KeyPairSlot";
import { Luna6Search } from "./Luna6Search";
import { ModeToggle } from "./ModeToggle";
import { RingGauge } from "./RingGauge";
import { Sig2Badge } from "./Sig2Badge";
import { TwoPaneViewer } from "./TwoPaneViewer";

function Inner({ mode, onMode }: { mode: ChairMode; onMode: (m: ChairMode) => void }) {
  const [consent, setConsent] = useState(false);          // biosignal opt-in is off by default
  const pkg = usePackageOverview();
  const sig = useSignatureBadges();
  const { ring } = useOverlayRing(consent);
  const [channel, setChannel] = useState(2);
  const zap = useZapChannel(channel, mode === "luna6");
  const paper = sig.data?.bookRack[0];
  return (
    <div className="container py-3">
      <div className="row g-3 align-items-center mb-3">
        <div className="col-12 col-md-4"><ModeToggle mode={mode} onChange={onMode} /></div>
        <div className="col-6 col-md-4">
          {paper && <><Sig2Badge status={paper.signatureStatus} /> <KeyPairSlot signerKeyIds={paper.signerKeyIds} /></>}
        </div>
        <div className="col-6 col-md-4 d-flex gap-3 align-items-center">
          {ring && <RingGauge value={ring.value} label={ring.label} />}
          <div className="form-check">
            <input className="form-check-input" type="checkbox" id="consent" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <label className="form-check-label small" htmlFor="consent">gaze opt-in (off = DEMO)</label>
          </div>
        </div>
      </div>
      {mode === "luna6" && <Luna6Search />}
      <div className="mb-3"><ChannelDock offline={mode === "luna6"} selected={channel} onZap={setChannel} /></div>
      {zap.data && (
        <div className="small mb-3">
          Ch.{zap.data.zapChannel.channelId} {zap.data.zapChannel.label} · {zap.data.zapChannel.doorState}
          {zap.data.zapChannel.doorReason && <span className="text-muted"> · {zap.data.zapChannel.doorReason}</span>}
          <ul className="mb-0">{zap.data.zapChannel.items.map((i) => <li key={i.id}>{i.titlePersonaPair} · {i.signatureStatus}</li>)}</ul>
        </div>
      )}
      <div className="mb-3"><FreeTierKeyField onKey={() => { /* hand the key to your own provider call here; this layer stores nothing */ }} /></div>
      {pkg.error && <div className="alert alert-danger">{pkg.error.message}</div>}
      {pkg.data && <TwoPaneViewer items={pkg.data.bookRack} />}
    </div>
  );
}

export function BookRackPage() {
  const [mode, setMode] = useState<ChairMode>("chair");
  return (
    <ApolloProvider client={makeClient(mode)} key={mode}>
      <Inner mode={mode} onMode={setMode} />
    </ApolloProvider>
  );
}
