# Sonnet-Browser × カーナビ構想 — タスクとスケジュール（2026-12）

本日の広告（IQ Par スコアカード / QPU Pop Pass）を、そのまま **入口・進行表・座席** として使う計画です。

## 0. 前提と線引き

| 項目 | 方針 |
|---|---|
| 舞台 | **自前のオープンワールド都市サンドボックス**（以下「シティ」）。GTA の名称・地図・車両・アイテム・ロゴ・画面は使わない。「GTA 空間」は社内の発想メモとしてのみ扱い、成果物には出さない |
| ランチャー結合 | Rockstar Games Launcher には公開された連携 API が無く、フックや改造は利用規約違反・BAN の対象になり得る。**`LauncherAdapter` という抽象境界だけを作り**、実装は自前ランチャー（`ppc_sdk launcher`）のみ。他社ランチャーとの結合は、ライセンスか公式 API が得られた時点で別タスクにする |
| アイテム「ノートブック」 | シティ内の **自前アイテム** として設計（経済イベントの記録帳）。Kaggle ノートブック（代用: `chartui/ple-key-check`）の出力を読み込む「リプレイ」画面と対になる |
| IBM | ロゴ・承認の示唆なし。公開値（qubit 数・稼働状態）のみ。実機データは Kaggle のスナップショットから |
| 秘密情報 | `PPC_PASS_SECRET` 等は環境変数／Kaggle Secrets。チャットやリポジトリに置かない |

## 1. 入口：Pop Pass ログイン（実装済み — `ppc_sdk/passlogin.py`）

```
広告 ──QR/リンク──▶ https://<game host>/play?t=<署名付きチケット>&src=<チャネル>&next=/path
  iqpar     IQ Par スコアカード   → 最初の画面: scorecard（ホール＝オンボーディング課題）
  poppass   Pop Pass 座席ボード    → seat_board（座席＝QPU、卓＝東南西北）
  campaign  量子キャンペーン/League → league
  kaggle    ノートブック出力       → notebook_replay（アイテム「ノートブック」の再生）
  launcher  CLI ランチャー         → chapter_select
```

- 座席・バックエンド・期限は **署名された中身だけ** から決まる。`src` とリファラは最初の画面を選ぶヒントにすぎない。
- 1 枚 1 回（nonce を消費）。退役座席は「メモリアル」＝閲覧のみ。
- `next` は同じゲーム内のパスだけ。外部 URL は `/` に戻す。

### 様々な URL からの介入シミュレーション（`python -m ppc_sdk pass-login simulate`）

| # | 入口 | 結果 | 理由 / 印 |
|---|---|---|---|
| 1 | IQ Par 広告 QR | 通過 | 東卓 A → scorecard |
| 2 | Pop Pass ボード | 通過 | 南卓 B → seat_board |
| 3 | キャンペーン（Artifact） | 通過 | 西卓 C → league |
| 4 | Kaggle ノートブック（代用 URL） | 通過 | 北卓 D → notebook_replay |
| 5 | 同じチケットをもう一度 | 拒否 | already used |
| 6 | チケット内の座席を書き換え | 拒否 | bad signature |
| 7 | 期限切れ | 拒否 | expired |
| 8 | そっくりドメイン | 拒否 | not a game host |
| 9 | 公開ホストで http | 拒否 | not a game host |
| 10 | `javascript:` URL | 拒否 | scheme refused |
| 11 | `next=https://evil…` | 通過 | ⚑ next を / に戻す |
| 12 | `next=//evil…` | 通過 | ⚑ next を / に戻す |
| 13 | `next=/round/1/seat` | 通過 | そのまま |
| 14 | src=campaign だがリファラは Kaggle | 通過 | ⚑ 不一致を記録（特典は付けない） |
| 15 | 他アカウントのノートブックから | 通過 | ⚑ foreign referrer |
| 16 | `game_qubits=999` を付加 | 通過 | ⚑ 無視（ゲーム値は URL から入らない） |
| 17 | チケット 2 枚 | 拒否 | repeated parameter |
| 18 | チケットなし | 拒否 | no ticket |
| 19 | 退役座席 | 通過 | view（閲覧のみ） |

テスト: `tests/backend/test_passlogin.py`（16 件）。

## 2. タスク（広告との対応つき）

