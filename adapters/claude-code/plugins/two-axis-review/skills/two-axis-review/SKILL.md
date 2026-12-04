---
name: two-axis-review
description: >
  當使用者要 review 一個 MR/PR、或要對照 ticket 驗收實作時使用：雙軸 code review——Standards（寫得對不對）與
  Spec（做得對不對）平行分審、不互相污染。與其他審查入口的分工：內建 /code-review（工作區 diff）與 /review（GitHub PR）只管 diff
  本身的品質，沒有票可對照時（例如「幫我 review 這個 diff」）就用那兩個；本 skill 多出的是「對票驗收（Spec 軸）」——把實作逐條核回 ticket
  的要求。方向限定：本 skill 是「既有實作 → 對照 ticket 判對錯」；若是反過來要回覆 reviewer 給你的意見、把回饋落成改動，請改用
  review-response。Triggers on: "review this MR",
  "two-axis review", "does this match the ticket", "審這個 MR 對不對票", "雙軸審查",
  "照票驗收這個實作", "這個實作有照票做嗎".
---

# Two-Axis Review — dual-axis code review (playbook)

> **English summary.** Split one review into two axes that are audited and
> reported independently and never cross-contaminate: **Standards** (is the diff
> written right — quality, defect patterns, style) and **Spec** (does the diff
> meet the ticket). Every finding cites `file:line` plus a concrete failure
> scenario. If the repo has its own review canon, that is the Standards
> checklist; this playbook only adds the ticket-acceptance (Spec) axis.

**About this playbook.** This file is the canonical, harness-neutral version.
Any collaborator — human or agent — can read it directly as a rules file;
installation as an optional plugin is described under `adapters/`. **Local repo
rules (a review canon, a defect taxonomy) take precedence over this playbook.**

一次 review 拆成兩條互不相干的軸，各自審、各自報告：

- **Standards 軸（寫得對不對）**：程式碼品質、缺陷模式、風格慣例——diff 內部的正確性。
- **Spec 軸（做得對不對）**：實作有沒有滿足票（ticket）要求——diff 對外的達成度。

若你的工具內建一個只審 diff 品質的 code-review 功能，它大致等於 Standards 軸；本 playbook 保留那條軸，並**多出 Spec 軸**——把實作對照票逐條驗收。要做完整「對票 review」時走兩軸；只想看 diff 品質時單審 Standards 軸即可。

## 0. 三條地基

1. **雙軸分離**：兩軸分開審、分開報告、**不合併排名、不跨軸挑贏家**——一軸的乾淨會遮蔽另一軸的出軌。經典失效：一支標題「update release」的 MR 在 reformat 噪音裡拿掉了關鍵比對欄位，格式全對、行為出軌。
2. **證據優先**：每個 finding 都要能定位（`檔案:行號`）與重現（具體失效情境）。印象式評論（「品質不錯」「建議加強錯誤處理」）視同沒審。
3. **不取代驗證**：本 playbook 是**靜態審查**；`build / test / lint` 實跑是另一關，兩關都過才算完成。不要用「我審過了」代替「我跑過了」。

## 1. 定錨（開審前先做，兩軸共用）

- **固定點**＝MR 的 target branch（依 repo，如 `dev/row`、`main`）。diff 用**三點式** `git diff <base>...HEAD`（對 merge-base 比較），避免把 base 分支的無關改動也算進來。
- **票號從 commit 訊息解析**——repo 若有 commit-msg hook 強制 `fix TICKET-123: ...` 格式最可靠；沒有的話從 branch 名與 MR 描述找。票號 prefix 因 repo 而異。
- **ref 驗證先於派工**：先確認 base/HEAD 可解析（`git rev-parse`）、diff 非空。壞的定錨要在**這裡**失敗，而不是在兩個平行 agent 裡各自失敗一次。
- **啟動規則：定錨完先讀 ledger**（§7，路徑由 MR 識別推導）。**ledger 已存在＝這個 MR 曾審到一半**——重跑雙軸審查本身無副作用，**重貼對外留言才是**，所以 ledger 記過的留言一律不再貼。重進時的第一步就是這件事，先於派工。

