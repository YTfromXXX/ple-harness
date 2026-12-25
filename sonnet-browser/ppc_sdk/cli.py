"""``python -m ppc_sdk`` — PPC game launcher and story-pack tooling.

    python -m ppc_sdk                       launcher: pick an installed pack and chapter
    python -m ppc_sdk items                 list weapon-command items
    python -m ppc_sdk loadout ceo [--phase meeting] [--json]   show a role loadout and its codes
    python -m ppc_sdk fields [--js|--list]  four-form field layouts as JSON, fields.data.js, or names
    python -m ppc_sdk lvsize [--json|--qasm] [--inputs DIR]   field C cable sizing (32 feeders)
    python -m ppc_sdk campus [--ifc OUT.ifc]  shared campus & wetland buffer check, IFC4 export
    python -m ppc_sdk cooling [--bench|--run SECONDS] [--json]   field D coolers and game loop
    python -m ppc_sdk roofdeck [--json]     field A roof deck (21 + 10 snow inputs)
    python -m ppc_sdk towerlcc [--json]     field D cooling-tower 25-year LCC (50 inputs)
    python -m ppc_sdk iqpar [--json]        IQ Par: crew pay rules and ad budget split
    python -m ppc_sdk iqpar --card [--out FILE]   enter a scorecard, one hole per table (ppcinput/1)
    python -m ppc_sdk qpu-pass [--out FILE] [--seat A=ibm_marrakesh ...]   pick pass seats (ppcinput/1)
    python -m ppc_sdk input [FILE] [--json|--ad]   check a ppcinput/1 document (IQ Par + QPU Pop Pass)
    python -m ppc_sdk qpu-check SNAPSHOT [--input FILE] [--apply OUT] [--retire-missing] [--json]   live check of seats
    python -m ppc_sdk output [FILE] --format qpu-json|qpu-csv|scorecard-csv|board|fields-js [--internal] [--out FILE]
    python -m ppc_sdk keygen --out DIR      new Ed25519 signing key (prints public key)
    python -m ppc_sdk build SRC --key PEM --out FILE.ppcpack
    python -m ppc_sdk verify FILE
    python -m ppc_sdk play FILE [--chapter ID] [--phase action|meeting|update] [--json]
    python -m ppc_sdk fetch --server URL    download + verify packs from a PinkPop server

Trusted signer keys come from --trust, $PPC_TRUSTED_KEYS (comma-separated)
and ~/.config/pinkpop/ppc_trusted_keys (one hex key per line).
Installed packs live in $PPC_PACKS_DIR or ~/.local/share/pinkpop/ppc_packs.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Sequence

from ppc_sdk import SDK_VERSION
from ppc_sdk.adapters import default_registry
from ppc_sdk.codes import CodeError, Phase, parse
from ppc_sdk.items import builtin_catalog
from ppc_sdk.loadouts import get_loadout
from ppc_sdk.runtime import apply_codes
from ppc_sdk.storypack import (
    MAX_TOTAL_BYTES, PackError, StoryPack, build_pack, generate_private_key,
    load_pack, load_pack_file, load_private_key, private_key_pem, public_key_hex,
)

PHASES = {"action": Phase.ACTION_PHASE, "meeting": Phase.MEETING_PHASE,
          "update": Phase.UPDATE_CLIENT_ROLE_STATE}


def packs_home() -> Path:
    return Path(os.getenv("PPC_PACKS_DIR", Path.home() / ".local/share/pinkpop/ppc_packs"))


def trusted_keys(extra: Sequence[str] = ()) -> set[str]:
    keys = {k.strip().lower() for k in extra if k.strip()}
    keys |= {k.strip().lower() for k in os.getenv("PPC_TRUSTED_KEYS", "").split(",") if k.strip()}
    conf = Path.home() / ".config/pinkpop/ppc_trusted_keys"
    if conf.is_file():
        keys |= {ln.strip().lower() for ln in conf.read_text().splitlines()
                 if ln.strip() and not ln.startswith("#")}
    return keys


# ── commands ──────────────────────────────────────────────────────────────────

def cmd_items(_args) -> int:
    for item in builtin_catalog():
        print(f"{item.index:04X}  {item.item_id:<14} {item.name_ja}  "
              f"[{item.category.value}, {item.asset.texture_px}px, ≤{item.asset.triangle_budget:,} tris]")
        for i, action in enumerate(item.actions):
            params = ", ".join(f"{p.name}={p.minimum}..{p.maximum}" for p in action.params)
            print(f"        {i:02X} {action.action_id:<16} {action.name_ja}" + (f"  ({params})" if params else ""))
    return 0


def cmd_loadout(args) -> int:
    loadout = get_loadout(args.name)
    result = loadout.apply(PHASES[args.phase])
    payload = default_registry().for_session("ppc-native", online=True).deliver(result.wheel, result.events)
    if args.json:
        print(json.dumps({"role": loadout.role, "title": loadout.title_ja, "codes": loadout.codes,
                          **payload}, ensure_ascii=False, indent=2))
        return 0
    catalog = builtin_catalog()
    print(f"■ {loadout.title_ja}  ({loadout.role} / {PHASES[args.phase].name})\n")
    for cmd in payload["commands"]:
        params = " ".join(f"{k}={v}" for k, v in cmd["params"].items())
        print(f"   [{cmd['slot']}] {catalog.get(cmd['item']).name_ja} → {cmd['action']} {params}")
    print("\n  コード:\n" + "\n".join("   " + ln for ln in loadout.codes.splitlines()))
    return 0


def cmd_fields(args) -> int:
    from ppc_sdk.fields import fields_data_js, fields_json, fields_listing
    if args.list:
        sys.stdout.write(fields_listing())
    else:
        sys.stdout.write(fields_data_js() if args.js else fields_json() + "\n")
    return 0


def cmd_lvsize(args) -> int:
    from ppc_sdk.lvsizing import DATA_DIR, FeederNetwork, size_design
    design = size_design(Path(args.inputs) if args.inputs else DATA_DIR)
    if args.json:
        print(json.dumps(design.to_dict(), ensure_ascii=False, indent=2))
        return 0 if design.ok else 1
    if args.qasm:
        sys.stdout.write(FeederNetwork(design).to_qasm())
        return 0
    print(f"■ {design.switchboard['name_ja']}  入力 {len(design.input_files)} ファイル  "
          f"フィーダー {len(design.feeders)}  分岐回路 {design.branch_count}\n")
    print("  #  feeder             kW   Ib(A)    In  cable        L(m)    VD%  +branch%  判定")
    section = None
    for f in design.feeders:
        if f.section != section:
            section = f.section
            sec = next(s for s in design.switchboard["sections"] if s["id"] == section)
            print(f"  ── {section} {sec['name_ja']}")
        cable = f"{f.runs}x{f.mm2:g}mm²" if f.runs > 1 else f"{f.mm2:g}mm²"
        link = f"  → D:{f.link['tag']}" if f.link else ""
        if f.upgraded_from:
            link += f"  ↑増強 {f.upgraded_from['mm2']:g}→{f.mm2:g}mm²（{f.upgraded_from['for_option']}）"
        print(f"  {f.index:>2} {f.feeder_id:<15} {f.kw:>6.1f} {f.ib_a:>7.1f} {f.in_a:>5}  {cable:<10} "
              f"{f.length_m:>6.1f} {f.vd_pct:>6.2f} {f.worst_total_vd_pct:>8.2f}  "
              f"{'OK' if f.ok else 'NG'}{link}")
    print(f"\n  需要 {design.demand_kw:.0f} kW → {design.msb_current_a:.0f} A / 受電 "
          f"{design.switchboard['incomer_a']} A   判定 {'OK' if design.ok else 'NG'}")
    return 0 if design.ok else 1


def cmd_campus(args) -> int:
    from ppc_sdk.campus import buffer_crossings, export_ifc, load_campus, validate
    c = load_campus()
    problems = validate(c)
    if args.ifc:
        Path(args.ifc).write_text(export_ifc(c), encoding="utf-8")
        print(f"wrote {args.ifc}")
    print(f"■ {c.site['name']}  {c.site['size_m'][0]} x {c.site['size_m'][1]} m  標高 {c.site['ref_elevation_m']} m")
    print(f"  湿地バッファ {c.buffer_m:g} m  違反 {len(problems)}  バッファ横断回廊 {len(buffer_crossings(c))}")
    for p in problems:
        print("  ! " + p)
    for z in c.zones:
        print(f"  [{z['field']}] {z['name']:<16} {z['kind']:<8} rect {z['rect']}")
    print(f"  MENTE メンバー {len(c.members)}  回廊 {len(c.corridors)}")
    return 1 if problems else 0


def cmd_cooling(args) -> int:
    from ppc_sdk.coolingloop import CoolingPlant
    from ppc_sdk.keycooler import benchmark, measure_ns_per_event
    if args.run:
        rows = CoolingPlant().run(args.run)
        if args.json:
            print(json.dumps(rows[-1], ensure_ascii=False, indent=2))
            return 0
        print("    t(s)   T(℃)   heat kW  cap kW  demand  QWERTY on/backlog  AZERTY on/backlog")
        step = max(1, len(rows) // 12)
        for r in rows[::step] + ([rows[-1]] if (len(rows) - 1) % step else []):
            q, a = r["coolers"]["cooler_qwerty"], r["coolers"]["cooler_azerty"]
            print(f"  {r['t']:>6.1f} {r['temp_c']:>6.2f} {r['heat_kw']:>9.1f} {r['capacity_kw']:>7.1f} "
                  f"{r['cooling_demand']:>7.2f}   {q['cells_on']:>3} / {q['backlog']:<3}          "
                  f"{a['cells_on']:>3} / {a['backlog']:<3}")
        return 0
    rows = benchmark()
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    print("  layout  space  ratio  bytes(map+ring) lines  board m    face m²  cap kW  EER   events ticks")
    for r in rows:
        print(f"  {r['layout']:<7} {r['space_u']:>5.2f} {r['space_ratio']:>6.2f}  {r['keymap_bytes']:>4}+{r['ring_bytes']:<4}"
              f"        {r['cache_lines']:>3}  {r['board_m'][0]:>4.1f}x{r['board_m'][1]:<4.1f} {r['face_m2']:>7.2f} "
              f"{r['capacity_kw']:>7.1f} {r['eer']:>5.1f} {r['events_full_on']:>6} {r['ticks_full_on']:>5}")
    ns = {lay: measure_ns_per_event(lay) for lay in ("qwerty", "azerty")}
    print(f"\n  Python 実測（この環境）: QWERTY {ns['qwerty']:.0f} ns/event, AZERTY {ns['azerty']:.0f} ns/event")
    return 0


def cmd_roofdeck(args) -> int:
    from ppc_sdk.roofdeck import design_roof
    rd = design_roof()
    if args.json:
        print(json.dumps({**rd.summary(), "members": [
            {"id": m.member_id, "kind": m.kind, "section": m.section, "m_ed": m.m_ed_knm, "m_rd": m.m_rd_knm,
             "v_ed": m.v_ed_kn, "v_rd": m.v_rd_kn, "defl_mm": m.defl_mm, "util": round(m.utilisation, 3)}
            for m in rd.joists + rd.girders]}, ensure_ascii=False, indent=2))
        return 0 if rd.ok else 1
    print(f"■ 屋根デッキ  入力 {len(rd.files)} + 雪 {len(rd.snow_files)}  sk {rd.sk:g} kPa")
    print(f"  デッキ {rd.deck['id']}  留付 {rd.pattern}  圧力 {rd.deck_pressure_kpa:g}/{rd.deck_capacity_kpa:g} kPa"
          f"  せん断 {rd.shear_demand_kn_m:g}/{rd.shear_capacity_kn_m:g} kN/m  弦材 {rd.chord_kn:g} kN")
    print("  member          section  M_Ed/M_Rd kNm     V_Ed/V_Rd kN    δ/limit mm   util")
    for m in rd.joists + rd.girders:
        print(f"  {m.member_id:<15} {m.section:<8} {m.m_ed_knm:>6.1f}/{m.m_rd_knm:<7.1f} {m.v_ed_kn:>6.1f}/{m.v_rd_kn:<7.1f}"
              f" {m.defl_mm:>5.1f}/{m.defl_limit_mm:<5.1f} {m.utilisation:>6.2f}")
    g = rd.generator
    print(f"\n  発電装置見立て: 落差 {g['head_m']:g} m × 効率 {g['efficiency']:g} → 1シーズン {g['season_kwh']} kWh"
          f"  (" + ", ".join(f"{x['month']}月 {x['kwh']}" for x in g["monthly"]) + ")")
    print(f"  判定 {'OK' if rd.ok else 'NG'}")
    return 0 if rd.ok else 1


def _emit(doc: dict, raw: dict, out: str | None) -> int:
    from ppc_sdk.inputs import ad_view
    if out:
        Path(out).write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  → {out} に保存（python -m ppc_sdk input {out} で再確認できます）")
    print(json.dumps(ad_view(doc), ensure_ascii=False, indent=2))
    return 0


def cmd_iqpar(args) -> int:
    if args.card:
        from ppc_sdk.inputdevice import prompt_iqpar
        print("■ IQ Par スコアカード入力 — 東南西北の4卓に1ホールずつ")
        r = prompt_iqpar(input, print)
        extra = {"pattern": args.pattern} if args.pattern else None
        return _emit(r.deal("cli", extra), r.raw("cli", extra), args.out)
    from ppc_sdk.iqpar import simulate
    r = simulate()
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0
    print(f"■ IQ Par  入力 {r['files']} ファイル  最低賃金 {r['min_wage_jpy_per_h']:,} 円/時（仮定）")
    for c in r["crews"]:
        lo, hi = c["budget_jpy"]
        print(f"  {c['name_ja']}  {c['hours']:g} 時間  原資 {c['total_pay_jpy']:,} 円  予算 {lo:,}〜{hi:,} 円"
              + ("  ! 原資が予算超過" if c["pool_over_budget"] else ""))
        for rid, t in c["pay"].items():
            cells = "  ".join(f"{x['id']}({x['label']}) {x['pay_jpy']:,}円/{x['hourly_jpy']:,}" for x in t["rows"])
            flags = ("" if t["within_budget"] else " 予算超過") + ("" if t["min_wage_ok"] else " 最低賃金未満")
            print(f"    {rid:<7} 計 {t['total_jpy']:>6,} 円  {cells}{'  !' + flags if flags else ''}")
    fits = [f"{f['members']}名×{f['hours']:g}h" for f in r["feasibility"] if f["fits"]]
    print(f"  予算 {r['budget_max_jpy']:,} 円で最低賃金を守れる編成: {', '.join(fits)}")
    a = r["ads"]
    print(f"■ 広告 {a['budget_jpy']:,} 円  目標ROAS {a['target_roas']}  → 登録 {a['signups']} 件  "
          f"CPA {a['cpa_jpy']:,} 円 / Par {a['par_cpa_jpy']:,} 円 = {a['label']}  ROAS {a['roas']}")
    for t in a["tiers"]:
        print(f"    {t['name_ja']}: {t['spend_jpy']:,} 円（{t['share']:.0%}） 登録 {t['signups']} 件  "
              f"CPA {t['cpa_jpy']:,} / Par {t['par_cpa_jpy']:,} = {t['label']}")
    return 0


def cmd_input(args) -> int:
    from ppc_sdk.inputs import DATA, InputError, ad_view, load
    path = args.file or DATA / "inputs" / "sample_input.json"
    try:
        r = load(path)
    except (InputError, OSError) as e:
        for p, m in getattr(e, "errors", [("", str(e))]):
            print(f"  ✗ {p or '/'}: {m}", file=sys.stderr)
        return 1
    if args.json or args.ad:
        print(json.dumps(ad_view(r) if args.ad else r, ensure_ascii=False, indent=2))
        return 0
    print(f"■ ppcinput/1  {path}  入力装置 {r['source'].get('device')}")
    if "iqpar" in r:
        q = r["iqpar"]
        for h in q["scorecard"]:
            print(f"  HOLE {h['hole']}  {h['field']:<10} {h['task_ja']}  Par {h['par']} / {h['strokes']} 打  {h['label']} {h['diff']:+d}")
        t = q["total"]
        print(f"  TOTAL {t['strokes']} / PAR {t['par']}  {t['diff']:+d}" + (f"  （班: {q['pattern']}）" if q.get("pattern") else ""))
    if "qpu_pass" in r:
        q = r["qpu_pass"]
        print(f"  QPU Pop Pass  ROUND {q['round']:02d}")
        for s in q["seats"]:
            game = f"  ゲーム設定 {s['game_qubits']}q" if s["qubits_override"] else ""
            print(f"    SEAT {s['seat']}  {s['backend']:<15} {s['processor']} {s['qubits']}q  {s['status']}/{s['pass_kind']}{game}")
    return 0


def cmd_output(args) -> int:
    from ppc_sdk import outputs
    from ppc_sdk.inputs import DATA, InputError, load
    path = args.file or DATA / "inputs" / "sample_input.json"
    try:
        doc = load(path)
    except (InputError, OSError) as e:
        print(f"  ✗ {e}", file=sys.stderr)
        return 1
    fmt = args.format
    if args.internal and fmt not in ("qpu-json", "qpu-csv"):
        print("  ✗ --internal is only for qpu-json / qpu-csv", file=sys.stderr)
        return 2
    try:
        if fmt in ("qpu-json", "qpu-csv"):
            rows = outputs.qpu_rows(doc, public=not args.internal)
            text = outputs.to_csv(rows) if fmt == "qpu-csv" else json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
        elif fmt == "scorecard-csv":
            text = outputs.to_csv(outputs.scorecard_rows(doc))
        elif fmt == "board":
            text = outputs.pass_board(doc)
        else:
            text = outputs.fields_data_js(doc)
    except ValueError as e:
        print(f"  ✗ {e}", file=sys.stderr)
        return 1
    if not text:
        print(f"  ✗ {path} has nothing for {fmt}", file=sys.stderr)
        return 1
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"  → {args.out}（{fmt}）")
    else:
        sys.stdout.write(text)
    return 0


def cmd_qpu_check(args) -> int:
    from ppc_sdk.inputs import DATA, InputError, validate
    from ppc_sdk.livecheck import SnapshotError, load_snapshot, reconcile
    path = args.input or DATA / "inputs" / "sample_input.json"
    try:
        snap = load_snapshot(args.snapshot)
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        validate(raw)
        r = reconcile(raw, snap, retire_missing=args.retire_missing)
        validate(r["updated"])
    except (SnapshotError, InputError, OSError, json.JSONDecodeError) as e:
        print(f"  ✗ {e}", file=sys.stderr)
        return 1
    if args.apply:
        Path(args.apply).write_text(json.dumps(r["updated"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({k: v for k, v in r.items() if k != "updated"}, ensure_ascii=False, indent=2))
    else:
        ja = {"operational": "稼働中", "maintenance": "停止中（メンテナンス）", "not_listed": "一覧になし"}
        print(f"■ 実機照合  スナップショット {r['taken_at'] or '日時不明'}")
        for x in r["seats"]:
            mis = f"  ! 公表値 {x['published_qubits']}q と実機 {x['live_qubits']}q が不一致" if x.get("registry_mismatch") else ""
            print(f"  SEAT {x['seat']}  {x['backend']:<15} {ja[x['finding']]:<14} {x['before']} → {x['after']}{mis}")
        if any(x["finding"] == "not_listed" for x in r["seats"]) and not args.retire_missing:
            print("  一覧にない座席は verify のまま。このインスタンスのプラン外の可能性があるため、"
                  "退役と確認できたら --retire-missing を付けて再実行してください。")
        if r["round_02_candidates"]:
            print(f"  ROUND 02 候補: {', '.join(r['round_02_candidates'])}"
                  + (f"（未登録: {', '.join(r['unregistered'])} → data/qpu に公表値を追加）" if r["unregistered"] else ""))
        if args.apply:
            print(f"  → {args.apply}（python -m ppc_sdk output {args.apply} --format board でボード再生成）")
    return 0


def cmd_qpu_pass(args) -> int:
    from ppc_sdk.inputdevice import Discard, Roulette, prompt_pass
    from ppc_sdk.inputs import InputError, published_backends
    backends = list(published_backends())
    if args.seat:
        r = Roulette.for_game("qpu_pass")
        for spec in args.seat:
            seat, _, rest = spec.partition("=")
            backend, _, game = rest.partition(":")
            tile = {"backend": backend, "status": args.status}
            if game:
                tile["game_qubits"] = int(game) if game.isdigit() else game
            for msg in r.discard(Discard(seat, tile)):
                print(f"  ✗ キャディ: SEAT {seat}: {msg}", file=sys.stderr)
                return 1
    else:
        print("■ QPU Pop Pass 座席選択 — 4卓に1座席ずつ")
        r = prompt_pass(input, print, backends)
    try:
        doc = r.deal("cli")
    except InputError as e:
        print(f"  ✗ {e}", file=sys.stderr)
        return 1
    return _emit(doc, r.raw("cli"), args.out)


def cmd_towerlcc(args) -> int:
    from ppc_sdk.towerlcc import evaluate
    r = evaluate()
    if args.json:
        print(json.dumps({**r, "options": [vars(o) for o in r["options"]]}, ensure_ascii=False, indent=2))
        return 0
    print(f"■ 冷却塔 {r['period_years']}年 LCC  入力 {r['files']} ファイル  割引率 {r['discount_rate']:.0%}"
          f"  ピーク冷却 {r['peak_cooling_kw']} kW（フィールドD）")
    for o in r["options"]:
        bd = o.breakdown
        up = f"（うち C 幹線増強 ¥{bd['c_upgrade']:,}）" if bd["c_upgrade"] else ""
        print(f"  {o.name:<18} NPV ¥{o.npv_jpy:>13,}   初期 ¥{bd['capex+install']:,}{up}  電力 ¥{bd['energy']:,}"
              f"  水 ¥{bd['water']:,}  保守 ¥{bd['maintenance']:,}  部品 ¥{bd['components']:,}"
              + ("" if o.c_feeder_ok else f"   ! 塔動力 {o.fan_kw_total:g} kW > C 幹線 {r['c_fan_feeder_kw']:g} kW"))
    print(f"  推奨（最安）: {r['recommended']}")
    if r["selected"] != r["recommended"]:
        print(f"  採用: {r['selected']}（最安比 +¥{r['selected_premium_jpy']:,}、C 幹線 "
              + ("適合" if r["selected_c_feeder_ok"] else "不足") + "）")
    return 0


def cmd_keygen(args) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pem_path = out / "ppc-signing-key.pem"
    if pem_path.exists():
        print(f"refusing to overwrite {pem_path}", file=sys.stderr)
        return 1
    key = generate_private_key()
    fd = os.open(pem_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(private_key_pem(key))
    (out / "ppc-signing-key.pub").write_text(public_key_hex(key) + "\n")
    print(f"private key: {pem_path}  (keep it offline; never commit it)")
    print(f"public key:  {public_key_hex(key)}")
    return 0


def cmd_build(args) -> int:
    key = load_private_key(Path(args.key).read_bytes())
    path = build_pack(Path(args.source), key, Path(args.out))
    print(f"built {path}  signer {public_key_hex(key)}")
    return 0


def _load(path: str, trust: Sequence[str]) -> StoryPack:
    return load_pack_file(Path(path), trusted_keys(trust))


def cmd_verify(args) -> int:
    pack = _load(args.file, args.trust)
    print(f"OK  {pack.pack_id} {pack.version}  「{pack.title}」  chapters: "
          + ", ".join(c.chapter_id for c in pack.chapters))
    print(f"    signer {pack.signer}\n    sha256 {pack.sha256}")
    return 0


def play_chapter(pack: StoryPack, chapter_id: str | None, phase: Phase) -> dict:
    chapter = pack.chapter(chapter_id) if chapter_id else pack.chapters[0]
    result = apply_codes(parse(chapter.codes), builtin_catalog(), phase)
    payload = default_registry().for_session("ppc-native", online=True).deliver(result.wheel, result.events)
    return {"pack": pack.pack_id, "version": pack.version, "chapter": chapter.chapter_id,
            "title": chapter.title, "story": chapter.story, "phase": phase.name,
            "skipped_lines": result.skipped_lines, **payload}


def _print_play(view: dict) -> None:
    catalog = builtin_catalog()
    print(f"\n■ {view['title']}  ({view['pack']} {view['version']} / {view['phase']})\n")
    print(f"  {view['story']}\n")
    print("  武器コマンド:")
    for cmd in view["commands"]:
        item = catalog.get(cmd["item"])
        params = " ".join(f"{k}={v}" for k, v in cmd["params"].items())
        print(f"   [{cmd['slot']}] {item.name_ja} → {cmd['action'] or '—'} {params}")
    if view["story_events"]:
        print(f"  ストーリーイベント: {view['story_events']}")


def cmd_play(args) -> int:
    view = play_chapter(_load(args.file, args.trust), args.chapter, PHASES[args.phase])
    if args.json:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        _print_play(view)
    return 0


def _check_server_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https":
        return url.rstrip("/")
    host = parts.hostname or ""
    try:
        loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if parts.scheme == "http" and loopback:
        return url.rstrip("/")
    raise PackError("server must be https://, or http:// on loopback")


def _get(url: str, limit: int) -> bytes:
    with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310 - scheme checked
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise PackError(f"response from {url} exceeds {limit} bytes")
    return data


def cmd_fetch(args) -> int:
    base = _check_server_url(args.server)
    keys = trusted_keys(args.trust)
    listing = json.loads(_get(f"{base}/api/v1/ppc/packs", 1024 * 1024))
    dest = Path(args.dest) if args.dest else packs_home()
    dest.mkdir(parents=True, exist_ok=True)
    for summary in listing.get("packs", []):
        pid = urllib.parse.quote(str(summary["pack_id"]), safe="")
        data = _get(f"{base}/api/v1/ppc/packs/{pid}/download", MAX_TOTAL_BYTES)
        pack = load_pack(data, keys)                    # client-side verification
        target = dest / f"{pack.pack_id}-{pack.version}.ppcpack"
        target.write_bytes(data)
        print(f"installed {target.name}  「{pack.title}」")
    return 0


def cmd_launcher(args) -> int:
    keys = trusted_keys(getattr(args, "trust", ()))
    home = packs_home()
    packs: list[StoryPack] = []
    for path in sorted(home.glob("*.ppcpack")) if home.is_dir() else []:
        try:
            packs.append(load_pack_file(path, keys))
        except PackError as exc:
            print(f"  ! {path.name}: {exc}", file=sys.stderr)
    print(f"PPC ゲームランチャー  (SDK {SDK_VERSION})   {home}")
    if not packs:
        print("インストール済みのストーリーパックがありません。"
              "`python -m ppc_sdk fetch --server URL` で取得してください。")
        return 0
    for i, pack in enumerate(packs, 1):
        print(f"  {i}. {pack.title}  ({pack.pack_id} {pack.version})")
    choice = input("パック番号 > ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(packs):
        print("中止しました")
        return 1
    pack = packs[int(choice) - 1]
    for i, c in enumerate(pack.chapters, 1):
        print(f"  {i}. {c.title}")
    choice = input("章番号 > ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(pack.chapters):
        print("中止しました")
        return 1
    _print_play(play_chapter(pack, pack.chapters[int(choice) - 1].chapter_id, Phase.ACTION_PHASE))
    return 0


def cmd_pass_login(args) -> int:
    import time
    from . import passlogin
    from .inputs import load
    doc = load(args.file or str(Path(__file__).parent / "data" / "inputs" / "sample_input.json"))
    now = int(time.time())
    if args.action == "issue":
        secret = passlogin.secret_from_env()
        for t in passlogin.issue(doc, args.channel, secret, now):
            print(f"{t['seat']}  {t['backend']:<16} {passlogin.entry_url(t['ticket'], args.channel, args.host)}")
        return 0
    rows = passlogin.simulate(doc, now)   # throwaway secret: these tickets open nothing
    if args.js:
        Path(args.js).write_text("// generated by: python -m ppc_sdk pass-login simulate --js; tickets use a "
                                 "discarded secret and open nothing\nwindow.SONNET_ENTRY_CASES = "
                                 + json.dumps(rows, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
        print(f"wrote {args.js} ({len(rows)} cases)")
        return 0
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    for r in rows:
        mark = "通過" if r["ok"] else "拒否"
        where = f"{r['table']}卓 {r['seat']} {r['mode']} → {r['start']} {r['next']}" if r["ok"] else r["reason"]
        print(f"{mark}  {r['case']:<38} {where}" + (f"  ⚑ {'; '.join(r['flags'])}" if r["flags"] else ""))
    return 0


def cmd_notebook(args) -> int:
    from . import notebook_item as nbi
    if args.action == "sample":
        doc = nbi.sample().to_doc()
    else:
        if not args.file:
            raise ValueError("FILE is required")
        doc = json.loads(Path(args.file).read_text(encoding="utf-8"))
    n = nbi.verify(doc)
    if args.action == "verify":
        print(f"ok: {n} entries, head {doc['head'][:16]}…")
        return 0
    if args.action == "csv":
        nb = nbi.Notebook(doc.get("title", "notebook"))
        nb.entries = doc["entries"]
        text = nb.to_csv()
    elif args.js:
        data = {"title": doc["title"], "head": doc["head"], "replay": list(nbi.replay(doc))}
        text = ("// generated by: python -m ppc_sdk notebook ... --js\nwindow.SONNET_NOTEBOOK = "
                + json.dumps(data, ensure_ascii=False, indent=1) + ";\n")
    elif args.action == "replay":
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in nbi.replay(doc))
    else:
        text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    out = args.js or args.out
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"wrote {out}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_sntab(args) -> int:
    from . import sonnetscore, sonnettab
    text = Path(args.file).read_text(encoding="utf-8")
    if args.file.endswith(sonnettab.EXT):
        score = sonnettab.loads(text)
        out = json.dumps(score, ensure_ascii=False, indent=1) + "\n"
    else:
        score = sonnetscore.validate(json.loads(text))
        out = sonnettab.dumps(score)
    if args.render:
        out = sonnetscore.render(score) + "\n"
    if args.out:
        Path(args.out).write_text(out, encoding="utf-8")
        print(f"wrote {args.out} ({len(out.encode())} bytes, from {len(text.encode())})")
    else:
        sys.stdout.write(out)
    return 0


def cmd_onboarding(args) -> int:
    from . import onboarding
    log = json.loads(Path(args.file).read_text(encoding="utf-8"))
    card = onboarding.scorecard(log)
    if card is None:
        print("no hole completed yet")
        return 1
    raw = {"schema": card["schema"], "source": card["source"],
           "iqpar": {"scorecard": [{k: r[k] for k in ("hole", "field", "task_ja", "par", "strokes")}
                                   for r in card["iqpar"]["scorecard"]]}}
    return _emit(card, raw, args.out)


def cmd_harmonics(args) -> int:
    from . import harmonics as H
    if args.action == "numbers":
        text = json.dumps(H.numbers(), ensure_ascii=False, indent=1) + "\n"
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text, end="")
        return 0
    if args.action == "figures":
        d = Path(args.out or ".")
        d.mkdir(parents=True, exist_ok=True)
        (d / "fig1_pinch.svg").write_text(H.figure_pinch([H.pinch(**c) for c in H.WP02_CASES]), encoding="utf-8")
        (d / "fig2_harp.svg").write_text(H.figure_harp(H.harp_strings()), encoding="utf-8")
        print(f"wrote {d / 'fig1_pinch.svg'} and {d / 'fig2_harp.svg'}")
        return 0
    r = H.pinch(args.string, args.fret, args.at, args.bend)
    print(f"string {r['string']} fret {r['fret']}{' + ' + r['bend'] + ' bend' if r['bend'] else ''}: "
          f"{r['fundamental']} → n={r['n']} {r['note']} ({r['cents']:+.1f}¢) "
          f"clarity {r['clarity']}  level {r['level_db']:+.1f} dB{'' if r['audible'] else '  (too faint in this model)'}")
    return 0


def cmd_adapter(args) -> int:
    from . import launcher_adapter as LA
    if args.action == "list":
        for name, cls in LA.REGISTRY.items():
            print(f"{name:<12} licensed={cls.licensed}")
        print("(any other name)  licensed=False — refuses until a licence is in place")
        return 0
    import tempfile
    r = LA.demo(args.dir or tempfile.mkdtemp(prefix="launch-"))
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


def _read_mnemonic() -> str:
    import getpass
    if sys.stdin.isatty():
        return getpass.getpass("mnemonic (not echoed) > ")
    return sys.stdin.readline().strip()


def cmd_sigma2(args) -> int:
    from . import sigma2, sonnetscore, sonnettab
    if args.action == "data":
        text = ("// generated by: python -m ppc_sdk sigma2 data --js; BIP39 English word list "
                "(trezor/python-mnemonic, MIT), sha256 " + sigma2.WORDLIST_SHA256 + "\nwindow.SONNET_BIP39 = "
                + json.dumps(sigma2.WORDS, separators=(",", ":")) + ";\n")
        Path(args.js or "bip39_english.data.js").write_text(text, encoding="utf-8")
        print(f"wrote {args.js or 'bip39_english.data.js'}")
        return 0
    if args.action == "new":
        m = sigma2.new_mnemonic(args.words)
        k = sigma2.key_from_mnemonic(m, account=args.account)
        print("Write these words down and keep them offline. Anyone with them can sign as you.")
        print(f"  {m}")
        print(f"key id {k.id}  (path m/{sigma2.PURPOSE}'/0'/{args.account}')")
        return 0
    if args.action == "id":
        print(sigma2.key_from_mnemonic(_read_mnemonic(), account=args.account).id)
        return 0
    if not args.file:
        print("FILE required", file=sys.stderr)
        return 2
    raw = Path(args.file).read_text(encoding="utf-8")
    tab = args.file.endswith(sonnettab.EXT)
    score = sonnettab.loads(raw) if tab else sonnetscore.validate(json.loads(raw))
    if args.action == "sign":
        signed = sigma2.sign_score(score, sigma2.key_from_mnemonic(_read_mnemonic(), account=args.account))
        text = sonnettab.dumps(signed) if tab else json.dumps(signed, ensure_ascii=False, indent=1) + "\n"
        Path(args.out or args.file).write_text(text, encoding="utf-8")
        print(f"signed by {sigma2.verify_score(signed)} -> {args.out or args.file}")
        return 0
    try:
        kid = sigma2.verify_score(score, set(args.trust) if args.trust else None)
    except sigma2.SigmaError as e:
        print(f"NG  {e}")
        return 1
    print(f"OK  signed by {kid}")
    return 0


def cmd_keyreg(args) -> int:
    import time
    from . import keyreg
    reg = keyreg.Registry(args.registry)
    if args.action == "revoke":
        if not (args.seat and args.reason):
            print("--seat and --reason are required", file=sys.stderr)
            return 2
        try:
            r = reg.revoke(args.round, args.seat, int(time.time()), args.reason)
        except keyreg.RegError as e:
            print(f"NG  {e}")
            return 1
        print(f"revoked {r['key_id']} from {r['slot']}")
        return 0
    seats = reg.doc["seats"]
    if not seats:
        print("(no keys registered)")
    for slot, e in sorted(seats.items()):
        print(f"{slot:<8} {e['key_id']}  {e['backend']:<16} registered {e['registered_at']}")
    for ev in reg.doc["log"][-args.log:] if args.log else []:
        print(f"  log {ev['t']} {ev['action']:<10} {ev['slot']} {ev['key_id']}")
    return 0


def cmd_status_art(args) -> int:
    from . import status_art
    if args.action == "data":
        out = args.out or "status_art.data.js"
        Path(out).write_text("// generated by: python -m ppc_sdk status-art data --out ...\nwindow.SONNET_STATUS_ART = "
                             + json.dumps(status_art.data_js(), ensure_ascii=False) + ";\n", encoding="utf-8")
        print(f"wrote {out}")
    elif args.action == "svg":
        d = Path(args.out or ".")
        d.mkdir(parents=True, exist_ok=True)
        for c in status_art.CODES:
            (d / f"{c}.svg").write_text(status_art.svg(c), encoding="utf-8")
        print(f"wrote {len(status_art.CODES)} SVGs to {d}")
    else:
        print(sonnettab_dump_maintenance(), end="")
    return 0


def cmd_candy(args) -> int:
    from . import candy
    if args.action == "status":
        print(json.dumps(candy.lane(), indent=2))
    elif args.action == "synth":
        print(json.dumps(candy.synthetic(args.key_id, args.n), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(candy.practice_entry(args.key_id), indent=2, ensure_ascii=False))
    return 0


def cmd_quiz(args) -> int:
    from . import quiz
    if args.action == "ride":
        print(json.dumps(quiz.ride(args.node, args.key_id, args.round, args.n), indent=2, ensure_ascii=False))
    elif args.action == "schema":
        out = args.out or "ppc_sdk/data/carquiz.schema.json"
        Path(out).write_text(quiz.schema_json(), encoding="utf-8")
        print(f"wrote {out}")
    else:
        from . import keysim
        out = args.out or "quiz.data.js"
        doc = dict(quiz.data_js(), keysim=keysim.simulate())
        Path(out).write_text("// generated by: python -m ppc_sdk quiz data --out ...\nwindow.SONNET_QUIZ = "
                             + json.dumps(doc, ensure_ascii=False) + ";\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


def cmd_drive(args) -> int:
    from . import quiz, sonnetdrive
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.action == "generate":
        seed = args.seed
        if args.random_seed:
            import secrets
            seed = secrets.randbits(63)
            print(f"seed {seed}  <- keep this private; with it anyone can regenerate the answers", file=sys.stderr)
        d = sonnetdrive.generate(seed, args.drives, args.steps, neutral=not args.internal_names)
        files = {"train.csv": d["train"], "test.csv": d["test"], "solution.csv": d["solution"],
                 "sample_submission.csv": sonnetdrive.sample_submission(d["test"], sum(r["target_sonnet_score"] for r in d["train"]) / len(d["train"]))}
        if args.with_hidden:
            files["hidden_dev_only.csv"] = d["hidden"]
        for name, rows in files.items():
            (out / name).write_text(sonnetdrive.to_csv(rows), encoding="utf-8")
        print(f"wrote {', '.join(files)} to {out} (synthetic{'' if args.random_seed else f'; seed {seed}'})")
    else:
        if not args.salt:
            raise SystemExit("--salt (a secret of 8+ characters, kept out of the repository) is required")
        c = quiz.competition(args.salt, args.per_node, args.lang)
        for name, rows in {"questions.csv": c["questions"], "sample_submission.csv": c["sample_submission"], "solution.csv": c["solution"]}.items():
            (out / name).write_text(sonnetdrive.to_csv(rows), encoding="utf-8")
        print(f"wrote questions.csv, sample_submission.csv, solution.csv (PRIVATE) to {out}")
    return 0


def cmd_keysim(args) -> int:
    from . import keysim
    print(json.dumps(keysim.simulate(args.seed), indent=2, ensure_ascii=False))
    return 0


def sonnettab_dump_maintenance() -> str:
    from . import sonnettab, status_art
    return sonnettab.dumps(status_art.MAINTENANCE)


def cmd_ocarina(args) -> int:
    from . import ocarina, sonnettab
    if args.action == "chart":
        for r in ocarina.chart():
            holes = " ".join(r["open"]) or "(all closed)"
            print(f"{r['note']:<4} {r['freq']:>8.2f} Hz  {r['cents']:+5.1f}¢ {'  ' if r['ok'] else '½ '} open: {holes}")
        return 0
    if args.action == "design":
        d = ocarina.DESIGN
        print(f"volume {d['volume_cm3']:.0f} cm³ · wall {d['wall_mm']:.1f} mm · window K {d['window_k_mm']:.2f} mm")
        for h in ocarina.ORDER:
            x = d["holes"][h]
            print(f"{h}  ⌀{x['d_mm']:5.2f} mm  {x['face']:<4} {x['finger']}")
        return 0
    if args.action == "data":
        text = ("// generated by: python -m ppc_sdk ocarina data --js\nwindow.SONNET_OCARINA = "
                + json.dumps(ocarina.data_js(), ensure_ascii=False) + ";\n")
    else:
        text = sonnettab.dumps(ocarina.phrase(args.speed, args.rain, args.leg))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ppc_sdk", description="PPC game launcher and SDK tools")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("items", help="list weapon-command items").set_defaults(func=cmd_items)
    p = sub.add_parser("loadout", help="show a role loadout")
    p.add_argument("name")
    p.add_argument("--phase", choices=sorted(PHASES), default="action")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_loadout)
    p = sub.add_parser("fields", help="four-form field layouts")
    p.add_argument("--js", action="store_true")
    p.add_argument("--list", action="store_true")
    p.set_defaults(func=cmd_fields)
    p = sub.add_parser("lvsize", help="field C LV cable sizing")
    p.add_argument("--inputs")
    p.add_argument("--json", action="store_true")
    p.add_argument("--qasm", action="store_true")
    p.set_defaults(func=cmd_lvsize)
    p = sub.add_parser("campus", help="shared campus layout and IFC export")
    p.add_argument("--ifc")
    p.set_defaults(func=cmd_campus)
    p = sub.add_parser("cooling", help="field D cooler benchmark / game loop")
    p.add_argument("--bench", action="store_true")
    p.add_argument("--run", type=float)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_cooling)
    for name, func in (("roofdeck", cmd_roofdeck), ("towerlcc", cmd_towerlcc), ("iqpar", cmd_iqpar)):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=func)
        if name == "iqpar":
            p.add_argument("--card", action="store_true", help="enter a scorecard (ppcinput/1)")
            p.add_argument("--pattern", help="crew pattern id for the card")
            p.add_argument("--out", help="save the ppcinput/1 document here")
    p = sub.add_parser("output", help="write lists, the Pop Pass board or field notes from a ppcinput/1 document")
    p.add_argument("file", nargs="?")
    p.add_argument("--format", required=True, choices=("qpu-json", "qpu-csv", "scorecard-csv", "board", "fields-js"))
    p.add_argument("--internal", action="store_true", help="add game-loop columns (not for ads)")
    p.add_argument("--out")
    p.set_defaults(func=cmd_output)
    p = sub.add_parser("qpu-check", help="reconcile Pop Pass seats with a qpusnapshot/1 file")
    p.add_argument("snapshot")
    p.add_argument("--input", help="ppcinput/1 document (default: the sample)")
    p.add_argument("--apply", metavar="OUT", help="write the updated ppcinput/1 document")
    p.add_argument("--retire-missing", action="store_true", help="mark seats missing from the list as retired")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_qpu_check)
    p = sub.add_parser("qpu-pass", help="pick QPU Pop Pass seats (ppcinput/1)")
    p.add_argument("--seat", action="append", help="SEAT=BACKEND[:GAME_QUBITS], e.g. D=ibm_kyoto:156")
    p.add_argument("--status", default="verify", choices=("verify", "active", "retired"))
    p.add_argument("--out")
    p.set_defaults(func=cmd_qpu_pass)
    p = sub.add_parser("pass-login", help="issue Pop Pass login URLs or simulate entry from many URLs")
    p.add_argument("action", choices=("issue", "simulate"))
    p.add_argument("file", nargs="?")
    p.add_argument("--channel", choices=("iqpar", "poppass", "campaign", "kaggle", "launcher"), default="poppass")
    p.add_argument("--host", default="play.example.test")
    p.add_argument("--json", action="store_true")
    p.add_argument("--js", help="write the simulation as a data file for desktop/sonnet")
    p.set_defaults(func=cmd_pass_login)
    p = sub.add_parser("notebook", help="the in-game notebook item (notebook/1 ledger)")
    p.add_argument("action", choices=("sample", "verify", "replay", "csv"))
    p.add_argument("file", nargs="?")
    p.add_argument("--out")
    p.add_argument("--js", help="write a replay data file for desktop/sonnet")
    p.set_defaults(func=cmd_notebook)
    p = sub.add_parser("sntab", help="convert sonnetscore/1 JSON <-> .sntab")
    p.add_argument("file")
    p.add_argument("--out")
    p.add_argument("--render", action="store_true", help="print the score as text instead")
    p.set_defaults(func=cmd_sntab)
    p = sub.add_parser("onboarding", help="score a Sonnet onboarding action log as an IQ Par card")
    p.add_argument("file")
    p.add_argument("--out")
    p.set_defaults(func=cmd_onboarding)
    p = sub.add_parser("ocarina", help="12-hole ocarina: design, fingering chart, car-nav phrase (.sntab)")
    p.add_argument("action", choices=("design", "chart", "phrase", "data"))
    p.add_argument("--speed", type=float, default=60.0, help="km/h (wheels set the tempo)")
    p.add_argument("--rain", type=float, default=0.0, help="mm/h (rain sets the note value)")
    p.add_argument("--leg", default="L1")
    p.add_argument("--out")
    p.set_defaults(func=cmd_ocarina)
    p = sub.add_parser("harmonics", help="pinch-harmonic / harp geometry and the WP-02 numbers and figures")
    p.add_argument("action", choices=("pinch", "numbers", "figures"))
    p.add_argument("--string", type=int, default=3)
    p.add_argument("--fret", type=int, default=5)
    p.add_argument("--at", type=float, default=97.1, help="thumb touch, mm from the bridge")
    p.add_argument("--bend", choices=("half", "full"))
    p.add_argument("--out", help="numbers: JSON file · figures: directory")
    p.set_defaults(func=cmd_harmonics)
    p = sub.add_parser("adapter", help="launcher connection (W4): list adapters or run a local demo session")
    p.add_argument("action", choices=("list", "demo"))
    p.add_argument("--dir", help="session root for the demo (default: a temp directory)")
    p.set_defaults(func=cmd_adapter)
    p = sub.add_parser("sigma2", help="σ2 per-user Ed25519 score signatures (BIP39 backup)")
    p.add_argument("action", choices=("new", "id", "sign", "verify", "data"))
    p.add_argument("file", nargs="?", help="sonnetscore/1 JSON or .sntab (sign / verify)")
    p.add_argument("--words", type=int, choices=(12, 15, 18, 21, 24), default=12)
    p.add_argument("--account", type=int, default=0)
    p.add_argument("--trust", action="append", help="registered key id (repeatable); verify fails for others")
    p.add_argument("--out")
    p.add_argument("--js", help="data: output path for the browser word list")
    p.set_defaults(func=cmd_sigma2)
    p = sub.add_parser("keyreg", help="σ2 key registry of Pop Pass seats: show, or admin revoke")
    p.add_argument("action", choices=("show", "revoke"))
    p.add_argument("registry", help="keyregistry/1 JSON file")
    p.add_argument("--round", type=int)
    p.add_argument("--seat")
    p.add_argument("--reason")
    p.add_argument("--log", type=int, default=0, help="show: also print the last N log lines")
    p.set_defaults(func=cmd_keyreg)
    p = sub.add_parser("status-art", help="pictures for the /keys answers, and the weekly maintenance score")
    p.add_argument("action", choices=("data", "svg", "maintenance"))
    p.add_argument("--out", help="data: .js file · svg: directory")
    p.set_defaults(func=cmd_status_art)
    p = sub.add_parser("candy", help="Gemini keys: lane mode, Placeholder synthetic records, BIP-only entry")
    p.add_argument("action", choices=("status", "synth", "bip"))
    p.add_argument("key_id", nargs="?", default="0000000000000000", help="σ2 key id (16 hex)")
    p.add_argument("-n", type=int, default=3)
    p.set_defaults(func=cmd_candy)
    p = sub.add_parser("quiz", help="carquiz/1 car-nav quiz: a ride's questions, the JSON schema, browser data")
    p.add_argument("action", choices=("ride", "schema", "data"))
    p.add_argument("--node", default="N01", choices=("N01", "N02", "N03", "N04", "N05"))
    p.add_argument("--key-id", default="0000000000000000", help="ride: the driver's σ2 key id")
    p.add_argument("--round", type=int)
    p.add_argument("-n", type=int, default=5)
    p.add_argument("--out")
    p.set_defaults(func=cmd_quiz)
    p = sub.add_parser("drive", help="Kaggle files: Sonnet Drive simulated drives (Track B) or the quiz contest (Track A)")
    p.add_argument("action", choices=("generate", "quiz"))
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=8017)
    p.add_argument("--drives", type=int, default=120)
    p.add_argument("--steps", type=int, default=12)
    p.add_argument("--with-hidden", action="store_true", help="generate: also write the hidden latent values (development only)")
    p.add_argument("--internal-names", action="store_true", help="generate: keep the internal driver names (development only; a public contest uses driver_a..d)")
    p.add_argument("--random-seed", action="store_true", help="generate: use a fresh private seed (printed once to stderr) for a real contest")
    p.add_argument("--salt", help="quiz: the contest's secret salt")
    p.add_argument("--lang", choices=("ja", "en"), default="ja", help="quiz: language of the questions")
    p.add_argument("--per-node", type=int, default=20)
    p.set_defaults(func=cmd_drive)
    p = sub.add_parser("keysim", help="simulate the three Gemini key designs (a model, not a measurement)")
    p.add_argument("--seed", type=int, default=8017)
    p.set_defaults(func=cmd_keysim)
    p = sub.add_parser("input", help="check a ppcinput/1 document")
    p.add_argument("file", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--ad", action="store_true", help="only fields an ad may print")
    p.set_defaults(func=cmd_input)
    p = sub.add_parser("keygen", help="create a signing key")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_keygen)
    p = sub.add_parser("build", help="sign a pack source directory")
    p.add_argument("source")
    p.add_argument("--key", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_build)
    for name, func in (("verify", cmd_verify), ("play", cmd_play)):
        p = sub.add_parser(name)
        p.add_argument("file")
        p.add_argument("--trust", action="append", default=[])
        if name == "play":
            p.add_argument("--chapter")
            p.add_argument("--phase", choices=sorted(PHASES), default="action")
            p.add_argument("--json", action="store_true")
        p.set_defaults(func=func)
    p = sub.add_parser("fetch", help="download and verify packs from a server")
    p.add_argument("--server", required=True)
    p.add_argument("--dest")
    p.add_argument("--trust", action="append", default=[])
    p.set_defaults(func=cmd_fetch)
    p = sub.add_parser("launcher", help="interactive launcher (default)")
    p.add_argument("--trust", action="append", default=[])
    p.set_defaults(func=cmd_launcher)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    func = getattr(args, "func", cmd_launcher)
    try:
        return func(args)
    except (PackError, CodeError, KeyError, OSError, ValueError) as exc:  # TicketError is a ValueError
        print(f"ppc_sdk: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
