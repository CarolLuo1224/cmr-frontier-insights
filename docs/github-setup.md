# GitHub 授权与推送教程（Windows + Git Bash）

适用对象：已在本机完成 `cmr-frontier-insights` 的本地 Git 仓库，现在要把代码推送到自己的 GitHub 并让定时任务跑起来。

本机环境已确认：Git for Windows 2.55（自带 Git Credential Manager，凭据助手 `manager`）、OpenSSH 10.3；尚未安装 `gh` CLI，也没有 `~/.ssh` 目录。因此**无需额外安装任何软件**即可完成授权。

## 第 0 步：准备 GitHub 空仓库

1. 打开 https://github.com ，注册/登录账号，并到 Settings → Emails 确认邮箱已验证（细粒度 Token 要求验证邮箱）。
2. 点击右上角 `+` → **New repository**。
3. 填写仓库名，例如 `cmr-frontier-insights`，选择 Public 或 Private。
4. **不要勾选** Add a README file、Add .gitignore、Choose a license —— 本地已有这些文件，勾了会导致首次推送冲突。
5. 点击 **Create repository**，页面会显示 HTTPS 与 SSH 两个地址，记下其中一个。

## 方案 A（推荐）：浏览器授权，无需 Token / SSH

Git for Windows 自带的 Git Credential Manager 会弹出 GitHub 登录页完成 OAuth 授权，凭据保存在 Windows 凭据管理器，之后推送都不用再输密码。

```bash
cd C:/Users/huanh/WorkBuddy/2026-12-24-14-32-10/cmr-frontier-insights
bash scripts/push-to-github.sh https://github.com/<你的用户名>/<仓库名>.git
```

执行后会自动打开浏览器：

1. 登录 GitHub，点击 **Authorize git-ecosystem**（授权 Git Credential Manager）。
2. 若出现设备码确认页，核对码后点 **Continue**。
3. 回到终端，看到 `Pushed to https://github.com/...` 即完成。

若没有弹出浏览器，可手动唤起登录并重试：

```bash
git credential-manager github login
git config --get credential.helper     # 正常应输出 manager
```

## 方案 B：细粒度 Personal Access Token（PAT）

适合需要把凭据交给脚本、CI 或 GCM 无法弹窗的情形。Token 等同于密码，只显示一次，请妥善保存。

### 创建 Token

1. 右上角头像 → **Settings** → 左侧栏 **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**。
2. 也可直接打开预填链接（把 90 天有效期与内容写权限预先填好）：
   `https://github.com/settings/personal-access-tokens/new?name=cmr-push&expires_in=90&contents=write`
3. 关键字段：
   - **Token name**：`cmr-push`
   - **Expiration**：建议 90 天（不要选 Never）
   - **Resource owner**：选你自己的账号
   - **Repository access**：选 **Only select repositories**，勾选刚建的 `cmr-frontier-insights`
   - **Permissions → Repository permissions**：`Contents` 设为 **Read and write**（`Metadata` 只读为默认必含）
4. 点 **Generate token**，立刻复制 `github_pat_...` 开头的字符串。

### 用 Token 推送

```bash
bash scripts/push-to-github.sh https://github.com/<你的用户名>/<仓库名>.git
# 提示 Username 时填 GitHub 用户名；Password 处粘贴 token（不是账号登录密码）
```

Git Credential Manager 会记住这组凭据。若之前保存过错误的旧凭据，先清除：

```bash
git credential-manager reject https://github.com
```

## 方案 C：SSH 密钥（长期免密，适合频繁推送）

在本机 Git Bash 中依次执行：

```bash
# 1. 生成 Ed25519 密钥（邮箱换成你 GitHub 账号邮箱；提示 passphrase 可直接回车）
ssh-keygen -t ed25519 -C "your_email@example.com"

# 2. 启动 ssh-agent 并加载私钥
eval "$(ssh-agent -s)"
ssh-add ~/.ssh/id_ed25519

# 3. 复制公钥到剪贴板（注意是 .pub 文件）
clip < ~/.ssh/id_ed25519.pub
```