| ID | タスク | 使う広告素材 | 成果物 | 完了条件 |
|---|---|---|---|---|
| T1 | Sonnet-Browser 骨組み：モノクロのロゴとテキストだけのアシスタント欄＋コメント欄 | ― | `desktop/sonnet/index.html` | 白黒 2 色・幅 360px でも崩れない |
| T2 | ブラウザに `/play` ログインを組み込む（チケット → 卓と最初の画面） | Pop Pass チケット | T1 に統合 | §1 の 19 ケースをブラウザ側でも再現 |
| T3 | IQ Par をオンボーディングに：ホール 1–4 ＝ 初回 4 課題、PAR＝目安手数 | IQ Par スコアカード | scorecard 画面 | ストローク記録が ppcinput/1 で往復する |
| T4 | アイテム「ノートブック」：シティ内の経済イベント（売買・移動・燃料）を記録し CSV/JSON 出力 | ― | `ppc_sdk/notebook_item.py` | Kaggle 出力と同じ形式でリプレイ可能 |
| T5 | カーナビ試作：区画＝4 卓（東南西北）、経路＝ホール、PAR＝想定所要、ストローク＝実際の区間数 | IQ Par＋4 卓 | 経路計画 CLI | 古典ソルバで経路を出し、ホール表示 |
| T6 | 経路最適化の「座席」：Pop Pass の座席ごとに解法を割当（既定は古典。QPU はスナップショットで稼働中の座席のみ） | Pop Pass 座席 | `qpu-check` 連携 | 稼働状態は Kaggle の `qpu.json` 由来のみ |
| T7 | `LauncherAdapter` 境界：起動・終了・セーブ受け渡しの最小インターフェースと、自前ランチャー実装 | ― | `ppc_sdk/launcher_adapter.py` | 他社ランチャー実装は空（ライセンス待ち）と明記 |
| T8 | ホワイトペーパー WP-02「ハープとピッキングハーモニクスで読む量子暗号」：§1 の表・弦の幾何・ランチャー | 全部 | `docs/whitepapers/WP-02_harp_pinch_bb84/` | 数値はコード出力（`numbers.json`）のみ。比喩の限界を併記 |

## 3. スケジュール（案）

| 週 | 日程 | タスク | 並行して片付けるもの |
|---|---|---|---|
| W1 | 12/07–12/11 | T1, T2 | Kaggle：Secrets を付けて `ple-key-check` を Save Version → 出力確認 |
| W2 | 12/14–12/18 | T3, T4 | Model Garden 価格を `ple-harness/analysis/prices.json` へ（公式ページから） |
| W3 | 12/21–12/25 | T5, T6 | IBM スナップショットで座席照合・Pop Pass ボード再生成 |
| W4 | 12/28–01/08 | T7, T8 | PLE dev 実行（Docker が使える環境）→ 図 2・図 3 |

## 3.5 アイデア（未スケジュール）
- **I-1 二つの検索結果から学習するアシスタント**：
  - 検索結果の上位の背後にある 2 件を比べ、利用者がどちらを開いたか、滞在時間（音価）、戻ったか（反復記号）から好みを学ぶ。
  - 前提：
    - 検索結果は公式の検索 API で取得する（Google 検索のスクレイピングはしない。利用規約違反になるため）；
    - 学習データは端末内の楽譜（sonnetscore/1）だけで、クエリ文字列は残さない。
  - 楽譜の「1番・2番カッコ」（同じ場所で分かれる二択）で、2 件の分岐を表す案。

## 4. 未決事項
- 公開するゲームホスト名（今は `play.example.test` を仮置き。`PPC_GAME_HOSTS` で切替）
- カーナビの対象地域：実在都市の地図データを使うなら、ライセンスを確認する（OpenStreetMap なら ODbL の表示義務）
- 他社ランチャー連携：公式の連携手段があるかどうかを先方に問い合わせるかどうか

## 5. 進捗

### W1（12/04 着手）— T1・T2 完了
- 資料「Sonnet-Score-API and Sonnet-Browser IDEA」(4 ページ) から採用したもの：
  - 音価の格子：全・2分・4分・8分・16分 → 滞在時間の音価；
  - 反復・ダ・カーポ・セーニョ・コーダ → 移動の記号；
  - `‖: Text` 型のモノクロロゴ。
  - 参考シートやキャラクター画像、顔のシルエットは使わず、ロゴと音符は自前の図形で描画。
- `ppc_sdk/sonnetscore.py`（sonnetscore/1）：
  - セッションを楽譜にする。σ＝HMAC-SHA256（`SONNET_SIGMA_KEY`）。
  - クエリ（チケット）は記録しない。
- `desktop/sonnet/index.html`：
  - モノクロのブラウザ：アドレス欄、アシスタント（五線＋テキスト楽譜、気づき）、ページ別コメント欄。
  - `/play` のチケット事前チェック（署名と使用済みの判定はサーバー側）。
- `desktop/sonnet/entry_cases.data.js`：`pass-login simulate --js` で生成。
  ブラウザの事前チェックは Python の判定と 19/19 一致。
- テスト `tests/backend/test_sonnet.py`（6 件）：
  - JS と Python の楽譜が 40 セッションで一致；
  - ログイン後の楽譜にチケットが残らない；
  - 幅 360px で横スクロールなし。
- 未着手：
  - 「Google 検索結果の背後ふたつを学習」は W1 では扱っていない（検索結果のスクレイピングは行わない）。
    アシスタントの気づきは楽譜に基づく規則のみ。

### W2（12/04 前倒し）— T3・T4 完了
- **T3 IQ Par オンボーディング**（`ppc_sdk/onboarding.py`＋ブラウザ）：
  - 4 ホールの中身：
    - H1 カードを開く（PAR 3）
    - H2 𝄋 を付ける（PAR 3）
    - H3 チケットで入場（PAR 4）
    - H4 コメントを書いて保存（PAR 5）
  - 打数＝操作回数。結果は通常の ppcinput/1 スコアカードとして出力（`python -m ppc_sdk onboarding LOG`）。
  - コメント本文は記録せず、文字数だけ。
