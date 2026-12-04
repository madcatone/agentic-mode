---
name: gcm
description: >
  當要產出或修訂 git commit message 時使用：撰寫團隊慣例的 commit message（Conventional Commits
  變體，票號按需附加、非強制），或審視／改寫既有的 commit 訊息。本 skill 只負責 commit 訊息這段文字；不適用於審查改動內容本身（→
  two-axis-review）、回覆 reviewer 的意見（→ review-response）；撰寫 PR/MR 的說明本文不需要任何 skill，照 repo 慣例直接寫。Triggers on: "gcm",
  "commit message", "write a commit message", "squash message", "幫我 commit", "commit
  訊息怎麼寫", "這個 commit message 好嗎", "改一下 commit 訊息".
---

# Commit Messages — team convention (playbook)

> **English summary.** A Conventional-Commits variant for writing commit
> messages: a type table (with explicit build / ci / chore adjudications), an
> optional ticket appended between the type and the colon (on demand, never
> mandatory), and scope rules. Every mechanically checkable rule is enforced
> by a script (see *Mechanical pass* below); a repository's own commit-msg
> hook or agent rules file always wins over this playbook.

**About this playbook.** This file is the canonical, harness-neutral version of
the convention. Any collaborator — human or agent — can read it directly as a
rules file; installation as an optional plugin is described under `adapters/`.
**Local repo policy (a commit-msg hook, an `AGENTS.md` rule) always takes
precedence over this playbook** — this playbook is the default, not the law.

格式：

```
<type>[ <TICKET>]: <description>

[optional body]

[optional footer(s)]
```

## 先查本地規則（優先於本準則）

repo 若有 commit-msg hook（常見於 `hooks/` 目錄）或 `AGENTS.md` 內的 commit 規範，一律以 repo 為準。本 playbook 是預設值，本地政策覆寫它。

### Local policy（可覆寫段——示範一個假想團隊的政策）

團隊常在 hook 裡加自己的約束。舉例（佔位示範，非硬規則）：某團隊的 hook 強制 `feat`/`fix`/`docs`/`refactor`/`perf` 必附票號、prefix 限 `PROJ-`、不接受括號 scope、不接受 `ops` type、另接受 `release` type。遇到這類本地政策，先讀 repo 的 hook 與 rules 檔，以它為準，再套用本 playbook 的其餘部分。

## Type（擇一）

| type | 用於 |
|---|---|
| `feat` | 新增功能 |
| `fix` | 修 bug |
| `refactor` | 重寫／重組程式碼，不修 bug 也不加功能 |
| `perf` | 以效能為目的的特殊 refactor |
| `test` | 補缺的測試或修正既有測試 |
| `docs` | 純文件（README、guides） |
| `style` | 純格式：空白、分號等，不改語意 |
| `build` | build 系統、建置工具、依賴、專案版本（**依賴更新歸 build，不歸 chore**） |
| `ci` | CI 設定檔（**只有 CI 設定歸 ci，不歸 build**——兩型不重疊） |
| `ops` | 維運元件：基礎設施、部署、備份、還原 |
| `chore` | 以上皆非且不動 src/test 檔（例：更新 `.gitignore`） |
| `revert` | 撤銷先前的 commit |

## Mechanical pass（機械關卡）

機器可判定的規則已實作成 `scripts/commit_msg_lint.py`（純 stdlib）：

```sh
python3 scripts/commit_msg_lint.py <msgfile|->
```

exit 0＝可提交；exit 1＝違規（逐條印出原因）；exit 2＝用法／I/O 錯誤。`--allow-footer` 放行 `Co-Authored-By`／`Signed-off-by`——僅在使用者明確要求作者行時使用。`--selftest` 內建逐規則的測資（每條規則一過一敗）。

腳本判定的規則：subject 須符合 `<type>[ <TICKET>]: <description>`；type 小寫且在 12 型白名單內；票號以空格連接於 type 與冒號之間、不加括號；票號與 scope 互斥，擇一、優先票號；subject 全長 ≤50 字元（含 type／票號／scope）；描述首字大寫；subject 不以句點結尾；body 與 subject 之間空一行、每行 ≤72 字元；`Co-Authored-By`／`Signed-off-by` footer 須 `--allow-footer`。

留給人判斷的：type 的語意 adjudication（上表）、祈使句自測（「If applied, this commit will ___」）、diff 本身看不出 why 才寫 body、以及 repo 本地政策覆寫（見上節）。

## 範例

好：

```
fix PROJ-123: Prevent crash on missing config

The loader assumed config.json always exists and dereferenced the
parse result unconditionally. Return defaults instead so first-run
users are not forced to create the file manually.
```

```
build: Bump webpack to 5.90 for Node 20 support
```

壞（附一句原因）：

- `fixed the bug`（無 type、非祈使、未大寫）
- `feat(parser): Added new rule.`（過去式、句尾句點；且在有 hook 的 repo 括號 scope 會被拒）
- `chore: Update dependencies`（依賴更新應為 build）
