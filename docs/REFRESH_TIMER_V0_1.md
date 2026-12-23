# 每小時更新的看守計時器 V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0。[範圍](../config/refresh_timer_v0_1.json)只有一件事：[幣種更新](COIN_PLAN_VIEW_V0_1.md)中斷時，重新啟動它。

每次更新會自己要求下一次更新。這條鏈中斷時，原本要等 GitHub 排程接手，通常是 3 至 6 小時。[Cloudflare Worker](../workers/refresh-timer/index.mjs) 每 10 分鐘看一次：

- 有更新正在等待或執行，或 55 分鐘內開始過更新：不做事。
- 都沒有：啟動一次更新。那次更新會把鏈接回去，並照常啟動模擬帳戶、策略回饋和網站。
- 等待或執行超過 3 小時的更新視為卡住，不算在內。

GitHub 原本的鏈和排程都保留。Cloudflare 停掉時，系統回到現在的運作方式。

Q 在 2026-12-22 同意啟用並存入金鑰。2026-12-23 台灣時間 09:04 至 09:54，Cloudflare 的紀錄有 6 次執行，全部成功。

## 用量

| 項目 | 每天用量 | 免費上限 |
| --- | --- | --- |
| [Cloudflare 排程](https://developers.cloudflare.com/workers/platform/limits/) | 1 個 | 每帳戶 5 個，專案上限 4 個 |
| Cloudflare 執行 | 144 次 | 100,000 次請求 |
| [GitHub API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) | 最多 288 次 | 每小時 5,000 次 |

## 金鑰

啟動 workflow 需要 GitHub 金鑰，只有專案擁有者能建立，並直接貼進 Cloudflare。不要貼到聊天、issue 或 PR。

- 類型：fine-grained personal access token，只選 `crypto-autopilot` 這個 repository。
- 權限：只開 Actions 的 Read and write。GitHub 會自動加上 Metadata 唯讀。
- 位置：Worker `qookey-refresh-timer` 的 Settings → Variables and Secrets，類型 Secret，名稱 `GITHUB_ACTIONS_TOKEN`。

這種金鑰不能改程式碼，但能啟動、取消或停用這個 repository 的任何 workflow，程式本身只啟動一個。金鑰到期或被撤銷後，Cloudflare 的執行紀錄會顯示 `GITHUB_HTTP_401`，更新則回到原本的運作方式。

## 部署

在 Cloudflare 連接這個公開 repository，root directory 填 `workers/refresh-timer`，build watch path 填 `workers/refresh-timer/*`，部署指令用預設的 `npx wrangler deploy`，關閉 preview builds。Worker 沒有公開網址。

要停止，刪除這個 Worker 或撤銷金鑰。