- **T4 ノートブック（アイテム）**（`ppc_sdk/notebook_item.py`、notebook/1）：
  - 経済イベントの台帳：buy / sell / fare / fuel / toll / move、区画は東南西北、経路区間（leg）つき。
  - 各行に前の行のハッシュを連鎖させ、改ざん・削除・入れ替えを検出する。
  - `replay` で残高・在庫・区画別支出を再生。CSV（BOM 付き）。
  - ブラウザの「ノートブック・リプレイ」画面で再生できる（サンプルの金額は架空）。
- **軽量拡張子 `.sntab`**（`ppc_sdk/sonnettab.py`）：
  - 1 小節 1 行、URL は表に 1 回だけ。
  - 任意で TAB 位置（弦.フレット）と経路区間（`>L2`）を音符に付けられる。カーナビでのリミックス用。
  - 実セッションで JSON の 35 % 未満（サンプル 130 B 対 580 B）。σ 署名もそのまま保持。
  - 変換：`python -m ppc_sdk sntab FILE`。
- **公開**：claude.ai で試せるページ https://claude.ai/artifact/Upqygk72hESkDgwvgesYbd
  - 書き出しはページ内にも表示する（Artifact 内ではダウンロードができないため）。
- **テスト** `tests/backend/test_w2.py`（24 件）：
  - ブラウザと Python で、オンボーディング判定 60 ログ、`.sntab` 書き出し 60 楽譜が一致；
  - UI で 4 ホール完走（6 打 / PAR 15）。
- **W1 の残り：Kaggle Secrets**
  - シークレットの値は Kaggle の画面でしか紐付けられない（API では不可）。利用者の操作待ち。

### W3（12/05 着手）— カーナビ楽器：12 穴オカリナ
- **楽器**（`ppc_sdk/ocarina.py`）：
  - 12 穴アルト C の自前設計（容積 62 cm³、肉厚 3 mm）。参考写真のメーカーロゴやゲームの紋章は使っていない。
  - ヘルムホルツ共鳴 f = c/2π·√(K/V) から各穴の径を計算した（1.9〜10.7 mm）。
    穴を順に開けると A4→F6 のハ長調がちょうど鳴る。
  - 半音は 4096 通りの組み合わせから探索。A♯4 と C♯5 は半穴が必要（表で ½ と表示）。
- **入力**：
  - カメラ（ハンドトラッキング）：
    - 「手前」＝目線カメラで、左右はそのまま；
    - 「鏡面レンズ」＝正面カメラで、生の映像は左右反転（表示用に反転済みかも指定できる）；
    - 指先が穴の上にあれば「押さえている」。
  - 親指穴は裏側でカメラに写らない → マイクの音高（自己相関）から推定（`fuse`）。
- **車との連動**：
  - 車輪 4 回転で 1 拍（タイヤ径 0.63 m、60 km/h で ♩=126）。
  - 雨量の区分（弱 <2.5 / 並 <7.6 / 強 <50 / 激しい ≥50 mm/h）で音価が 2分→4分→8分→16分。
- **モニター**：ブラウザの「オカリナ・モニター」（sonnet://carnav/ocarina）。
  - 幾何学的なモノクロ描画：釉薬のハイライト、雨粒が当たると波紋が出る、車輪が回る、運指が光る。
  - 音も出せる（クリック後）。
- **`.sntab` の拡張**：オカリナ運指を `%hhh`（12 ビット）で記録。例 `q%07f>L2`。
  - 書き出しは `python -m ppc_sdk ocarina phrase --speed 60 --rain 12`。
- **テスト** `tests/backend/test_ocarina.py`（22 件）：
  - 全音階が 0.01¢ 以内；
  - 穴径 1.5〜12 mm；
  - 鏡面＝左右反転で、手前と同じ穴判定；
  - マイクの音高 ±15¢；
  - 親指推定；
  - ブラウザと Python で、テンポ・音価・.sntab が一致。

### W4（12/05 着手）— T7 ランチャー接続・T8 WP-02
- **T7 `ppc_sdk/launcher_adapter.py`**：
  - `LauncherAdapter` の 4 操作は available / launch / handoff / close。
  - `LocalLauncher`（自前サンドボックス）の各操作：
    - launch：passlogin.admit で URL を検査する。チケットは 1 回限り。
    - handoff：notebook/1 の鎖と楽譜を検証し、`notebook.json`＋`score.sntab` を書く。
    - close：handoff 後の改変を検出し、`manifest.json`（launchsession/1）を書く。
  - `ThirdPartyLauncher` は licensed=False で、全操作を `NotLicensedError` で拒否する。登録は `local` だけ。
  - `python -m ppc_sdk adapter list|demo`
- **`ppc_sdk/harmonics.py`**：
  - 理想弦の倍音、ピッキングハーモニクス（clarity と level_db の二つで評価）、ハープの幾何、BB84 模擬。
  - `python -m ppc_sdk harmonics pinch|numbers|figures`
