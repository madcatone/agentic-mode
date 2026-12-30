# agentic-mode（繁體中文）

一套**文件契約**，讓任何協作者——不論是人還是 agent、用哪個工具、**沒有任何對話歷史**
——都能讀懂任何一個 repo。它是一小組分層、互相交叉引用、以穩定 ID 串接的文件，外加一支
以 config 驅動的檢查器與 CI 閘門，用來防止這些文件與程式碼失去同步。

本 repo 是這套方法論的**正典（canonical source）**。下游拷貝（Claude Code plugin、
vendor 進你自己 repo 的 subtree）都應該**從這裡同步**——見
[轉接層](#轉接層adapters)與[正典來源](#正典來源)。

> English version: [README.md](README.md)。本檔與英文版資訊等價。

## 為什麼

對話歷史不是耐久的載體。只要換一個協作者——不同的人、不同的 agent、新的 session
——所有只存在於對話裡的東西就消失了。團隊常用一份 `NOTES.md` 硬撐，把契約、指南、
狀態、流程全混在一起，直到沒人知道哪一段才是權威，然後它就腐爛了。

agentic-mode 用三個原則解決這件事（完整教義見
[`doctrine/BOOTSTRAP-CORE.md`](doctrine/BOOTSTRAP-CORE.md)）：

1. **分層、不重疊的文件。** 每個檔案只做一件事；每個事實只有一個正典所在地，用交叉
   引用而非在多處各自成為獨立權威。
2. **每個行為都有穩定 ID。** 需求以 `PREFIX-001` 編號；使用者指南、驗證區塊、commit、
   MR/PR 說明全都引用它。ID 是**串接鍵（join key）**，讓任何讀者不靠對話歷史就能在
   各層之間跳轉。
3. **append-only 的來歷 + 逐功能的完成證據。** iteration history 記錄一個改動**為何**
   落地（永不改寫）；驗證區塊記錄它**確實做完了**以及如何重新驗證。

契約擁有 **What**（repo 事實、行為契約）與 **Done**（驗收證據），但**絕不**規定
**How/Who**（你用哪個工具、model、如何派工）——後者留給實際做事的人，這正是契約能
在每一種 harness 之間保持可攜的原因。

## 快速開始

你只需要 Python 3（標準函式庫）與 git。唯一的 entry point 是 [`RUNBOOK.md`](RUNBOOK.md)：把任何
agent 指向它（「讀這個檔案並執行」），或你自己照著做。

### Bootstrap 一個新 repo

執行 `RUNBOOK.md` 的四階段協定：repo 掃描 + 10 題訪談（Phase A）、依相依順序逐一產生
分層文件，每個閘門子句在它的步驟指定的時機通過（Phase B）、複製檢查器並佈線 CI（Phase C）、
交接給自我運作（Phase D）。成果是一個任何協作者都能冷啟動操作的 repo。

訪談的第 2 題同時選 **doc-set profile**：`Lite`、`Standard` 或 `Full`。profile 決定 Phase B
產生幾層文件（見教義的 doc-set 表格）。`Lite` 產生 `README.md`、`AGENTS.md`、
`docs/REQUIREMENTS.md` 與 `docs/VALIDATION.md`。在 `Lite` 下，每個 REQUIREMENTS 列寫明自己可觀察的表面
（observable surface）與觸發它的指令。`Standard` 再加上 surface doc（`USER_GUIDE` 或
`API_REFERENCE`）與 `docs/WORKFLOW.md`；`Full` 再加上 `docs/architecture.json`，除非
Phase A 第 2 題讓目標 repo 可以略過它。每種 profile 也都
會產生常駐的索引 `AGENTIC-MODE.md` 與 `agentic-mode/SELF-TEST.md`。模板以 guarded region
帶著這些差異，所以每種 profile 產出的文件都不會指向自己沒有的文件。下面的工作範例是
`Standard` 形狀。

### Adopt 一個既有 repo

若 repo 已經有 `AGENTS.md`、`README`、或零散的 `docs/`，用 **Adopt mode**（也在
`RUNBOOK.md`）：盤點既有內容、**絕不覆寫**手寫文件、只補缺的分層、並調整 config 指向
真實檔案所在。Adopt 刻意保守——目標是連貫性與可強制性，不是重寫。

### 看它實際運作

[`examples/minimal-cli/`](examples/minimal-cli/) 是一個虛構小型 `todo` CLI 的完整、
可通過檢查的契約。對它跑閘門：

```bash
python3 checker/check_agentic_docs.py \
  --config examples/minimal-cli/agentic-mode/config.json \
  --root examples/minimal-cli
```

它會以每一項檢查全綠、exit `0` 結束。由上而下閱讀該範例的文件，就能完整看到一份填好的
契約。

## 檢查器

`checker/check_agentic_docs.py` 是純標準函式庫、config 驅動的閘門。所有專案特有的東西
（ID 前綴、文件路徑、雙語標題、entry points、指令規則、deny words、allowlist）都放在
外部的 `agentic-mode/config.json`——框架程式碼在各專案間完全不變。把它複製進 repo
（慣例路徑 `scripts/check_agentic_docs.py`）、旁邊放一份 config、在該 repo 根目錄執行：

```bash
python3 scripts/check_agentic_docs.py --config agentic-mode/config.json
```

輸出格式為 `<file>:<line>: [<category>] <message>`，exit `0`（乾淨）、`1`（有 finding）、
`2`（config 壞掉／I/O 錯誤）。config 本身會先被驗證：欄位型別錯誤、未知的
`project.type`、未宣告的檢查依賴都 exit `2`（surface doc 依型別而定：`cli`／
`web-service` 需要 `docs.user_guide`、`library` 需要 `docs.api_reference`、
`docs-only` 兩者皆免；把 surface doc 明示宣告為 `null` 是 Lite profile 的豁免——
該文件刻意缺席，依賴它的檢查一律退場，但鍵未宣告仍視為錯誤）。檢查類別：

| 類別 | 檢查什麼 |
| --- | --- |
| `id-continuity` | `PREFIX-NNN` ID 無跳號、無重複；其他所有受治理的 prose 文件引用的 ID 都有定義；雙語區塊共享相同 ID 集合。 |
| `iteration-continuity` | *(選用)* iteration history 的編號（依文件順序）從 1 開始且無跳號。 |
| `command-consistency` | 每條設定的指令字串逐字（不得內嵌於更長的識別字——`build-all` 不滿足 `build`）出現在每個該攜帶它的文件裡。 |
| `ci-runners` | *(選用)* 受治理 prose 裡的每個 `<!-- ci-runners: ... -->` 標記（圍欄內的程式碼與 inline code span 不在此限——引用是提及、不是宣告）列的 runner 集合與 `ci.runners` 宣告完全一致；宣告了 runner 卻沒有任何標記會被報，沒有宣告卻有標記也會被報。 |
| `neutrality` | deny words（僅掃 prose；backtick 或 `~~~` 圍欄——關欄須與開欄同字元——的程式碼區塊與 inline code span 不在此限）、內建 harness deny 清單、非 allowlist 的 URL host、*(選用)* IPv4 字面值／單機路徑，以及未閉合的圍欄（在開欄行被報；其後段視為程式碼，由 finding 公告這段略過的掃描）。 |
| `line-limit` | 每檔行數上限（例如 `AGENTS.md`）。 |
| `entrypoint` | 宣告的 entry point 存在；`.py` 者可 byte-compile。 |
| `doc-presence` | 每個宣告的文件路徑都存在。 |

任何帶有 `agentic-gate: allow` 標記的行，其**內容**會被文字掃描略過，所以規則／規格
文件可以刻意引用壞例子。標記只豁免內容——帶標記的圍欄行對每項檢查仍然照常
開關程式碼區塊。所有旋鈕見 [`checker/config.example.json`](checker/config.example.json)。

## Playbooks

除了文件契約，[`playbooks/`](playbooks/) 收錄一小組 **harness-neutral 的協作
playbook**——任何協作者（人或 agent、用哪個工具）都能直接把它當規則檔閱讀的正典。
它們是**可選且政策可覆寫**的：repo 自己的 hook、審查正典、`AGENTS.md` 規則一律優先。

| Playbook | 涵蓋什麼 |
| --- | --- |
| [`COMMIT-MESSAGES.md`](playbooks/COMMIT-MESSAGES.md) | Conventional-Commits 變體：type 表（含 build/ci/chore 裁決）、按需附加的票號、scope 規則——本地 commit-msg hook 優先。 |
| [`TWO-AXIS-REVIEW.md`](playbooks/TWO-AXIS-REVIEW.md) | 兩軸審查——Standards（寫得對不對）與 Spec（符不符合票）平行分審、不跨軸挑贏家。 |
| [`REVIEW-RESPONSE.md`](playbooks/REVIEW-RESPONSE.md) | 被審者回應回饋的紀律：先查證後實作、開場白不討好、反駁帶證據。 |
| [`DOC-LINTER.md`](playbooks/DOC-LINTER.md) | lint 給 agent 看的文件的模糊性——術語漂移、被動語態、hedge word、疊加否定、結構問題，規則改編自 ASD-STE100 Simplified Technical English。[`playbooks/scripts/doc_lint.py`](playbooks/scripts/doc_lint.py) 判定機械可決的規則，並列出它留給讀者的那些。 |
| [`OKF-DOC-STYLE.md`](playbooks/OKF-DOC-STYLE.md) | 以 Open Knowledge Format（OKF）v0.2 撰寫或轉換知識 corpus——bundle 佈局、frontmatter 家族（provenance、trust、lifecycle、attested computation）、actor 與路徑慣例、index／log 檔、conformance 檢查表。playbook 維持專案中立、不指名 host；權威 OKF v0.2 來源由本地 repo 設定供應。 |

## 安裝為 Claude Code plugin

本 repo 同時是一個 **Claude Code plugin marketplace**。發佈到 GitHub 後，加入
marketplace 即可安裝十二個 plugin 中的任意子集——每個都獨立、可選：

```
/plugin marketplace add madcatone/agentic-mode
/plugin install agentic-bootstrap@agentic-mode
/plugin install gcm@agentic-mode
/plugin install two-axis-review@agentic-mode
/plugin install review-response@agentic-mode
/plugin install doc-linter@agentic-mode
/plugin install okf-doc-style@agentic-mode
/plugin install fable5@agentic-mode
/plugin install commander@agentic-mode
/plugin install idea-to-spec@agentic-mode
/plugin install pstack@agentic-mode
/plugin install team-kit@agentic-mode
/plugin install global-claude@agentic-mode
```

| Plugin | 安裝什麼 | 正典來源 |
| --- | --- | --- |
| `agentic-bootstrap` | 文件契約 bootstrapper skill（跑 RUNBOOK）。 | `RUNBOOK.md` + `doctrine/BOOTSTRAP-CORE.md` + `templates/` + `checker/` + `tests/check_template_renders.py`（vendored） |
| `gcm` | commit message 慣例 skill。 | [`playbooks/COMMIT-MESSAGES.md`](playbooks/COMMIT-MESSAGES.md) |
| `two-axis-review` | 兩軸審查 skill。 | [`playbooks/TWO-AXIS-REVIEW.md`](playbooks/TWO-AXIS-REVIEW.md) |
| `review-response` | review-response 紀律 skill。 | [`playbooks/REVIEW-RESPONSE.md`](playbooks/REVIEW-RESPONSE.md) |
| `doc-linter` | 給 agent 看的文件 linter skill。 | [`playbooks/DOC-LINTER.md`](playbooks/DOC-LINTER.md) |
| `okf-doc-style` | OKF v0.2 知識 bundle 撰寫＋lint skill。 | [`playbooks/OKF-DOC-STYLE.md`](playbooks/OKF-DOC-STYLE.md) |
| `fable5` | 指揮官模式的操作紀律 + 強模型創始 prompt。 | plugin 目錄本身（self-canonical） |
| `commander` | 可實跑的 per-repo 派工評分迴圈：憲章、回報協議、任務模板、派工與評分腳本、台帳 scaffold。 | plugin 目錄本身（self-canonical） |
| `idea-to-spec` | 規格合成 skill：一次性批次訪談、規模三級 triage、12 節 SPEC 模板。 | plugin 目錄本身（self-canonical） |
| `pstack` | 45 個第三方工程 skill（MIT）：24 個設計／執行原則，加上 21 個工作流 skill（architect、arena、benchmark-checklist、blast-radius、create-formal-verification-skill、create-verification-skill、figure-it-out、in-your-own-words、interrogate、ketchup、ketchup-video、maintain-formal-verification-skill、maintain-verification-skill、poteto-help、reframe、sharpen、statechart、tdd、technical-writing、typescript-best-practices、unslop）。 | plugin 目錄本身（self-canonical；第三方，MIT 授權） |
| `team-kit` | 四角色 worker kit：observer（純派工者）、coder（實作＋SubagentStop verify 閘門）、reviewer（兩軸唯讀審查）、fortify（安全預檢）——加四個方法論 skill：run-prompt-evals（指令文字盲測消融結帳）、design-principles（原則 vault：收錄、轉向、修剪）、project-goals（目標帳本：可否證 predicate＋可執行 measure＋讀數＋限制者，附 goals_check.py）、empirical-research（以實證檢視新想法，讀原則 vault 與目標帳本當 grounding），附 team-rules 正典、hook 腳本與狀態面契約。 | plugin 目錄本身（self-canonical；見其 STATE-CONTRACT.md） |
| `global-claude` | 檢查或建立使用者全域的 Claude Code 指示檔（`~/.claude/CLAUDE.md`，或已設定時的 `$CLAUDE_CONFIG_DIR/CLAUDE.md`）。以 `/global-claude` 叫用。 | plugin 目錄本身（self-canonical） |

commit／審查慣例每個團隊偏好不同，所以做成可選 plugin 與政策可覆寫的 playbook，而非併入
core。上述這些 plugin 都 vendor 一份自足的正典拷貝；vendoring 與防漂移同步見
[`adapters/claude-code/README.md`](adapters/claude-code/README.md)。

`fable5`、`commander`、`idea-to-spec`、`pstack`、`team-kit`、`global-claude` 是例外：六者都**沒有 harness-neutral
playbook 對應**。`fable5` 管的是你怎麼操作一個 *session*（主模型當 advisor／派工者、subagent 分階、
產出寫進使用者層級的 config home）；`commander` 出的是同一套教義**可實跑的 per-repo 實例**
（一份憲章加上由 subagent CLI 驅動的派工／評分腳本）；`idea-to-spec` 是一套產出「某個專案的
SPEC」的互動式撰寫工作流，正典就是這道程序本身，而非一份讀者能自行套用的規則文件；`pstack`
是第三方 skill 包——45 個工程 skill 以 MIT 授權移植自外部 collection（出處見其
`THIRD-PARTY-NOTICE.md`），正典就是引進的 collection 本身；`team-kit` 是四角色
worker kit（派工者＋掛閘門的 worker），正典就是 kit 本身——規則、skill、狀態面契約與
hook 腳本同住在它的 plugin 目錄裡。`global-claude` 檢查使用者全域的 Claude Code
指示檔；檔案不存在時，提出一份短的全域範圍起始檔，或在已有全域 AGENTS.md 時改成一行
指標。沒有你明確同意，它不寫入。六者都不是
某個 repo 的文件契約，所以無法放進中性 core。它們的 **plugin 目錄即正典**：不 vendor 任何
東西進來，也不納入 `sync_plugins.py` 同步。

## 安裝為任何 agent 的 skill（`npx skills`）

同樣這些 skill 也能裝進**開放 skills CLI 支援的任何 agent**，不限 Claude Code：該 CLI
會讀 [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json)，沿著每個 plugin
的 `source` 找到它慣例的 `skills/` 目錄。不需要維護第二份清單——plugin 目錄就是唯一真相。

```bash
npx skills add madcatone/agentic-mode --list          # 列出全部 skill
npx skills add madcatone/agentic-mode                 # 互動挑選
npx skills add madcatone/agentic-mode --skill commander --skill doc-linter
npx skills add madcatone/agentic-mode --all           # 全部 skill、全部 agent
```

常用旗標：`-a <agent>` 指定單一 agent（可重複）、`-g` 裝在使用者層級而非專案層級、
`--copy` 實體複製而非 symlink。專案層級安裝會把裝了什麼記在 `skills-lock.json`。

帶附屬檔案的 skill（`commander` 的腳本與 reference 文件、`agentic-bootstrap` 的檢查器、
模板、RUNBOOK 與 render check、`global-claude` 的偵測器與起始模板）會整包安裝——子目錄一併帶過去。

> **貢獻者的約束。** 因為這些目錄會被複製進其他 agent 的 skill 資料夾，每份 `SKILL.md`
> 以及它引用的每個檔案都必須用**相對於自己 skill 目錄**的路徑解析。用 harness 注入的變數
> （例如 `${CLAUDE_PLUGIN_ROOT}`）或絕對路徑，會讓 Claude Code 以外的安裝全部失效。
> 見 [`AGENTS.md`](AGENTS.md)。

## 0.15.48 重新同步時新增的 pstack skill

九個工作流 skill 加進原本的 36 個。每一個的完整規則、一場範例 session、以及分析寫在
[`adapters/claude-code/plugins/pstack/docs/new-skills-zh.md`](adapters/claude-code/plugins/pstack/docs/new-skills-zh.md)
（英文：
[`new-skills.md`](adapters/claude-code/plugins/pstack/docs/new-skills.md)）。
上游 commit `9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc`。本地 plugin 版本 1.1.0。

| Skill | 它強制什麼、在哪裡停 | 怎麼跑 | 何時用、陷阱 |
| --- | --- | --- | --- |
| `in-your-own-words` | 重述目標與問題。停在那裡。 | 對一段很長的要求下 `/in-your-own-words`。輸出是 `interrogate` 當作意圖的那段重述。 | 雜亂討論串的開頭。陷阱：把重述當成可以開工。 |
| `sharpen` | 四點（專家會補什麼、原始材料、方法、外部對證），然後一份改寫後的 prompt，要求把實驗能決定的選擇做成原型。不要做那件任務。 | 對正要送出的 prompt 下 `/sharpen`。 | 非瑣碎的 prompt 之前。陷阱：加深變成加功能。 |
| `reframe` | 描述可能是兩或三個問題時，先列出並給出分開它們的徵兆，然後 8–12 個查過的術語、2–3 個鄰近領域、以及改寫後的描述。沒打開的引用刪掉。 | 對描述與檔案下 `/reframe`。 | 設計之前，日常用語可能指到兩個東西時。陷阱：改寫時加了範圍。 |
| `ketchup` | 唯讀補上你在這個對話最後一則訊息之後的事，100 字以內加上已有的圖，並列出每一件等你的決定。不編造決定、不編造截圖。 | `/ketchup`。輸出：開場句、圖、每個要求一行口語、帶建議／證據／風險的行動項。 | 回到一段很長的對話時。陷阱：把仍等你的事標成完成。 |
| `ketchup-video` | 與 `ketchup` 相同的時間窗與行動項，改以無聲投影片影片呈現（最多 10 張、字幕十個字、停留時間用轉出的影格檢查）。 | `/ketchup-video`。沒有投影片轉影片工具時，回覆點名缺的工具並退回 `ketchup` 文字。 | 對話裡已經有東西可指時。陷阱：錄螢幕，或字幕蓋住投影片。 |
| `poteto-help` | 回答哪個已附的 skill 合適。一個 prompt、一條連結。不要開始工作。目錄就是這個包裡的 45 個 skill。 | 對一個問題（不是任務）下 `/poteto-help`。 | 還不知道 slash 名稱時。陷阱：推薦這個包沒有的 skill。 |
| `create-formal-verification-skill` | 驗證一個代價高、測試很少碰到的性質，並留下一份已在暫用破壞上跑過的專案內 skill。不要放寬性質。TLA+ 的結果用 `statechart` 讀。 | `/create-formal-verification-skill`，或「prove this invariant」。 | 競態、重試、剖析器、不安全的程式碼。陷阱：一個從未被看到失敗的檢查。 |
| `maintain-formal-verification-skill` | 在後續 commit 之後，把漂移和 bug 分開。結果：in sync、updated、bug、blocked。只改驗證。只有拉回來的檢查才移動同步 commit。 | 涵蓋範圍內的程式碼合併之後下 `/maintain-formal-verification-skill`。 | 過期模型仍會通過時。陷阱：在同一輪裡改產品程式碼。 |
| `statechart` | 把 TLA+ 模型畫成 Mermaid 狀態圖，並報告到每個被打破規則的最短路徑。暫用資料夾在 repo 之外。圖保持在 20 條箭頭以內。 | `/statechart`。第一次執行會安裝 TLC 與 Java，並且需要網路。 | 產品流程，以及形式驗證 skill 產出的模型。陷阱：把兩條被打破的規則併成一個狀態。 |

## Repo 地圖

| 路徑 | 是什麼 |
| --- | --- |
| [`RUNBOOK.md`](RUNBOOK.md) | 唯一可執行協定——bootstrap/adopt、Phase A–D、硬規則。從這裡開始。 |
| [`doctrine/BOOTSTRAP-CORE.md`](doctrine/BOOTSTRAP-CORE.md) | 教義：為何分層、ID 紀律、append-only 規則、優先序、adoption profiles。 |
| [`doctrine/FIELD-NOTES.md`](doctrine/FIELD-NOTES.md) | 來自原始專案、形塑了教義的實戰教訓。 |
| [`checker/`](checker/) | config 驅動的檢查器與一份註解過的範例 config。 |
| [`templates/`](templates/) | 每份產出文件的填空骨架 + CI 檔。 |
| [`playbooks/`](playbooks/) | harness-neutral 的協作正典（commit message、兩軸審查、審查回應、文件 lint、OKF 文件風格）——可選，本地規則優先。 |
| [`NORMALIZATION.md`](NORMALIZATION.md) | 文件正規化指南——把任意 repo 的 README.md 與 AGENTS.md（含 CLAUDE.md）改造成人類／機器分眾契約：判準表、七步工作流（含備份閘門）、驗證清單。 |
| [`adapters/`](adapters/) | harness 專屬的包裝（Claude Code plugins + marketplace）。 |
| [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) | Claude Code plugin marketplace 清單。 |
| [`scripts/sync_plugins.py`](scripts/sync_plugins.py) | 單向 vendoring 同步（正典 → plugins）與 `--check` 防漂移閘門。 |
| [`examples/minimal-cli/`](examples/minimal-cli/) | 一個通過檢查器的完整工作範例。 |
| [`AGENTS.md`](AGENTS.md) | 本 repo 自己的契約（吃自己的狗糧）。 |

## 轉接層（adapters）

核心（教義、RUNBOOK、模板、檢查器）是 **harness-neutral** 的——絕不指名任何
特定 agent 產品、model 或專有工具。（檢查器內建的 harness deny 清單本身即是一份 harness
名單——那是偵測資料而非行文；鐵則規範的是文件正文。）harness 專屬的包裝只放在
[`adapters/`](adapters/)。唯一的根目錄例外是 [`CLAUDE.md`](CLAUDE.md)：一行指標
`See @AGENTS.md`（匯入本 repo 的契約，不是第二份規則）：

- [`adapters/claude-code/`](adapters/claude-code/)——一個 Claude Code plugin
  marketplace：`agentic-bootstrap` 工具包、五份 playbook，加上 self-canonical 的
  `fable5` 指揮官模式紀律、`commander` 派工評分迴圈、`idea-to-spec` 規格合成器、
  `pstack` 第三方工程 skill 包（45 個 skill，MIT 授權）、`team-kit`
  四角色 worker kit，與 `global-claude` 全域指示檔檢查，
  各自封裝成可選、可獨立安裝的 plugin（見[它的
  README](adapters/claude-code/README.md)與上面的
  [安裝為 Claude Code plugin](#安裝為-claude-code-plugin)）。
  - 除了 plugin，[`adapters/claude-code/dispatch/`](adapters/claude-code/dispatch/)
    另附一份原始機器 `~/.claude/` 指揮官模式派工系統的快照（標明日期；規則檔 + subagent 定義檔），
    可直接安裝的 kit——即 `fable5` 創始 prompt 的演化版成品（見[它的
    README](adapters/claude-code/dispatch/README.md)）。

直接消費 [`AGENTS.md`](AGENTS.md) 開放標準的 harness（Codex、Cursor 等）
**不需要專屬 adapter**：Phase B 產出的 repo 根 `AGENTS.md` 本身就是 adapter。
新增 adapter 僅留給需要專屬機制的 harness（如上面的 Claude Code
plugins/skills）。

每個 adapter 都很薄：它指向（或 vendor）正典核心，並把路徑解析到它。不要
fork 教義。

## 正典來源

本 repo 是 agentic-mode 方法論的正典來源。當你把它 vendor 到下游（plugin、
subtree），請**從這裡同步**，不要手改 vendor 進來的 `doctrine/`、`templates/`、
`checker/` 與 render check——一個永不回流的下游修改會變成無聲的漂移。若下游需要新能力，先在這裡加，
再重新同步。

## 授權

[MIT](LICENSE) — © agentic-mode contributors。
