import type { SignatureVerification } from "../generated/schema-types";
import { PROVISIONAL_LABEL } from "../constants";

/** Anything short of two valid signers reads PROVISIONAL / DEMO; the exact status stays in the tooltip. */
export function Sig2Badge({ status }: { status: SignatureVerification }) {
  if (status === "NOT_APPLICABLE") return null;
  const dual = status === "DUAL_SIGNED";
  return (
    <span className={`badge ${dual ? "text-bg-success" : "text-bg-warning"}`} title={`status: ${status}`}>
      Sig2 · {dual ? "DUAL_SIGNED" : PROVISIONAL_LABEL}
    </span>
  );
}
