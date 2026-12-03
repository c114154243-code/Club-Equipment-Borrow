# 社團器材借用登記系統

以 Python、Flask 和 SQLite 製作的期末專題參考系統，提供器材資訊管理、借出登記、分批歸還、歷程搜尋及最近操作復原。

## 功能

- 器材新增、修改、刪除（有借用歷程的器材會保留，避免破壞紀錄）
- 登記借出並檢查庫存、產生借用單號
- 分批歸還並自動更新可借數量
- 依借用單號、借用人、器材搜尋借用紀錄
- 依動作或內容查詢歷程
- 使用 Stack 快照復原最近一次資料操作；復原本身也會留下歷程
- 首次啟動會載入範例器材資料
- SQLite 儲存資料，重啟後資料仍保留（部署平台需設定持久磁碟）

## 本機執行

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

設定管理密碼及 Flask session 金鑰後啟動：

```bash
# macOS/Linux
export ADMIN_PASSWORD='請換成自己的密碼'
export SECRET_KEY='請使用隨機且長的字串'
python app.py
```

Windows PowerShell：

```powershell
$env:ADMIN_PASSWORD='請換成自己的密碼'
$env:SECRET_KEY='請使用隨機且長的字串'
python app.py
```

開啟 http://127.0.0.1:5000 。若未設定 `ADMIN_PASSWORD`，本機示範預設密碼是 `change-me-now`；正式公開前務必改掉。

## 公開部署（Render 範例）

1. 將本專案推送到 GitHub。
2. 在 Render 建立 **Web Service**，連結此 repository 和要部署的 branch。
3. Build Command：`pip install -r requirements.txt`
4. Start Command：`gunicorn app:app`
5. 在 Render Environment 設定 `ADMIN_PASSWORD` 和長隨機 `SECRET_KEY`。
6. 如需保留資料，為服務掛載持久磁碟，並設定 `DATABASE_PATH` 為磁碟路徑，例如 `/var/data/club_equipment.db`。沒有持久磁碟時，平台重新部署或重啟可能會遺失 SQLite 資料。
7. 部署完成後，Render 會提供公開的 `*.onrender.com` 網址。

> 這是課堂展示用的簡易管理系統。公開使用前請設定強密碼與 SECRET_KEY，並確認主機提供 HTTPS 及持久儲存；不要在展示資料中放真實個資。預設密碼不可用於公開服務。

## 資料結構說明

- **Dictionary**：以器材編號作為鍵快速查找器材；借用單資料也以欄位組成字典。
- **List**：查詢後的器材清單、借用清單、歷程清單用 Python list 呈現。
- **Stack**：每次有效修改前，把器材與借用資料快照 push 進 `undo_stack`；復原時取最後一筆（LIFO）並還原。
- **SQLite**：讓資料在應用程式重新啟動後仍能保留。資料庫表分別為 `equipment`、`loans`、`history`、`undo_stack`。

## 現有模組

原始 `equipment.py`、`borrow.py` 保留作為各組員的資料結構/功能模組參考；Web 版入口為 `app.py`，並以一致的 SQLite schema 維護跨頁資料。