- **T8 WP-02**：`docs/whitepapers/WP-02_harp_pinch_bb84/`
  - 中身：paper.md、numbers.json、図 1（ピンチの節）、図 2（ハープ）。
  - 譜例（3 弦 5 フ P.h → 7 フ P.h＋Cho）では、手の位置が同じだと倍音が小さすぎて鳴らない。1/4 点へずらすと E6 が戻る。
  - 比喩が壊れる 5 点を本文に明記：古典系・複製可能・射影でない・チョーキングは基底でない・定数は仮置き。
- **テスト** `tests/backend/test_harmonics_launcher.py`（16 件）：
  - コミット済みの numbers.json・SVG・本文の数値がコードの出力と一致する。
- **残り**：
  - PLE dev 実行（図 2・図 3）。
  - 録音による w・閾値の較正。
  - 実機 QPU での BB84（Kaggle Secrets の設定後）。

### σ2（12/05）— 利用者ごとの署名鍵
- 方針：
  - 楽譜への署名は、各利用者が自分の端末で作る Ed25519 鍵で付ける。
  - 配布するのは仕様と検証コードだけ。共有 HMAC 鍵（σ1）は利用者に配らない。
  - `GEMINI_API_KEY` は当面「利用者自身が Sonnet を拡張するための鍵」として扱い、本人確認や署名には使わない。拡張用の鍵の種類（API・ミニゲーム SDK など）とコンペ向けの拡張は、製品版の公開前に別途議論する。
- 署名文字列：`s2:<公開鍵>:<署名>`。署名対象は `sonnetscore/1 sigma2\0` ＋ 正規化した楽譜。
- バックアップ：
  - BIP39（英語 2048 語）→ PBKDF2-SHA512 → SLIP-0010 ed25519、パス m/8017'/0'/<account>'。
  - 8017 は本プロジェクト独自の番号で、ウォレットの鍵とは一致しない。
- 実装：
  - Python：`ppc_sdk/sigma2.py`。CLI は `python -m ppc_sdk sigma2 new|id|sign|verify|data`。
  - ブラウザ：`desktop/sonnet/sigma2.js`（WebCrypto）と「署名の鍵」ページ（sonnet://keys/）。
  - ブラウザ側の秘密鍵は取り出せない CryptoKey として IndexedDB に保存する。
- テスト `tests/backend/test_sigma2.py`（16 件）：
  - BIP39・SLIP-0010・RFC 8032 の公開テストベクトル。
  - チェックサム誤りの検出、改ざんの検出、登録済み鍵 ID の照合。
  - ブラウザと Python が同じ鍵・同じ署名バイトを出すこと。
- 未定：
  - サーバー側で公開鍵を登録する手順（Pop Pass ログイン時に席と鍵 ID を結び付ける案）。
  - 他のアドレスとの紐付け（チャレンジへの署名方式）。

### Pop Pass ログイン時の公開鍵登録（12/05）— keyreg/1
- 流れ：
  1. `passlogin.admit` で入場が通る。
  2. サーバーがチャレンジを発行する（5 分・一回限り。round・席・backend・ホストを含む）。
     - HMAC 鍵はチケット用とは別に、サーバー秘密から導出する。
  3. 端末が σ2 鍵で `sonnet keyreg/1\0` ＋ チャレンジに署名し、`{challenge, pub, sig}` を返す。
  4. サーバーが公開鍵を席に登録する。
- 規則：
  - 1 席・1 ラウンドに鍵は 1 本。同じ鍵の再登録は変化なし。
  - 別の鍵への差し替えには、旧鍵の承認署名（endorse）が必要。鍵をなくした場合は管理者が `revoke` する。
  - 閲覧専用（メモリアル）席にはチャレンジを出さない。
  - 登録簿（keyregistry/1）に入るのは公開鍵と鍵 ID だけ。操作ログ付き。
- ランチャーとの接続：
  - `LocalLauncher(registry=…, require_sigma=…)` は launch 時にチャレンジを付け、`register_key` で登録する。
  - handoff では、σ2 署名がその席の登録鍵によるものか確かめる。署名者はマニフェストに記録する。
- ブラウザ：入場ページに「この席に署名の鍵を登録」欄（チャレンジを貼る → 登録リクエストの JSON を作る）。
- CLI：`python -m ppc_sdk keyreg show|revoke REGISTRY`。
- テスト `tests/backend/test_keyreg.py`（11 件）：
  - 単回使用と期限切れ。
  - 偽造チャレンジ、ログインチケットの流用、席の書き換え。
  - 公開鍵とすり替えた署名。
  - 承認なしの差し替え、他人の承認の流用。
  - 管理者による無効化。
  - ブラウザが作ったリクエストを Python が受理し、バイト単位で一致すること。
- 未定：
  - 実サーバーの HTTP API（`POST /keys` など）とレート制限。
  - 登録簿を複数のサーバーで共有する方法。

### サーバー API（12/05）— `/api/v1/pass/*`（`pinkpop/pass_api.py`）
- `POST /login {url, referrer?}`：
  - `passlogin.admit` を実行する。使用済みのチケットは `<data>/pass/spent.json` に残り、再起動後も有効。
  - プレイ席の応答にはチャレンジを付ける。