## 2. Standards 軸（寫得對不對）

**本地正典優先——先找這個 repo 自己的審查文件當主 checklist：**

1. 依序找：`.dev-notes/CODE-REVIEW.md` → repo 根的 `CODE-REVIEW.md` → `AGENTS.md` 的 pitfalls／triage 章節 → `CONTRIBUTING.md`。找到就以它為 Standards 軸的主清單——repo 自己的實證缺陷表命中率遠高於任何通用 smell 清單。若 repo 維護了自己的缺陷分類（例如一張按類別列出的實證缺陷表：條件遮蔽、狀態作用域、快取旗標、非同步時序、空值集合、平台引擎、註冊完整性、guard 語意、明文憑證……），**先讀它、以它為準**。查找鏈的檔頭（如 `.dev-notes/CODE-REVIEW.md`）應含 code owner 維護的**「失敗長什麼樣」段**——每個敏感區域一句話定義該區出問題的樣貌（例：文件類＝「它說謊——內容與程式實際行為不一致」；路由設定＝「它把流量導錯地方」）；Standards 軸有此段可用時**優先引用**——「這區失敗長什麼樣」比通用 smell 更對準該 repo 真正怕的東西。
2. **找不到本地正典才用下面的通用 fallback。** 不要用通用清單覆蓋本地正典。

**通用 fallback（無本地審查文件時）——只列三項有訊號的 smell：**

- **Duplicated Code**：平行路徑同型邏輯——同一個守衛缺陷常同時在多條相似路徑，只修一條漏其餘。
- **Repeated Switches（僅限新增的）**：diff 新增的重複 switch/if-else；既有的巨型分派表若是該 repo 既定架構，**不標**。
- **Speculative Generality**：票沒要求的抽象、hook、參數化。

其餘通用 smell（Feature Envy、Middle Man、Message Chains…）在多數應用型 repo **噪音大於訊號，不納入**——硬套只會淹沒真正的 finding。ESLint／SonarQube 等 tooling 已強制的規則**跳過**，不用人肉重審；把人的注意力留給 tooling 抓不到的語意缺陷。

## 3. Spec 軸（做得對不對）

**來源與信任規則：**

1. 票 用 fetch 工具抓，**必含 comments**——關鍵 log 通常在 comments 不在附件；要下載大附件（log/video）前先讀 comments 決定值不值得。
2. **票面只是線索，不是地面真相**：症狀常指錯層，`label`／`component` 會誤導（實例：標「輸出格式」的票，真缺陷在上游資料 mapping；標「音訊」的票，實際修在對話狀態層）。裁決一律以 **diff 與 raw 證據**為準；有實證的 repo 裡「真缺陷票近半症狀指錯層」不是特例而是常態。
3. **無對應票**（test/chore/release 類）→ Spec 軸回報「no spec」，只跑 Standards 軸——但 release/merge 類要加抓夾帶（見下）。

**審什麼——缺／多／錯三類：**

- **缺**：票要求的行為沒做或做一半。特別盯「**平行路徑只修了一條**」——修一條漏兩條等於沒修完。
- **多（scope creep）**：diff 裡有票沒要求的行為。**release/merge 載體 MR 是重災區**——逐 hunk 讀 diff，不看標題。
- **錯**：看起來實作了但語意不對——對照票的重現步驟與期望行為逐條核。

**bug-fix 類變更加一條查核——root cause**：變更是否**指認 root cause**（修法對準成因，而非只壓症狀）。缺 root-cause 指認 → 開 finding 要求補指認（說清成因即可，修改幅度由作者定）——成因保持原樣時，同型缺陷會再發，票等於沒修完。

## 4. Finding 格式（DoD）

