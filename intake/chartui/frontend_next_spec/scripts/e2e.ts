// End-to-end check of this layer against a running local luna-6 endpoint:
//   npx tsx scripts/e2e.ts http://127.0.0.1:8000/graphql
// It runs the generated operations through Apollo Client (HTTP link) and server-renders the badge, slot, ring and search components.
import { ApolloClient, HttpLink, InMemoryCache, gql } from "@apollo/client/core";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { CANDY, CHANNEL_DOCK, ZAP_CHANNEL, LUNA6_ASK, PACKAGE_OVERVIEW, RING_DEMO, RING_OPT_IN, SIGNATURE_BADGES, TITLE_CALL_BEAT } from "../src/generated/operations";
import { LUNA6_FOOTER } from "../src/constants";
import { KeyPairSlot } from "../src/components/KeyPairSlot";
import { RingGauge } from "../src/components/RingGauge";
import { Sig2Badge } from "../src/components/Sig2Badge";

const uri = process.argv[2] ?? "http://127.0.0.1:8000/graphql";
const client = new ApolloClient({ link: new HttpLink({ uri, fetch }), cache: new InMemoryCache(), defaultOptions: { query: { fetchPolicy: "no-cache" } } });
const out: Record<string, unknown> = {};
const check = (name: string, ok: boolean, detail?: unknown) => { out[name] = ok ? "ok" : { FAILED: detail }; if (!ok) process.exitCode = 1; };

async function main() {
  const badges = await client.query({ query: gql(SIGNATURE_BADGES) });
  const paper = badges.data.bookRack[0];
  check("sig_status_unsigned", paper.signatureStatus === "UNSIGNED" && paper.signerKeyIds.length === 0, paper);
  const badgeHtml = renderToStaticMarkup(createElement(Sig2Badge, { status: paper.signatureStatus }));
  check("badge_reads_provisional_demo", badgeHtml.includes("PROVISIONAL / DEMO") && !badgeHtml.includes("DUAL_SIGNED"), badgeHtml);
  const slotHtml = renderToStaticMarkup(createElement(KeyPairSlot, { signerKeyIds: paper.signerKeyIds }));
  check("key_pair_slot_placeholders", slotHtml.includes("Key_A —") && slotHtml.includes("Key_B —"), slotHtml);

  const pkg = await client.query({ query: gql(PACKAGE_OVERVIEW) });
  const film = pkg.data.bookRack.find((i: { id: string }) => i.id === "film:package");
  check("book_rack_package", !!film && film.assets.length === 9 && film.assets.every((a: { sha256: string }) => a.sha256.length === 64), film);

  const ring = (await client.query({ query: gql(RING_DEMO) })).data.overlayRing;
  check("ring_is_demo_without_consent", ring.label === "DEMO" && ring.value === 0.5, ring);
  check("ring_html_shows_demo", renderToStaticMarkup(createElement(RingGauge, { value: ring.value, label: ring.label })).includes("DEMO"));
  const opt = (await client.query({ query: gql(RING_OPT_IN), variables: { in: { consent: true } } })).data;
  check("ring_opt_in_is_labelled", opt.overlayRing.label.startsWith("OPT-IN") && opt.bmiPresentation.storedRaw === false, opt);

  const shapes: string[] = [];
  for (const i of [5, 6, 7]) {
    const f = (await client.query({ query: gql(TITLE_CALL_BEAT), variables: { i } })).data.fikuBeat;
    shapes.push(`${f.beatIndex}:${f.shape}:${f.bpm}:${f.unitySeats.length}`);
  }
  check("beats_5_to_7", shapes.join(",") === "5:SPIRAL:123:20,6:KNOT:132:20,7:MOUNTAIN:140:20", shapes);

  const ask = (await client.query({ query: gql(LUNA6_ASK), variables: { q: "第7拍 山" } })).data.luna6;
  const lines = ask.text.trim().split("\n");
  check("luna6_footer_last", lines[lines.length - 1] === LUNA6_FOOTER && ask.network === false && ask.mode === "luna-6" && ask.noSource === false, lines.slice(-2));
  const none = (await client.query({ query: gql(LUNA6_ASK), variables: { q: "zzzz qqqq" } })).data.luna6;
  check("luna6_no_source", none.noSource === true && none.text.trim().endsWith(LUNA6_FOOTER), none.text);
  const cand = (await client.query({ query: gql(CANDY), variables: { q: "第7拍 山", mode: "AUTO" } })).data.candy;
  check("candy_auto_without_key_is_luna6", cand.mode === "luna-6" && cand.network === false && cand.text.trim().endsWith(LUNA6_FOOTER), cand);
  const dock = (await client.query({ query: gql(CHANNEL_DOCK), variables: { offline: false } })).data.channelDock;
  const state = (n: number) => dock[n - 1].doorState;
  check("dock_19_channels_with_door_states", dock.length === 19 && state(2) === "AVAILABLE" && state(5) === "ZZZ" && state(17) === "NO_ENTRY", dock.map((c: { doorState: string }) => c.doorState));
  const z17 = (await client.query({ query: gql(ZAP_CHANNEL), variables: { id: 17, offline: true } })).data.zapChannel;
  check("closed_gate_stays_closed_offline", z17.doorState === "NO_ENTRY" && z17.items.length === 0, z17);
  const z2 = (await client.query({ query: gql(ZAP_CHANNEL), variables: { id: 2, offline: true } })).data.zapChannel;
  check("offline_zap_returns_available_items", z2.doorState === "AVAILABLE" && z2.items.length === 1 && z2.items[0].signatureStatus === "UNSIGNED", z2);
  console.log(JSON.stringify(out, null, 1));
}
main().catch((e) => { console.error(e); process.exit(1); });