- `POST /keys {challenge, pub, sig, endorse?}`：鍵を登録する。
  - 応答：201 登録・差し替え／200 変化なし／409 使用済み・別鍵あり／410 期限切れ／400 署名不正／422 形式不正。
- `GET /keys/{round}/{seat}`：公開鍵と鍵 ID を返す（公開情報）。
- `POST /verify {round, seat, score}`：σ2 署名がその席の登録鍵によるものか確かめる。
- `DELETE /keys/{round}/{seat}?reason=`：管理者が登録を消す（QPU_ADMIN）。
- 認証と制限：
  - プレイヤー向けの窓口にはトークン不要。チケットまたはチャレンジそのものが認証になる。
  - POST は送信元アドレスごとに毎分 20 回まで（`PASS_RATE_LIMIT`）。
  - `PPC_PASS_SECRET` が未設定なら 503。
- PinkPop サービスに組み込み済み。テスト：`tests/backend/test_pass_api.py`（9 件）。
- 実サービスを起動し、HTTP で入場 → 登録 → 照会 → 検証 → 再入場拒否 → 管理者による無効化まで確認した。
- 未定：
  - ブラウザからの直接送信（同じオリジンで配信するか、CORS を許可するか）。
  - レート制限を複数のプロセスで共有する方法。

### 応答コードの絵（12/05）— `ppc_sdk/status_art.py`
- `POST /keys` の各応答にモノクロの絵を付けた。
  - 応答ヘッダー `X-Pass-Art` が絵の場所を示す。絵は `GET /api/v1/pass/art/{code}.svg` で取得できる。
  - pydantic が返す 422 にも同じヘッダーを付ける。
- 絵の内容：
  - 201：リボンの結び目が、二つの音符をつなぐタイになる（席と鍵が結ばれた）。
  - 200：オカリナと simile 記号（前と同じ）。
  - 409：一つの席を狙う二つのオカリナと「使用済」の印。
  - 410：毎週の保守スコア（実際の sonnetscore/1）。backup・keyid・verify・device・log を ‖: :‖ で繰り返し、年に一度 Coda で鍵を差し替える。
  - 400：虹彩の中を楽譜記号とタブ譜が流れる目（アニメーション）。瞳孔に ×。
  - 422：モニターが並ぶ会場。各画面に記号や楽器があり、中央の一台だけが {?}。
- 参考写真の扱い：
  - 写真の人物・肖像・商標・ロゴ・作品の絵柄は使わない。形の発想だけを借りて、図形から描き起こした。
  - 該当する写真：髪留めの広告（実在人物の肖像権・商標の表示あり）、絵付けオカリナ、オークション会場。
- 保守スコアの書き出し：`python -m ppc_sdk status-art maintenance`
- ブラウザ：「署名の鍵」ページに 6 枚の絵と保守スコアを表示する。ライト・ダーク両方のテーマに対応。

### ブラウザから直接登録・GUI 改装・カーナビ地図（12/05）
- 直接送信：
  - 入場ページの「サーバー」欄にゲームサーバーの https オリジンを入れて「送信」を押す。
  - 処理は `POST /login` → この端末の鍵でチャレンジに署名 → `POST /keys` の順。
  - 結果のコードとその絵をその場で表示する。
  - 送信先の制限：https（ローカルなら http）で、しかも許可済みのホストに限る。
  - Cookie は送らない（`credentials: omit`）。
  - チャレンジを手で貼り付ける従来の方法は「手動」の折りたたみの中に残した。
- CORS：
  - `PASS_CORS_ORIGINS` に書いた完全一致のオリジンだけに `/api/v1/pass/*` の CORS 応答を返す。
  - `*` は起動時に拒否する。DELETE は CORS に含めない。
  - `X-Pass-Art` をブラウザから読めるように公開する。
- GUI：
  - 地図エディタ風の構成にした：暗い上部バー、左サイドバー（ページ／楽譜タブ・件数・データ一覧）、下部ステータスバー（♩=BPM・音数・URL）。
- カーナビ地図 `sonnet://carnav/map`（`desktop/sonnet/map.js`）：
  - 架空の都市（地名 14、東西南北の区）を、利用者の Mapbox スタイルの配色（淡い地面・橙の道路・字間の広い区名）で描いた。
  - 点線の環状路が 410 の保守スコア：backup 鍵屋 → keyid 駅前 → verify 図書館 → device 工房 → log 時計台 を毎週繰り返し、年に一度 Coda で灯台（rotate）へ。
  - 青い線が走行ルート。オカリナ型の車がその上を走る。
  - レイヤーの表示切替・拡大縮小・ドラッグでの移動ができる。
  - Mapbox GL（任意）：公開トークン（pk.）とスタイル URL を入れたときだけ、mapbox-gl@3.4.0 を読み込む。
    - トークンとスタイル URL は保存しない。
    - アカウント名はリポジトリに書かない。
    - それまで外部への通信はしない（テストで確認：`tests/backend/test_map_page.py`）。
