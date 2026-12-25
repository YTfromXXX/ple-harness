/** Placeholder for the two public key ids of a double signature. It never shows a logo and claims no partnership. */
export function KeyPairSlot({ signerKeyIds }: { signerKeyIds: string[] }) {
  const [a, b] = signerKeyIds;
  return (
    <div className="border rounded px-2 py-1 d-inline-flex gap-2 align-items-center" aria-label="public key ids">
      <code>Key_A {a ?? "—"}</code>
      <span aria-hidden="true">×</span>
      <code>Key_B {b ?? "—"}</code>
    </div>
  );
}