每條 finding：**`檔案:行號` ＋ 一句缺陷描述 ＋ 具體失效情境（什麼輸入 → 什麼錯誤結果）＋ severity ＋ `CONFIRMED`／`PLAUSIBLE` 標記 ＋ `introduced`／`pre-existing` 標記**。報告**第一行＝計數行**：**「共 N 個 finding：X 個 CONFIRMED／Y 個 PLAUSIBLE／Z 個 pre-existing」**（總計形式）——信心與起源是兩個正交維度，Z 計的是前兩項裡屬既有碼者；X 只計**經獨立複核同意**的 CONFIRMED（見「CONFIRMED 須他驗」）。計數行形式依報告形態擇用：**單軸報告**以**軸別形式**開頭（「Standards 軸共 N 個 finding：…」）；**聚合報告**以**總計形式**開頭（各軸計數行隨後）**或**各軸計數行並列開頭——兩者皆合規（§5）。找不到問題就回報「無 finding」＋檢查過哪些面向。

**severity 判準**：severity 評級前必答一題——**這條路徑存在的目的，在 finding 成立時還達成嗎？** 靜默擊敗改動自身目的的缺陷（例：修復的核心路徑實際 no-op）＝ **Major**，即使表面運作正常——表面運作正常是嚴重度誤判的來源，降級理由必須來自路徑目的仍達成。

**CONFIRMED／PLAUSIBLE 釘死**：hinge 在「可能／或許」上的 finding **不得直接交卷**——先在 repo 裡找具體證據做一次值的 trace（UT fixtures／mocks，grep 症狀關鍵字如錯誤碼；票附件 log；raw payload），把它釘成 CONFIRMED 或排除。一次具體 trace 的成本遠低於漏報一個 Major；真的找不到證據才保留 PLAUSIBLE，且必附一行**升級條件**——缺哪個證據、補上什麼操作能把它升為 CONFIRMED。（實例：「id 可能為空」用 repo 內建的錯誤碼 fixture 走一遍即變「恆為空」。）

**CONFIRMED 須他驗**：證據充分只是入場券——finding 要標 CONFIRMED，還須**經獨立複核**：由 finding 作者以外的 fresh-context verifier 對照 `檔案:行號` 證據與失效情境重驗並同意（§5 聚合時執行）。**獨立複核條件缺席時（例如單人環境），verdict 上限是 PLAUSIBLE**——自查屬於自查；他驗才算證實。

**introduced／pre-existing 標記**：以對 base 的 diff 與 `git blame` 對照認定——`introduced`＝本變更引入；`pre-existing`＝既有碼、此 diff 之前就存在。pre-existing **照報**（決策者該知道問題在），但**不擋 merge、不算作者失誤**；建議處置是**另開票**，不是在本 PR 逼修。

**root cause（bug-fix 類變更）**：Spec 軸的 root-cause 查核（§3）結果要列在報告裡——變更指認的成因是什麼、修法對準成因還是只壓症狀；未指認即開 finding 要求補指認。

- ✅ 正例：`lookup.ts:42 [CONFIRMED] 查表 key 大小寫不符——來源 enum 成員為大寫、查表用小寫 key，當輸入含大寫字面值時查落空、fallback 直接把原字串輸出到使用者可見層。`
- ❌ 反例：「整體程式碼品質不錯，建議加強錯誤處理。」——缺定位、缺重現，視同漏審。

## 5. 執行形態