- テスト：
  - `tests/backend/test_pass_browser.py`：CORS の許可と拒否、実サーバー 2 台を立てたブラウザ送信で 201 → 200 → 使用済み 403、許可外ホストの拒否。
  - `tests/backend/test_map_page.py`

### 2 つの Gemini 鍵・白基調ヘッダー・BIP だけの入場（12/05）
- 鍵の役割分担（`ppc_sdk/candy.py`、ブラウザ版 `desktop/sonnet/candy.js`）：
  - `GEMINI_API_KEY`：プレイヤー自身の鍵（Sonnet を自分で拡張する用）。
    - ヘッダーの「Gemini 鍵」から入れる。
    - ページのメモリにだけ置く。localStorage・IndexedDB・楽譜・アドレス欄には書かない。再読み込みで消える。
    - 外に出るのは「接続確認」を押したときだけで、送り先は Google の Gemini（`x-goog-api-key` ヘッダー）に限る。
  - `GEMINI_CANDY_FLASH__API_KEY`：Sonnet-Score 側で保守する Candy Flash 用の鍵。
    - 旧 ChartUI の `add_gemini_flash_key`（`cure_oracle/sonnet_score_public_engine.py`、api v2.0）の後継として置く。
    - 値はブラウザに届かない。ブラウザに出るのは状態だけ。
    - リポジトリ内にこの名前の環境変数は無かった（検索で確認）。今回新しく定めた。
- Placeholder の規則：
  - Candy Flash の鍵の値が `Placeholder`（または未設定）の間は、合成データで動かす。
  - 合成データは σ2 の鍵 ID から `sha256("gemini-candy-flash/2.0\0<key_id>\0<i>")` で作る。
  - 形式は GeminiFlashKey と同じ（key_id `synthetic-…`、player_id `bip:<key_id>`、benchmark_score 0.700–0.990、event_type、tick）に `synthetic: true` と `source: "Placeholder"` を加える。
  - Python とブラウザで同じ値になる（テストで確認）。計測値ではない。
- Kaggle：`key_check.py` に `candy_flash` を追加した。状態だけを出し、値は出さない。
  - `Placeholder` なら mode=synthetic で、外部への呼び出しはしない。
- CLI：`python -m ppc_sdk candy status|synth|bip <key_id>`
- ヘッダー：
  - 白基調に戻した。暗いテーマでは黒基調。
  - 下端に石膏型の列をかたどった細い帯を入れた（オカリナ工房の写真から借りた模様の発想のみで、写真は使っていない）。
- BIP だけの入場 `sonnet://pass/bip`（練習モード・席なし）：
  - 工程：1 粘土（単語）→ 2 成形（鍵）→ 3 穴あけ（鍵 ID から決めた 10 穴の指紋）→ 4 型に並べる（端末への保存は任意）→ 5 試奏（署名・検証・Candy Flash の合成記録）→ 6 本番へ（チケットで席に登録）。
  - 工程名はオカリナづくりにたとえたもので、暗号の処理そのものは σ2。
  - できないこと：席に座る、POST /keys（チケットのチャレンジが必要）、ラウンドの成績。
  - 作った鍵は「署名の鍵」ページとチケット入場にそのまま引き継ぐ。
- テスト：`tests/backend/test_candy.py`（規則・形式・Python とブラウザの一致・自分の鍵が保存されないこと・送り先・BIP の工程）。

### カーナビ・クイズ（COMMAND 01）と 2 つの Gemini 鍵の正体（12/05）
- クイズ `carquiz/1`（`ppc_sdk/quiz.py`、`ppc_sdk/data/carquiz.schema.json`、ブラウザ `quiz.js`）：
  - 行き先は 5 拠点（陸 4・海 1）。選ぶと、地殻の硬さ・自噴圧・岩塩のキャップ・流体の流れのクイズを JSON（`carquiz/1`）で作る。
  - 問題は教科書的な力学（静水圧、孔隙圧比、坑口圧、ダルシー則、岩塩クリープ、玄武岩の掘削、沈み込み帯）。数値問題の答えは式から計算し、テストで別の式でも確かめた。
  - 5 問はドライバーの σ2 鍵 ID から決まる（同じ鍵なら再読み込みしても同じ組、別の鍵なら別の組）。
  - 状態：オクタン価は 98.00 から、正解ごとに難度別（+2.0 / +3.0 / +4.5）に連続正解の倍率（最大 ×1.5）をかけて加算、上限 160。140 以上でブースト。
    - 最適化率 = 0.35 × (1 − exp(−(オクタン価 − 98)/30))。地図の車の所要時間（28 秒）にかけて速くなる。
    - 不正解は連続がゼロに戻るだけで減点なし。同じ問題文は 1 回しか数えない（稼ぎ防止）。
    - 計算は整数（1/100 点）で行い、Python とブラウザが一致する（テストで確認）。
  - 資料の「設定」（自動形成ハイオク油田・マントル・コンジット・オクタン価 140 超）はゲームの設定で、確立した科学ではない。最適化率も実際の経路・Mapbox・QPU の計測ではない。
  - 問題と答えをクライアントが持つので練習用。ランキングに使う採点はサーバー側で行う。
