import { gql, useQuery, useSubscription } from "@apollo/client";
import type { BmiTelemetryInput } from "./generated/schema-types";
import {
  CANDY, CHANNEL_DOCK, LUNA6_ASK, PACKAGE_OVERVIEW, RING_DEMO, RING_OPT_IN, SIGNATURE_BADGES, STREAM_BEATS, TITLE_CALL_BEAT, ZAP_CHANNEL,
  type CandyResult, type CandyVariables, type ChannelDockResult, type Luna6AskResult, type ZapChannelResult, type PackageOverviewResult, type RingDemoResult, type RingOptInResult, type SignatureBadgesResult,
  type StreamBeatsResult, type TitleCallBeatResult,
} from "./generated/operations";

export const usePackageOverview = () => useQuery<PackageOverviewResult>(gql(PACKAGE_OVERVIEW));
export const useSignatureBadges = () => useQuery<SignatureBadgesResult>(gql(SIGNATURE_BADGES));
export const useTitleCallBeat = (i: number) => useQuery<TitleCallBeatResult, { i: number }>(gql(TITLE_CALL_BEAT), { variables: { i } });
export const useStreamBeats = (i: number) => useSubscription<StreamBeatsResult, { i: number }>(gql(STREAM_BEATS), { variables: { i } });

/** The ring without consent is the server's fixed DEMO value. Only with consent is an input sent. */
export function useOverlayRing(consent: boolean, input?: Omit<BmiTelemetryInput, "consent">) {
  const demo = useQuery<RingDemoResult>(gql(RING_DEMO), { skip: consent });
  const optIn = useQuery<RingOptInResult, { in: BmiTelemetryInput }>(gql(RING_OPT_IN), { skip: !consent, variables: { in: { consent: true, ...input } } });
  return consent ? { ...optIn, ring: optIn.data?.overlayRing } : { ...demo, ring: demo.data?.overlayRing };
}

/** luna-6 search: offline answer from the local endpoint. Nothing is sent until the viewer types a question. */
export const useLuna6Ask = (q: string) => useQuery<Luna6AskResult, { q: string }>(gql(LUNA6_ASK), { variables: { q }, skip: q.trim() === "" });

/** candy: the optional provider route. The browser never holds a provider key; the server decides (AUTO = provider only if it has a key, else luna-6). */
export const useCandy = (q: string, mode: "AUTO" | "OFFLINE" | "PROVIDER" = "AUTO") =>
  useQuery<CandyResult, CandyVariables>(gql(CANDY), { variables: { q, mode }, skip: q.trim() === "" });

/** The channel dock (19 channels + door state of each). `offline` = luna-6: only ZZZ / AVAILABLE, gates still closed. */
export const useChannelDock = (offline: boolean) => useQuery<ChannelDockResult, { offline: boolean }>(gql(CHANNEL_DOCK), { variables: { offline } });
export const useZapChannel = (id: number, offline: boolean) => useQuery<ZapChannelResult, { id: number; offline: boolean }>(gql(ZAP_CHANNEL), { variables: { id, offline } });