在 GitHub 网页上：头像 → **Settings** → **SSH and GPG keys** → **New SSH key** → Title 填 `Windows-Laptop`、Key type 选 `Authentication Key`、粘贴公钥 → **Add SSH key**。

回到 Git Bash 验证：

```bash
ssh -T git@github.com
# 成功提示：Hi <用户名>! You've successfully authenticated, but GitHub does not provide shell access.
```

推送时用 SSH 地址：

```bash
bash scripts/push-to-github.sh git@github.com:<你的用户名>/<仓库名>.git
```

如果公司/校园网络封了 22 端口，改用 443 端口的 SSH 地址：`ssh://git@ssh.github.com:443/<用户名>/<仓库名>.git`。

若 Windows OpenSSH 与 Git 自带 ssh-agent 冲突（每次推送仍索要 passphrase），执行：

```bash
git config --global core.sshCommand "C:/Windows/System32/OpenSSH/ssh.exe"
```

## 给 GitHub Actions 配置授权（让定时任务生效）

代码推上去后，采集、日报、LLM 打分、飞书推送都在 GitHub Actions 里运行，需要把对应密钥配到仓库：

1. 仓库页面 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**。
2. 按需添加（不必一次全填，留空的通道会自动跳过或降级）：

| Secret 名称 | 用途 | 是否必需 |
|---|---|---|
| `OPENALEX_API_KEY` / `OPENALEX_EMAIL` | 提升 OpenAlex 检索额度 | 否 |
| `CMR_LLM_URL` / `CMR_LLM_KEY` / `CMR_LLM_MODEL` / `CMR_LLM_SECOND_MODEL` | 启用 LLM 双次独立打分与分歧仲裁 | 否（不填用启发式） |
| `CMR_WECHAT_BRIDGE_URLS` / `CMR_WECHAT_BRIDGE_TOKEN` | 已授权微信公众号 RSS 桥 | 否 |
| `CMR_X_BRIDGE_URLS` / `CMR_X_BRIDGE_TOKEN` | X 白名单 List 桥 | 否 |
| `FEISHU_WEBHOOK` | 每日 Top5 热点推送到飞书群 | 否 |

3. 启用静态站：仓库 **Settings** → **Pages** → **Build and deployment** → Source 选择 **GitHub Actions**。之后 `pages.yml` 会自动发布 `web/`。
4. 手动触发一次：仓库 **Actions** 标签 → 选 **Daily report** 或 **Deploy static site to GitHub Pages** → **Run workflow**，可立刻验证配置是否正确。

## 常见报错速查

| 报错 | 原因与处理 |
|---|---|
| `Authentication failed` / `Password authentication removed` | 在密码处填了 GitHub 登录密码。GitHub 已禁用密码推送，须改用方案 A 的浏览器授权或方案 B 的 Token |
| `Permission denied (publickey)` | SSH 公钥未添加到 GitHub，或私钥未 `ssh-add`；执行 `ssh -T git@github.com` 复测 |
| `! [rejected] main -> main (fetch first)` | 建仓库时勾了 README 等文件。空仓库重建最省事；或先 `git pull --rebase origin main` 再 `git push` |
| `remote: Write access to repository not granted` | 细粒度 PAT 的 `Contents` 权限不是 Read and write，或没选中该仓库 |
| `Could not resolve host: github.com` / 连接超时 | 网络需代理时设置 `git config --global http.proxy http://127.0.0.1:<端口>`；SSH 22 端口被封用 443 地址 |
| `GH006: Protected branch update failed` | 主分支有保护规则，改用新分支提 PR 或在 Settings → Branches 调整 |

## 安全提醒

- 不要把 Token、`.env`、RSS 桥地址中的密钥写进任何提交；`.env` 已在 `.gitignore` 中。
- Token 泄露时立刻到 Settings → Developer settings → Personal access tokens 撤销并重新生成。
- 本项目 GitHub Actions 使用内置 `GITHUB_TOKEN` 上传 artifact，无需额外给出仓库写权限的 Token。