- 2 つの Gemini 鍵の正体（`ppc_sdk/keysim.py`）：
  - Gemini の鍵は Google Cloud のプロジェクトのもので、身元を表さない。身元は σ2。Google ログインは「1 人 1 鍵（ラウンドごと）」の確認だけに使う（`Linker`、ID は塩付きハッシュ）。
  - 本物の鍵を全員に配る案（A）は、1 人が漏らすと共有の枠が尽きる。シミュレーション（200 人・14 日・400 回、前提は出力に付く）で可用率は平均 52.6%。
  - `GEMINI_CANDY_FLASH__API_KEY` は Google の鍵ではなく、Sonnet-Score が発行する `candy1.<claims>.<署名>`（Ed25519、1 人ずつ・用途 `candy-flash`・回数上限・期限、σ2 鍵 ID 入り）。公開鍵で圏外でも検証できる。本物の Gemini 鍵はサーバー側に置く（B）。
  - 自分の鍵だけ（C）は影響が本人に閉じるが、Sonnet 側では誰の鍵か分からず、止めることも検証もできない。
  - シミュレーションの数値は仮定つきのモデル出力。下 4 つの性質（誰の鍵か分かる等）は設計から決まる。
  - Kaggle の採点実行でインターネットに出られるかは、コンペの規約による。要確認。
- CLI：`python -m ppc_sdk quiz ride|schema|data`、`python -m ppc_sdk keysim`
- テスト：`tests/backend/test_quiz.py`、`tests/backend/test_keysim.py`

## 検索装置の配置（2026-12-20）
コード：`desktop/sonnet/searchbay.js`、地図ページ（`map.js`）の「検索装置の配置」パネル。テスト：`tests/backend/test_searchbay.py`。**通信はしません**：URL を作って確認するだけです。

- **4つの表記**（原文のまま保持し、`(A):(B)` に分解）
  - ChartUI 検索エンジン：`(IF:MENTE(MetaのSAM 3（Segment Anything Model 3）)):("placeholder")`。分割装置は `placeholder` のまま未接続（呼び出しなし）。
  - MENTE 装置検索エンジン：`(.ChartUI):(retest or main(API))`
  - Sonnet browser：`(API-A to URL B):(API-B to URL A)`。`crossWire` が A→B と B→A の交差配線に分け、同じ API・同じ URL を2回使う配線は拒否します。
  - Sonnet と Chair ring-D の入出力：`string("ありがとうございます"):("おはようございます")`（文字列の対として保持）
- **Mapbox**：検索（geocode v6）と経路（directions v5）の URL。公開トークン（`pk.`）だけ受け付け、`sk.` は拒否。表示は `access_token=pk.••••` に伏せます。既存の Mapbox GL 表示（任意・トークンはメモリのみ）はそのままです。
- **PurpleAir**：センサー一覧（bounding box とフィールド名）の URL。キーは URL に入れず、送信時にヘッダ `X-API-KEY` に付ける設計です。
- **空き枠**：`shopping`（ショッピング）と `sports_travel`（スポーツ旅行）は予約済み・未接続。`register` は名前・ドメイン・キーの置き場所（header/query/none）・`build()` が揃ったものだけを受け付け、同じ枠の二重登録は拒否します。
- 注意：エンドポイントの形は両社の公開ドキュメントの記憶から書いたもので、この環境（両ホストは許可外）では**確かめていません**。実際に送る処理（`fetch`）は未実装です。
- 未実装：MR/VR の画面、2人のシルエットの両側に比率を出す円グラフ、マトリックスチャートのホログラム転写。円グラフに出すのは空気質などの測定値だけで、健康についての助言は含めません。シルエット処理は `cure_oracle/qpu_lego/silhouette.py` が受け持ちます。

## 地図内の検索装置とネット用検索の層（2026-12-20）
コード：`desktop/sonnet/mapsearch.js`、`netsearch.js`、地図ページの検索欄、`sonnet://search/`。テスト：`tests/backend/test_mapsearch.py`。外への通信はありません。

- **地図の検索**：`東京駅から愛知県上空` のような文を、出発地・目的地・上空かどうかに分解（`tokyo to nagoya`、`A→B` も可）。座標表は 12 か所で、約 1 km の精度の近似（手入力・未照合）です。
- **平面（Mapbox 風）**：メルカトル図上の直線と、実際の大圏の曲線。東京駅→愛知県庁は大圏 265.1 km、初期方位 258.7°、平面の直線との最大差は約 0.98 km。1 km の差は見えないので、**図では ×29 に拡大**し、上空の弧（最高 10,000 m）の高さも**誇張**して描き、ともに図の中に断り書きがあります。
- **スピン軌道（PurpleAir 風）**：経路に沿ってらせんを描き、半径が PM2.5 の質量濃度、色が濃さ。回転は動きます。
- **質量**：断面 1 km² の管の中の PM2.5 質量 ≈ 濃度の積分。1 km³ = 10⁹ m³、1 µg/m³ × 10⁹ m³ = 1 kg なので、1 km³ の枠の質量（kg）は濃度（µg/m³）と同じ数になります。
- **濃度は検索語から作った合成の曲線で、測定値ではありません**（同じ検索語なら同じ曲線）。実測の PurpleAir には自分のキーと取得処理が必要で、まだ作っていません。
- **ネット用検索の層**：下から順に 地図の検索装置（稼働）→ Sonnet ページ検索（稼働）→ ショッピング枠・スポーツ旅行枠（予約済み・未接続）→ MENTE 検索装置・ChartUI 検索装置（登録のみ・停止。順に起動）。アドレス欄に URL でない文字を入れるとこの検索に入ります。インターネット全体の検索はしません。