- 兩軸**各派一個獨立 agent 平行審**（**同一則訊息**一次派出、互不見對方 context）。
- 主對話**聚合**兩份報告——**不合併、不重排、不跨軸挑贏家**，兩份並列呈報。
- **聚合後、出報告前：獨立複核每個候選 CONFIRMED**（§4 他驗條件）——由未產出該 finding 的 fresh-context verifier 對照 `檔案:行號` 證據與失效情境重驗，只回「同意／不同意＋一句理由」；不同意者降為 PLAUSIBLE 並在報告保留其理由。計數行的 X 只計複核同意者。
- **每軸報告以計數行開頭**（§4）——聚合呈報時計數行置於最前，兩種形式皆合規：各軸計數行並列開頭，或總計計數行開頭、各軸行隨後（§4 消歧）——決策者先看到規模（confirmed／plausible／pre-existing 各多少），再讀細節。
- **兩軸獨立命中同一位置＝高訊號事件**：聚合者不得只並列呈報，必須對該位置做**第三次合軸檢查**——把 Spec 軸的目標套到 Standards 軸的機制上，重問 §4 那題（goal-defeat），必要時派一個 mini verify。這是對交會點的加驗；「合併、重排」的禁令照舊，加驗結果僅用於重查該位置。
- 任一軸的輸入壞掉（票抓不到、diff 空、ref 解不出）在**派工前**就擋下，不要讓 agent 各自撞牆。

## 6. 回流（審查產出不是終點）

- 審出**重複出現（≥2 次）的新模式** → 蒸餾進 repo 的知識庫（若有），落對應 module 頁；跨多 MR 成熟後提案進 repo 的審查正典（`CODE-REVIEW.md`／`AGENTS.md` pitfalls）。
- Spec 軸審出「**票面指錯層**」→ 在票上留言記錄實際層別，餵未來 triage 統計——**留言前必走 §7 的人類閘與 ledger 查核**。

## 7. 對外留言：人類閘 ＋ 已貼 ledger

§6 的票上留言**對外可見、不可撤回、且 API 沒有唯一性約束**；而「重跑整個流程」正是恢復的常態走法（兩軸報告不落地就隨對話蒸發），**重跑必然重貼**。重複留言還會讓「症狀指錯層」在 triage 統計裡被重複計數，直接污染 §3 依賴的那份先驗——寫入的目的被自己的非冪等性侵蝕。

**人類閘**：留言草稿（票號 ＋ 全文）先列給使用者，**明確說送出才貼**。聚合報告本身不需要閘，**只有對外寫入需要**。

**ledger 路徑**（放 repo 外、跨 session 可推導；`<host>` 與 `<project-path>` 取自 `git remote get-url origin`，路徑分隔的 `/` 換成 `-`）。狀態根目錄取 `AGENT_STATE_HOME`，未設定時預設 `~/.agent-state`——**一個環境只挑一次、之後不再改**，冪等性靠這個路徑穩定：

```
$AGENT_STATE_HOME/two-axis-review/<host>--<project-path>--mr-<iid>.jsonl
例：~/.agent-state/two-axis-review/gitlab.example.com--group-sub-proj--mr-412.jsonl
GitHub 用 --pr-<number>。
```

**推導指令**（照抄可跑；ssh 與 https remote 必須推出同一個檔名，冪等性靠這點，不要即興改寫）：

```sh
IID=412   # 換成本次的 MR iid；GitHub PR 填 PR number，並把下面的 mr- 改成 pr-
SLUG=$(git remote get-url origin | sed -E 's#^[A-Za-z0-9+.-]+://##; s#^[^@/]+@##; s#^([^/:]+):#\1/#; s#\.git$##; s#/+$##; s#/#--#; s#/#-#g')
LEDGER="${AGENT_STATE_HOME:-$HOME/.agent-state}"/two-axis-review/"$SLUG"--mr-"$IID".jsonl
mkdir -p "$(dirname "$LEDGER")"; touch "$LEDGER"; echo "$LEDGER"
```

七個 sed 步驟依序是：去 scheme（`https://`／`ssh://`）、去 `user@`、scp 式 `host:group/…` 的第一個 `:` 換成 `/`、去尾綴 `.git`、去尾綴 `/`、第一個 `/` 換 `--`（切開 host 與 project-path）、其餘 `/` 換 `-`。**不支援帶 port 的 remote**（`https://host:8443/…` 會把 port 併進 slug，且同一 repo 的 ssh／https port 不同時會算出兩個檔名）——遇到就手動寫死 `SLUG`。

**格式**：一行一則 JSON，append-only，不改寫既有行：

