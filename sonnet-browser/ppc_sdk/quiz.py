"""carquiz/1 — the car-nav appendix quiz: geology and fluid mechanics per destination.

When the driver picks a route to one of the five sites (four on land, one at sea),
a quiz is built from a deterministic bank. Each correct answer raises the
game's "octane" (past 140 is the boost) and with it the route optimisation rate.

What is real and what is game:
  * The questions teach real, textbook mechanics: hydrostatic pressure, pore
    pressure against overburden, Darcy flow, salt creep, basalt drilling wear,
    subduction-zone pore pressure. Answers are computed by the code.
  * The sites' "settings" (a future self-forming high-octane field, a mantle
    conduit) come from the player's world document. They are game fiction,
    not established science, and no question relies on them being true.
  * Octane above 140 and the optimisation rate are game numbers. They are not
    a measurement of any route, of Mapbox, or of a QPU.
  * The bank ships with its answers, so this module is for practice. A ranked
    contest must grade on the server.

Question object (JSON Schema in ``SCHEMA``; ``ppc_sdk/data/carquiz.schema.json``):
    {id, node, topic, kind: mcq|numeric, difficulty 1-3, prompt, choices?,
     answer (mcq: index; numeric: value), unit?, tol? (numeric), explain}
Ride (the JSON the car-nav screen is given):
    {format: "carquiz/1", node, seed, questions: [...]}
"""

from __future__ import annotations

import hashlib
import json
import math

FORMAT = "carquiz/1"
G = 9.81
RHO_SEA = 1030.0
RHO_BULK = 2300.0                    # average overburden density used in the prompts
MD_TO_M2 = 9.869233e-16

TOPICS = ("crust_hardness", "artesian_pressure", "salt_cap", "fluid_dynamics")

# The five sites. `setting` is the player's world document (game fiction);
# `real_basis` is the real mechanism the questions teach. `weights` bias the topics.
NODES = [
    {"id": "N01", "kind": "land", "name": "ウズベキスタン・フェルガナ盆地（ミングブラク深部）",
     "setting": "起点。岩塩ドーム＋異常高圧層（ゲーム設定）",
     "real_basis": "岩塩の塑性変形によるシールと、高い間隙水圧の管理",
     "name_en": 'Uzbekistan — Fergana Basin (deep Mingbulak)', "setting_en": 'Starting point. Salt dome plus an overpressured zone (game setting)', "real_basis_en": 'Sealing by plastic salt flow, and managing high pore pressure',
     "weights": {"salt_cap": 3, "artesian_pressure": 3, "crust_hardness": 1, "fluid_dynamics": 1}},
    {"id": "N02", "kind": "land", "name": "カザフスタン西部（プリカスピ海盆地）",
     "setting": "蒸発岩・クリープ変形層（ゲーム設定）",
     "real_basis": "厚い蒸発岩（岩塩）の流動と、塩に覆われた層の圧力",
     "name_en": 'Western Kazakhstan — Pre-Caspian Basin', "setting_en": 'Evaporites and a creeping, deforming layer (game setting)', "real_basis_en": 'Flow of thick evaporite (salt), and pressure in the layers beneath salt',
     "weights": {"salt_cap": 4, "artesian_pressure": 2, "crust_hardness": 1, "fluid_dynamics": 1}},
    {"id": "N03", "kind": "land", "name": "ブラジル内陸部（パラナ盆地）",
     "setting": "超硬質洪水玄武岩層（ゲーム設定）",
     "real_basis": "硬い火山岩の掘削速度とビット摩耗",
     "name_en": 'Inland Brazil — Paraná Basin', "setting_en": 'Extremely hard flood-basalt layers (game setting)', "real_basis_en": 'Penetration rate and bit wear in hard volcanic rock',
     "weights": {"crust_hardness": 4, "fluid_dynamics": 2, "artesian_pressure": 1, "salt_cap": 1}},
    {"id": "N04", "kind": "land", "name": "カナダ・アルバータ（アサバスカ地域）",
     "setting": "オイルサンド直下の超古期花崗岩盤（ゲーム設定）",
     "real_basis": "高粘度の油の流れ（ダルシー則）と、古い結晶質の岩盤の硬さ",
     "name_en": 'Alberta, Canada — Athabasca region', "setting_en": 'Very old granite basement beneath the oil sands (game setting)', "real_basis_en": "Flow of high-viscosity oil (Darcy's law), and the hardness of old crystalline rock",
     "weights": {"fluid_dynamics": 4, "crust_hardness": 2, "artesian_pressure": 1, "salt_cap": 1}},
    {"id": "N05", "kind": "ocean", "name": "南海トラフ・日本海溝（沈み込み帯）",
     "setting": "海洋特異点（ゲーム設定）",
     "real_basis": "海水の静水圧と、沈み込む堆積物の間隙水圧",
     "name_en": 'Nankai Trough and Japan Trench (subduction zones)', "setting_en": 'Ocean singularity (game setting)', "real_basis_en": 'Hydrostatic pressure of seawater, and pore pressure in subducting sediment',
     "weights": {"artesian_pressure": 3, "fluid_dynamics": 2, "crust_hardness": 1, "salt_cap": 1}},
]
NODE_IDS = [n["id"] for n in NODES]

SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "carquiz/1 question",
    "type": "object",
    "required": ["id", "node", "topic", "kind", "difficulty", "prompt", "answer", "explain"],
    "properties": {
        "id": {"type": "string", "pattern": "^N0[1-5]-[0-9]{2}$"},
        "node": {"enum": NODE_IDS},
        "topic": {"enum": list(TOPICS)},
        "kind": {"enum": ["mcq", "numeric"]},
        "difficulty": {"type": "integer", "minimum": 1, "maximum": 3},
        "prompt": {"type": "string", "maxLength": 400},
        "choices": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 4},
        "answer": {"type": "number"},
        "unit": {"type": "string"},
        "tol": {"type": "number", "exclusiveMinimum": 0},
        "explain": {"type": "string", "maxLength": 400},
    },
    "allOf": [
        {"if": {"properties": {"kind": {"const": "mcq"}}}, "then": {"required": ["choices"]}},
        {"if": {"properties": {"kind": {"const": "numeric"}}}, "then": {"required": ["unit", "tol"]}},
    ],
    "additionalProperties": False,
}


# ---------- deterministic stream ----------

class Stream:
    """sha256 counter stream: the same (namespace, node, index) always gives the same numbers."""

    def __init__(self, *parts: object):
        self.seed = "\0".join(str(p) for p in parts).encode()
        self.i = 0
        self.buf = b""

    def _byte(self) -> int:
        if not self.buf:
            self.buf = hashlib.sha256(self.seed + b"\0" + str(self.i).encode()).digest()
            self.i += 1
        b, self.buf = self.buf[0], self.buf[1:]
        return b

    def below(self, n: int) -> int:
        x = (self._byte() << 24) | (self._byte() << 16) | (self._byte() << 8) | self._byte()
        return x % n

    def between(self, lo: int, hi: int, step: int = 1) -> int:
        return lo + step * self.below((hi - lo) // step + 1)

    def shuffle(self, items: list) -> list:
        out = list(items)
        for i in range(len(out) - 1, 0, -1):
            j = self.below(i + 1)
            out[i], out[j] = out[j], out[i]
        return out


# ---------- templates ----------

def _mcq(s: Stream, right: str, wrong: list[str]) -> tuple[list[str], int]:
    choices = s.shuffle([right] + wrong[:3])
    return choices, choices.index(right)


def _t(lang: str, ja: str, en: str) -> str:
    return en if lang == "en" else ja


def _hydrostatic(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    h = s.between(1000, 6000, 250)
    if kind == "ocean":
        rho = RHO_SEA
        prompt = _t(lang, f"海面から深さ {h:,} m の海底での静水圧は？（海水 1030 kg/m³、g = 9.81 m/s²、大気圧は除く）",
                    f"What is the hydrostatic pressure on the seabed at a depth of {h:,} m below the sea surface? (seawater 1030 kg/m³, g = 9.81 m/s², atmospheric pressure excluded)")
    else:
        rho = 1000.0
        prompt = _t(lang, f"水で満たされた深さ {h:,} m の坑井の底での静水圧は？（水 1000 kg/m³、g = 9.81 m/s²、大気圧は除く）",
                    f"What is the hydrostatic pressure at the bottom of a well filled with water to a depth of {h:,} m? (water 1000 kg/m³, g = 9.81 m/s², atmospheric pressure excluded)")
    p = rho * G * h / 1e6
    return {"topic": topic, "kind": "numeric", "difficulty": 1, "unit": "MPa", "tol": 0.2, "prompt": prompt, "answer": round(p, 1),
            "explain": _t(lang, f"P = ρ g h = {rho:.0f} × 9.81 × {h} ≈ {p:.1f} MPa。深さ 1000 m ごとに約 10 MPa 増える。",
                          f"P = ρ g h = {rho:.0f} × 9.81 × {h} ≈ {p:.1f} MPa. Pressure rises by about 10 MPa per 1000 m of depth.")}


def _wellhead(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    z = s.between(2000, 5000, 250)
    rho = s.between(850, 1000, 25)
    pp = round(rho * G * z / 1e6 + s.between(2, 18), 1)          # always above the fluid column
    head = pp - rho * G * z / 1e6
    return {"topic": topic, "kind": "numeric", "difficulty": 2, "unit": "MPa", "tol": 0.2,
            "prompt": _t(lang, f"深さ {z:,} m の貯留層の孔隙圧が {pp} MPa、坑内の流体は密度 {rho} kg/m³ の一様な油柱。ポンプなしで地表に出る圧力（坑口圧）は何 MPa？（g = 9.81）",
                         f"A reservoir at {z:,} m depth has a pore pressure of {pp} MPa, and the well holds a uniform oil column of density {rho} kg/m³. What is the wellhead pressure (the pressure at the surface without a pump), in MPa? (g = 9.81)"),
            "answer": round(head, 1),
            "explain": _t(lang, f"坑口圧 = 孔隙圧 − ρ g z = {pp} − {rho * G * z / 1e6:.1f} ≈ {head:.1f} MPa。正なら自噴する。",
                          f"Wellhead pressure = pore pressure − ρ g z = {pp} − {rho * G * z / 1e6:.1f} ≈ {head:.1f} MPa. If positive, the well flows by itself.")}


def _overpressure(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    z = s.between(3000, 6000, 500)
    lam = s.between(60, 95, 5) / 100                              # pore / overburden
    sv = RHO_BULK * G * z / 1e6
    pp = round(lam * sv, 1)
    return {"topic": topic, "kind": "numeric", "difficulty": 3, "unit": "", "tol": 0.03,
            "prompt": _t(lang, f"深さ {z:,} m の上載圧は平均密度 2300 kg/m³ の岩石で決まるとする（g = 9.81）。孔隙圧が {pp} MPa のとき、孔隙圧比 λ = 孔隙圧 / 上載圧 は？（小数 2 桁）",
                         f"Take the overburden pressure at {z:,} m depth from rock of average density 2300 kg/m³ (g = 9.81). If the pore pressure is {pp} MPa, what is the pore-pressure ratio λ = pore pressure / overburden pressure? (two decimals)"),
            "answer": round(pp / sv, 2),
            "explain": _t(lang, f"上載圧 = 2300 × 9.81 × {z} ≈ {sv:.1f} MPa。λ = {pp} / {sv:.1f} ≈ {pp / sv:.2f}。1 に近いほど岩石が割れやすい（異常高圧）。",
                          f"Overburden = 2300 × 9.81 × {z} ≈ {sv:.1f} MPa. λ = {pp} / {sv:.1f} ≈ {pp / sv:.2f}. The closer to 1, the easier the rock fractures (overpressure).")}


def _darcy(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    k = s.between(50, 500, 50)
    mu = s.between(1, 20)
    dp = s.between(1, 5)
    L = s.between(50, 200, 50)
    q = (k * MD_TO_M2) / (mu * 1e-3) * (dp * 1e6) / L * 1e6      # µm/s
    return {"topic": topic, "kind": "numeric", "difficulty": 3, "unit": "µm/s", "tol": round(max(0.02, q * 0.03), 2),
            "prompt": _t(lang, f"ダルシー流速 q = (k/μ)(ΔP/L)。透水係数 k = {k} mD、粘度 μ = {mu} mPa·s、圧力差 ΔP = {dp} MPa、距離 L = {L} m のとき q は何 µm/s？（1 mD = 9.869×10⁻¹⁶ m²）",
                         f"Darcy velocity q = (k/μ)(ΔP/L). With permeability k = {k} mD, viscosity μ = {mu} mPa·s, pressure difference ΔP = {dp} MPa and distance L = {L} m, what is q in µm/s? (1 mD = 9.869×10⁻¹⁶ m²)"),
            "answer": round(q, 2),
            "explain": _t(lang, f"q = ({k}×9.869e-16 / {mu}e-3) × ({dp}e6 / {L}) ≈ {q:.2f} µm/s。粘度が 10 倍なら流速は 1/10 になる。",
                          f"q = ({k}×9.869e-16 / {mu}e-3) × ({dp}e6 / {L}) ≈ {q:.2f} µm/s. If the viscosity is 10 times larger, the velocity is 1/10.")}


def _viscosity(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    ja = ("流速は 1/10 になる", ["流速は 10 倍になる", "流速は変わらない", "流速は 1/100 になる"])
    en = ("The flow speed drops to 1/10", ["The flow speed becomes 10 times larger", "The flow speed does not change", "The flow speed drops to 1/100"])
    ch, a = _mcq(s, *ja)
    if lang == "en":
        ch = [dict(zip([ja[0]] + ja[1], [en[0]] + en[1]))[c] for c in ch]
    return {"topic": topic, "kind": "mcq", "difficulty": 1, "choices": ch, "answer": a,
            "prompt": _t(lang, "同じ岩石・同じ圧力差で、油の粘度が 10 倍になると、ダルシーの法則では流速はどうなる？",
                         "With the same rock and the same pressure difference, what happens to the flow speed under Darcy's law if the oil's viscosity becomes 10 times larger?"),
            "explain": _t(lang, "q = (k/μ)(ΔP/L) で q は μ に反比例。オイルサンドのような高粘度の油は、加熱や溶剤で粘度を下げないと流れにくい。",
                          "In q = (k/μ)(ΔP/L), q is inversely proportional to μ. Very viscous oil, such as in oil sands, hardly flows unless heat or a solvent lowers its viscosity.")}


def _pick(s: Stream, topic: str, lang: str, items: list, difficulty) -> dict:
    """items: (ja_prompt, ja_right, ja_wrong, ja_explain, en_prompt, en_right, en_wrong, en_explain[, difficulty])."""
    it = items[s.below(len(items))]
    jp, jr, jw, je, ep, er, ew, ee = it[:8]
    ch, a = _mcq(s, jr, jw)
    if lang == "en":
        m = dict(zip([jr] + jw, [er] + ew))
        ch = [m[c] for c in ch]
    d = it[8] if len(it) > 8 else difficulty
    return {"topic": topic, "kind": "mcq", "difficulty": d, "choices": ch, "answer": a, "prompt": _t(lang, jp, ep), "explain": _t(lang, je, ee)}


def _salt(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    return _pick(s, topic, lang, [
        ("岩塩が石油・ガスのキャップ（蓋）として優れている主な理由は？",
         "塑性的に流動して割れ目を塞ぎ、透水性が極めて低い", ["硬くて決して変形しないから", "孔隙が大きく流体をためるから", "電気をよく通すから"],
         "岩塩は地下の圧力と熱でゆっくり流れる（クリープ）。亀裂が生じても塞がり、気体も液体も通しにくい。",
         "What is the main reason rock salt makes an excellent cap (seal) for oil and gas?",
         "It flows plastically, closes fractures, and has extremely low permeability",
         ["It is hard and never deforms", "It has large pores that store fluid", "It conducts electricity well"],
         "Rock salt creeps slowly under underground pressure and heat. Fractures close up, so neither gas nor liquid passes easily."),
        ("岩塩ドームが周りの地層より上へ伸びる（塩の上昇）主な駆動力は？",
         "岩塩の密度が周囲の堆積岩より小さい（浮力）", ["岩塩が熱で膨張し続けるから", "磁力で引き寄せられるから", "雨水が岩塩を押し上げるから"],
         "岩塩の密度は約 2,160 kg/m³ で、深く埋まった堆積岩より軽くなる。重い層の下の軽い層は浮力で上昇する。",
         "What mainly drives a salt dome upward through the surrounding layers (salt rise)?",
         "Rock salt is less dense than the surrounding sedimentary rock (buoyancy)",
         ["Rock salt keeps expanding with heat", "Magnetic attraction pulls it up", "Rainwater pushes the salt up"],
         "Rock salt has a density of about 2,160 kg/m³, lighter than deeply buried sedimentary rock. A light layer beneath a heavy one rises by buoyancy."),
        ("岩塩層を掘るとき、坑壁が時間とともに坑内へ狭まってくる現象は？",
         "岩塩のクリープ（塑性流動）", ["岩塩の溶解による膨張", "マグマの貫入", "地震による液状化"],
         "岩塩は応力差のもとで流れ、坑が縮む。泥水の密度を上げるか、坑を拡げて対処する。",
         "What is the phenomenon where the borehole wall slowly narrows into the hole when drilling through a salt layer?",
         "Creep (plastic flow) of the rock salt",
         ["Expansion caused by dissolving salt", "Magma intrusion", "Liquefaction caused by an earthquake"],
         "Salt flows under differential stress, and the hole shrinks. Raise the mud weight or enlarge the hole to cope."),
    ], 2)


def _basalt(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    return _pick(s, topic, lang, [
        ("硬い玄武岩層を掘るとき、掘進速度が落ちビットが早く減る主な理由は？",
         "圧縮強度が高く、研磨性のある鉱物を含むから", ["孔隙が大きく泥水が逃げるから", "岩石が軟らかくビットに付着するから", "岩塩が溶けるから"],
         "緻密な火山岩は強度が高く、ビットの刃先を削る。ビット交換が増えて掘削コストが上がる。",
         "Why does drilling slow down and the bit wear out faster when drilling hard basalt?",
         "It has high compressive strength and contains abrasive minerals",
         ["Large pores let the mud escape", "The rock is soft and sticks to the bit", "Rock salt dissolves"],
         "Dense volcanic rock is strong and grinds down the cutting edge. More bit changes raise the drilling cost."),
        ("洪水玄武岩（溶岩流が重なった地層）で、流体が通る道になりやすいのは？",
         "冷えるときにできた割れ目（節理）や、流れの境の気泡の多い層", ["岩石そのものの大きな孔隙", "層に平行な厚い岩塩", "石炭層"],
         "玄武岩は緻密だが、冷却による節理や溶岩流の上面の気泡層が流体の通り道になる。",
         "In flood basalt (stacked lava flows), what is most likely to provide pathways for fluid?",
         "Joints formed during cooling, and bubble-rich layers at flow boundaries",
         ["Large pores in the rock itself", "A thick layer of rock salt parallel to the beds", "Coal seams"],
         "Basalt is dense, but cooling joints and the bubbly tops of lava flows can carry fluid."),
        ("同じ深さなら、一般に最も「硬い」（圧縮強度が高い）傾向があるのは？",
         "緻密な花崗岩や玄武岩", ["未固結の砂", "粘土", "岩塩"],
         "結晶が噛み合った火成岩は強度が高い。未固結の砂や粘土は低く、岩塩は強度が低いが流動する。",
         "At the same depth, which tends to be the hardest (highest compressive strength)?",
         "Dense granite or basalt",
         ["Unconsolidated sand", "Clay", "Rock salt"],
         "Igneous rock with interlocking crystals is strong. Unconsolidated sand and clay are weak; rock salt is weak but flows."),
    ], 2)


def _trench(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    return _pick(s, topic, lang, [
        ("南海トラフでは、どのプレートがどのプレートの下へ沈み込んでいる？",
         "フィリピン海プレートがユーラシア側（アムールプレート）の下へ", ["太平洋プレートが北米プレートの上へ", "ユーラシアプレートがフィリピン海プレートの下へ", "インドプレートが太平洋プレートの下へ"],
         "南海トラフはフィリピン海プレートの沈み込み帯。日本海溝は太平洋プレートが北米（オホーツク）側の下へ沈む。",
         "At the Nankai Trough, which plate is subducting beneath which?",
         "The Philippine Sea Plate beneath the Eurasian side (the Amur Plate)",
         ["The Pacific Plate over the North American Plate", "The Eurasian Plate beneath the Philippine Sea Plate", "The Indian Plate beneath the Pacific Plate"],
         "The Nankai Trough is a subduction zone of the Philippine Sea Plate. At the Japan Trench the Pacific Plate sinks beneath the North American (Okhotsk) side.", 1),
        ("沈み込む堆積物が押し固められるとき、間隙水圧が高まりやすいのはなぜ？",
         "水が抜ける速さより、圧縮される速さのほうが大きいから", ["水が岩石に変わるから", "海水が蒸発するから", "温度が下がるから"],
         "透水性の低い堆積物が急に圧縮されると、水が逃げきれず間隙水圧が上がる。これが断層のすべりやすさにも関わる。",
         "Why does pore pressure tend to rise when subducting sediment is compressed?",
         "The sediment is compressed faster than the water can escape",
         ["Water turns into rock", "Seawater evaporates", "The temperature drops"],
         "When low-permeability sediment is compressed quickly, water cannot escape and pore pressure rises. This also affects how easily faults slip.", 3),
        ("南海トラフの海底下には何を含む地層が知られ、試験的な生産が行われた？",
         "メタンハイドレート", ["液体の水銀", "ダイヤモンド", "ウラン鉱石"],
         "日本は 2013 年・2017 年に、南海トラフの海底下のメタンハイドレートで海洋産出試験を行った。",
         "Under the seabed of the Nankai Trough, which material is known to occur and has been test-produced?",
         "Methane hydrate",
         ["Liquid mercury", "Diamond", "Uranium ore"],
         "Japan carried out offshore production tests of methane hydrate under the Nankai Trough in 2013 and 2017.", 1),
    ], 2)


def _mud(s: Stream, topic: str, kind: str = "land", lang: str = "ja") -> dict:
    return _pick(s, topic, lang, [
        ("掘削泥水の圧力が地層の孔隙圧より低くなると、まず起こりやすいのは？",
         "地層の流体が坑内へ流れ込む（キック）", ["坑壁が岩塩で埋まる", "ビットが冷える", "地震が止まる"],
         "泥水圧が孔隙圧を下回ると流体が坑内へ入る（キック）。逆に高すぎると地層が割れて泥水が逃げる。この間が掘削の「泥水の窓」。",
         "If the drilling-mud pressure falls below the formation pore pressure, what is most likely to happen first?",
         "Formation fluid flows into the hole (a kick)",
         ["The borehole wall fills with rock salt", "The bit cools down", "Earthquakes stop"],
         "When mud pressure drops below pore pressure, fluid enters the hole (a kick). If it is too high, the formation fractures and mud is lost. The range in between is the \"mud window\" of drilling.", 1),
    ], 1)


TEMPLATES = {
    "artesian_pressure": [_wellhead, _hydrostatic, _overpressure, _mud],
    "salt_cap": [_salt, _mud, _salt],
    "crust_hardness": [_basalt, _basalt, _mud],
    "fluid_dynamics": [_darcy, _viscosity, _hydrostatic],
}
# the sea site draws from its own pool as well
NODE_EXTRA = {"N05": [_trench, _trench, _hydrostatic]}


def _topic_for(node: dict, s: Stream) -> str:
    bag = [t for t in TOPICS for _ in range(node["weights"][t])]
    return bag[s.below(len(bag))]


def make(node_id: str, index: int, salt: str = "", lang: str = "ja") -> dict:
    """One question, fully determined by (node, index) and, for a contest, a secret ``salt``.

    The default (no salt) is the public practice bank that ships with the browser.
    A contest bank is made with a salt that is kept out of the repository."""
    node = next(n for n in NODES if n["id"] == node_id)
    s = Stream(FORMAT, salt, node_id, index) if salt else Stream(FORMAT, node_id, index)
    topic = _topic_for(node, s)
    pool = list(TEMPLATES[topic]) + (NODE_EXTRA.get(node_id, []) if index % 3 == 0 else [])
    q = pool[s.below(len(pool))](s, topic, node["kind"], lang)
    q = {"id": f"{node_id}-{index:02d}", "node": node_id, **q}
    validate(q)
    return q


def bank(per_node: int = 24, salt: str = "", lang: str = "ja") -> dict[str, list[dict]]:
    return {n["id"]: [make(n["id"], i, salt, lang) for i in range(per_node)] for n in NODES}


def validate(q: dict) -> None:
    """The checks of SCHEMA, by hand (no jsonschema dependency)."""
    need = SCHEMA["required"]
    miss = [k for k in need if k not in q]
    if miss:
        raise ValueError(f"missing {miss}")
    extra = set(q) - set(SCHEMA["properties"])
    if extra:
        raise ValueError(f"unknown fields {sorted(extra)}")
    if q["node"] not in NODE_IDS or q["topic"] not in TOPICS or q["kind"] not in ("mcq", "numeric"):
        raise ValueError("bad node/topic/kind")
    if not (isinstance(q["difficulty"], int) and 1 <= q["difficulty"] <= 3):
        raise ValueError("difficulty 1..3")
    if len(q["prompt"]) > 400 or len(q["explain"]) > 400:
        raise ValueError("text too long")
    if q["kind"] == "mcq":
        ch = q.get("choices")
        if not (isinstance(ch, list) and 3 <= len(ch) <= 4 and len(set(ch)) == len(ch)):
            raise ValueError("mcq needs 3-4 distinct choices")
        if not (isinstance(q["answer"], int) and 0 <= q["answer"] < len(ch)):
            raise ValueError("answer must index choices")
    else:
        if "unit" not in q or not isinstance(q.get("tol"), (int, float)) or q["tol"] <= 0:
            raise ValueError("numeric needs unit and tol > 0")


def ride(node_id: str, key_id: str, round_: int | None = None, n: int = 5, per_node: int = 24) -> dict:
    """The JSON the car-nav screen gets when the driver picks a route to ``node_id``.

    The n questions are chosen from the bank by the driver's σ2 key id (and round),
    so two drivers on the same route get different sets, and one driver gets the
    same set again after a reload.
    """
    if node_id not in NODE_IDS:
        raise ValueError("unknown node")
    order = Stream(FORMAT, "ride", node_id, key_id, round_).shuffle(list(range(per_node)))
    qs, seen = [], set()
    for i in order:                                        # distinct texts within one ride
        q = make(node_id, i)
        if q["prompt"] not in seen:
            seen.add(q["prompt"])
            qs.append(q)
        if len(qs) == n:
            break
    if len(qs) < n:
        raise ValueError("bank too small for this many distinct questions")
    return {"format": FORMAT, "node": node_id, "seed": hashlib.sha256(f"{key_id}\0{round_}".encode()).hexdigest()[:16],
            "questions": qs}


# ---------- state: octane and route optimisation ----------
# Integer arithmetic (hundredths of an octane point) so Python and the browser agree exactly.

BASE_X100 = 9800            # RON 98.0 to start (premium pump fuel; the 140+ boost is game fiction)
BOOST_X100 = 14000
CAP_X100 = 16000
GAIN_X10 = {1: 20, 2: 30, 3: 45}      # tenths of a point per correct answer, by difficulty
STREAK_STEPS = 5                      # the streak bonus grows for this many extra answers
TAU = 30.0
R_MAX = 0.35                          # best case: 35 % off the sandbox city's drive time (game number)


def check(q: dict, given) -> bool:
    if q["kind"] == "mcq":
        return isinstance(given, int) and not isinstance(given, bool) and given == q["answer"]
    try:
        return abs(float(given) - q["answer"]) <= q["tol"] + 1e-9
    except (TypeError, ValueError):
        return False


class Run:
    def __init__(self) -> None:
        self.octane_x100 = BASE_X100
        self.streak = 0
        self.best_streak = 0
        self.correct = 0
        self.wrong = 0
        self.answered: dict[str, bool] = {}
        self.log: list[dict] = []

    @property
    def octane(self) -> float:
        return self.octane_x100 / 100

    @property
    def boosted(self) -> bool:
        return self.octane_x100 >= BOOST_X100

    @property
    def rate(self) -> float:
        """Route optimisation rate: 0 at the base octane, tending to R_MAX. A game number."""
        x = (self.octane_x100 - BASE_X100) / 100
        return round(R_MAX * (1 - math.exp(-x / TAU)), 4)

    def answer(self, q: dict, given) -> dict:
        key = q.get("key", q["prompt"])                    # no farming: a question counts once, by its text (a contest uses its id)
        if key in self.answered:
            return {"counted": False, "correct": self.answered[key], "gain": 0.0}
        ok = check(q, given)
        self.answered[key] = ok
        if ok:
            self.streak += 1
            self.best_streak = max(self.best_streak, self.streak)
            self.correct += 1
            gain = GAIN_X10[q["difficulty"]] * (10 + min(self.streak - 1, STREAK_STEPS))   # hundredths
            self.octane_x100 = min(CAP_X100, self.octane_x100 + gain)
        else:
            self.streak = 0
            self.wrong += 1
            gain = 0
        out = {"counted": True, "correct": ok, "gain": gain / 100, "octane": self.octane, "streak": self.streak,
               "rate": self.rate, "boosted": self.boosted}
        self.log.append({"id": q["id"], **out})
        return out

    def card(self) -> dict:
        return {"octane": self.octane, "boosted": self.boosted, "rate": self.rate, "streak": self.streak,
                "best_streak": self.best_streak, "correct": self.correct, "wrong": self.wrong}


def drive_time(base_seconds: float, rate: float) -> float:
    return round(base_seconds * (1 - rate), 1)


def data_js(per_node: int = 24) -> dict:
    return {"format": FORMAT, "nodes": NODES, "bank": bank(per_node), "per_node": per_node,
            "constants": {"base_x100": BASE_X100, "boost_x100": BOOST_X100, "cap_x100": CAP_X100,
                          "gain_x10": GAIN_X10, "streak_steps": STREAK_STEPS, "tau": TAU, "r_max": R_MAX}}


def schema_json() -> str:
    return json.dumps(SCHEMA, indent=2, ensure_ascii=False) + "\n"


# ---------- Kaggle: contest files and metric ----------
# questions.csv (public) · sample_submission.csv (public) · solution.csv (private, with Usage)

CONTEST_COLUMNS = ("id", "node", "topic", "kind", "difficulty", "prompt", "choices", "unit", "tol")


def competition(salt: str, per_node: int = 20, lang: str = "ja") -> dict[str, list[dict]]:
    """Contest files from a secret salt. Prompts are distinct across the whole contest.

    ``salt`` must be kept out of the repository: with it anyone can regenerate the answers."""
    if not isinstance(salt, str) or len(salt) < 8:
        raise ValueError("a contest needs a secret salt of at least 8 characters")
    seen: set[str] = set()
    questions, solution = [], []
    for n in NODES:
        got, i = 0, 0
        while got < per_node:
            if i > 2000:
                raise ValueError("could not find enough distinct questions")
            q = make(n["id"], i, salt)                     # distinctness is judged on the Japanese text, so both languages pick the same questions
            i += 1
            if q["prompt"] in seen:
                continue
            seen.add(q["prompt"])
            if lang == "en":
                q = make(n["id"], i - 1, salt, "en")
            qid = f"{n['id']}-{got:02d}"
            questions.append({"id": qid, "node": q["node"], "topic": q["topic"], "kind": q["kind"], "difficulty": q["difficulty"],
                              "prompt": q["prompt"], "choices": json.dumps(q.get("choices", []), ensure_ascii=False) if q["kind"] == "mcq" else "",
                              "unit": q.get("unit", ""), "tol": q.get("tol", "")})
            solution.append({"id": qid, "answer": q["answer"], "kind": q["kind"], "difficulty": q["difficulty"],
                             "tol": q.get("tol", ""), "Usage": "Public" if got % 2 == 0 else "Private"})
            got += 1
    return {"questions": questions, "sample_submission": [{"id": r["id"], "answer": 0} for r in solution], "solution": solution}


def contest_score(solution: list[dict], submission: list[dict], usage: str | None = None) -> float:
    """Score in [0, 1]: the octane gained, divided by what answering everything right would gain.

    The in-game cap (160) is not applied, so that a long contest keeps telling people apart.
    Answers are graded in id order, because the streak bonus depends on order.
    Wrong or missing answers cost nothing but break the streak."""
    rows = sorted((r for r in solution if usage is None or r["Usage"] == usage), key=lambda r: r["id"])
    if not rows:
        raise ValueError("no rows to score")
    got = {}
    for r in submission:
        if r["id"] in got:
            raise ValueError("duplicate id in submission")
        got[r["id"]] = r["answer"]
    if set(got) - {r["id"] for r in solution}:
        raise ValueError("submission has ids that are not in the contest")
    streak = best = 0
    gain = top = 0
    for i, r in enumerate(rows):
        d = int(r["difficulty"])
        top += GAIN_X10[d] * (10 + min(i, STREAK_STEPS))
        q = {"kind": r["kind"], "answer": float(r["answer"]) if r["kind"] == "numeric" else int(float(r["answer"])),
             "tol": float(r["tol"]) if r["tol"] != "" else 0.0}
        given = got.get(r["id"])
        if given not in (None, "") and q["kind"] == "mcq":
            try:
                f = float(given)
                given = int(f) if f == int(f) else None
            except (TypeError, ValueError):
                given = None
        if given not in (None, "") and check(q, given):
            streak += 1
            gain += GAIN_X10[d] * (10 + min(streak - 1, STREAK_STEPS))
        else:
            streak = 0
    return round(gain / top, 4)