### MENTE 検索装置を起動（2026-12-20）
`desktop/sonnet/mentesearch.js`。層の状態は 地図・ページ検索・**MENTE（稼働）**、予約枠 2 つ、ChartUI（停止）。
- 地図の答えに、**1 セルにつき 1 係数**の 8 セルのベクトルを付けます（レイアウト `search-device` v1 = 64 qubit を 8 セル）。セルは 距離・方位・平面との差・高度・PM2.5 の最小/平均/最大・質量で、どれも結果の算術（permille の整数）です。地名の検索は緯度と経度の 2 セルだけを使い、残りは 0。
- 指紋は `cure_oracle/qpu_lego/layout.py` の `mente_commit` と同じ `mv1:` ＋ 16 桁。Python と JavaScript の値が一致することをテストで確認し、`slots.rolling_code` の MENTE 指紋としても使えます。
- モード（メモの `(.ChartUI):(retest or main(API))`）：`retest` は検索を最初からやり直して指紋の再現を確認し、受け取った指紋があれば一致も見ます。`main`（API）は未接続で、何も送りません。
- 限界：検索は決定的なので `retest` は再現性の確認です。三角関数の丸めで実行環境ごとに境界の値が 1 permille ずれる可能性があります（その場合は指紋が変わるので、環境をまたぐ照合は同じエンジンで）。
- 未実装：地図ページの検索欄への指紋表示、ページ検索の答えへの MENTE ベクトル（今はそのまま通過）、ChartUI 検索装置の起動。

### ChartUI 検索装置・論文フレーム・地図の指紋（2026-12-21）
コード：`desktop/sonnet/chartui.js`、`paperframe.js`、`sonnet://paper/`（論文フレーム）。テスト：`tests/backend/test_mapsearch.py`。通信はありません。ChartUI 検索装置は、今回のご依頼（二語検索の中身）に合わせて稼働にしました（`netsearch.js` の状態を `off` に戻せば止まります）。

- **地図の検索欄に MENTE の指紋**：経路にも地名にも `search-device:… · mv1:…` を出します。
- **ChartUI の二語検索**：`ペンギン 骨格`（19 点）、`ペンギン 表皮`（3 点）、`ペンギン 骨格(19) 表皮(3)`（22 点）、`オカリナ …`。処理は Python の `silhouette.py` を JavaScript に移したもので、全フレーム・全トラックの点が Python と一致することをテストで確認しています。
- **SAM 3**：本物の分割 API は未接続（`sam3` の枠だけ）。実際に使うには、あなた自身のアクセスが必要で、リポジトリには鍵を入れません。今動いているのは合成データ（`toy-local`）です。
- **軌道のリテスト**：9 フレームのトラックから 8 セルのベクトル（トラック数・フレーム数・平均速度・最大速度・合体したフレームの割合・骨格の外接枠・表皮の広がり・面積）を作り、指紋 `mv1:`（レイアウト `penguin-orbit`）を 2 回計算して一致を確かめます。
- **ゲーム遷移（論文フレーム）**：視線（ChartUI）→ MENTE デュアル検索 → 白書の枠 → 二人の署名。順番を飛ばすと拒否。二人の科学者 A・B（FIKU）の対話は、実際の値（点数・FIKU・指紋）を差し込むテンプレートで、使える差し込み枠は 5 つだけです。
- **MENTE デュアル検索**：左が ChartUI の軌道の指紋、右が記号の検索（FIKU の形 7 種と希少金属 14 種）。合体が起きていれば `knot` を提案します。両者から対の指紋 `md1:` を作ります。
- **知識の注入**：科学者 B が書き足せるのは 120 字・8 行まで。本文は文字として表示し、マークアップにはしません。署名前の編集は署名を無効にします。
- **署名**：二人が同じ枠（`paperframe/1`）に、別々の鍵で署名したときだけ「署名済み」。同じ鍵を二度使うと拒否。署名は Python の `ppc_sdk/sigma2` で検証できることをテストで確認しています。鍵はこのページのメモリで作る実演用です。
- **ニュース枠（クラシック・バレエ音楽）**：予約済み・未接続です。最新情報を出すには、実際のニュース提供元（利用条件・配信形式）と取得処理が必要で、まだ決まっていません。オフラインの私は最新の情報を知らないので、内容を作って載せることはしません。
- 未実装：実際の SAM 3 API、ニュースの取得、論文本文の執筆（枠だけ）、署名の保存や共有、ChartUI と MENTE のチャートグラフ装置の描画（点と指紋の表示まで）。