```
{"ts":"2026-08-01T09:12:33Z","target":"<票號，如 PROJ-123>","hash":"<留言全文 sha256 前 12 碼>","summary":"<≤60 字摘要>","note":"<API 回傳的 comment id 或 url>"}
```

**每則留言的三步，順序不可換**（多則留言時逐則走完三步，**不要等整批貼完才記**）：

1. **貼前查 ledger**——`mkdir -p "$(dirname "$LEDGER")"; touch "$LEDGER"; grep -Fc '"target":"<票號>"' "$LEDGER" || true`（`|| true` 不可省：grep 查無結果時印 `0` 但 exit 1，會被誤讀成指令失敗）。印出非 0 就**跳過**，並在報告寫「已於 `<ts>` 留言過」。若 target 命中但 hash 不同（結論後來改了）→ **停下來問使用者**，不要自行再貼一則。
2. **貼**（使用者說送出之後）。
3. **貼完立刻 append**：
   `printf '%s\n' "{\"ts\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"target\":\"…\",\"hash\":\"…\",\"summary\":\"…\",\"note\":\"…\"}" >> "$LEDGER"`
   hash 算法：`printf '%s' "<留言全文>" | shasum -a 256 | cut -c1-12`（Linux 用 `sha256sum`）。

**恢復情境（重進時怎麼走）**：第一步是定錨後立刻讀 ledger（§1 最後一條），**先於派工**——包含使用者說「某一軸重跑一次」的情況：ledger 有記錄就只重跑審查、略過重貼。「貼出後、ledger 記錄前」是唯一會漏記的窗口——ledger 存在且該票缺記錄時，貼之前先讀票的既有 comments 檢查有無自己貼過的同內容：有就補寫 ledger 並跳過。

## 8. 多輪收斂與 class 升華

前幾節假設單輪審查；同一 MR 常要走多輪，這一節是**多輪的紀律**——目標是每輪訊號遞增、噪音遞減，不是每輪重掃整個 diff。

**收斂三律（審者側）**：

1. **第三輪仍未收斂 → 停止逐行續審**——此時逐行續審只剩噪音。回報「**建議作者退後重議做法**」：把問題升到做法層，不在同一行上繼續磨。
2. **第二輪起只審前輪之後新 commit 的 diff**——已審段落不重掃；唯一例外是前輪 finding 指向的位置又被改動，該位置才重回範圍。
3. **已解決的 finding 不重複報**——前輪已 fix、或作者已帶理由 resolve 的，新一輪不再出現；重複報等於懲罰作者回應。

**class 升華**：同類 finding 在 **≥3 次審查**出現（跨 MR 累計，依審者可得的重複證據認定）→ reviewer 不再逐條開 finding，改為**標記整個 class**：指認違反的規則、列全部實例、要求**一次修整類**；並在報告中提案把該規則**回寫本地正典**（查找鏈的檔頭，如 `.dev-notes/CODE-REVIEW.md`），附建議條目文字。回寫本身走 repo 正常變更流程——reviewer 只提案，不代改正典檔。（與 §6 回流的分工：§6 是審後把**新模式**蒸餾進知識庫；這裡是審中把**重複違規**升成 class 要求一次修。）

## 9. 審查深度分級

鐵則：**深度由變更的 blast radius 決定（作者偏好零權重）；拿捏在兩級之間時，取更深一級。** 三級：

- **Quick**——小、可逆、低 blast radius 的變更：Spec 軸照跑，Standards 軸只做高訊號檢查（本地正典的敏感類、Duplicated Code）。Quick 省的是**覆蓋範圍**，不是證據標準——finding 格式與 verdict 規則（§4）不降級。
- **Standard**——預設：全流程，兩軸全開。
- **Deep**——漏一個 bug 代價高的區域：付費、認證、資料遷移、CI/release 設定。兩軸全開，且 **root-cause 查核（§3）必做**（變更屬於 feature 類時同樣必做）、**全部 CONFIRMED 候選強制獨立複核**（§5 那步不可省）。
