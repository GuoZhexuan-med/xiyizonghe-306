#!/usr/bin/env bash
set -euo pipefail

# 单向同步：iCloud Obsidian 笔记库 -> 本地 Git 镜像目录 -> GitHub
# 绝对不修改 iCloud 原库，且保留仓库根目录的 README.md / LICENSE / .gitignore / 本脚本

VAULT_DIR="${OBSIDIAN_VAULT_DIR:-$HOME/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记}"
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$VAULT_DIR" ]; then
  echo "❌ 找不到 Obsidian 笔记库目录: $VAULT_DIR" >&2
  exit 1
fi

echo "📂 正在从 Obsidian 笔记库镜像同步到本地 Git 仓库..."
rsync -av --delete --prune-empty-dirs \
  --exclude='.git/' \
  --exclude='README.md' \
  --exclude='LICENSE' \
  --exclude='.gitignore' \
  --exclude='sync_from_obsidian.sh' \
  --exclude='.obsidian/' \
  --exclude='.trash/' \
  --exclude='.DS_Store' \
  --exclude='*.pdf' \
  --exclude='*.PDF' \
  --exclude='*.apkg' \
  --exclude='99_历史与参考归档/' \
  --exclude='*.bak' \
  --exclude='*.sqlite3-wal' \
  --exclude='*.sqlite3-shm' \
  --exclude='*.sqlite3-journal' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  --exclude='.venv/' \
  --exclude='.env' \
  --exclude='.env.*' \
  --exclude='*.pem' \
  --exclude='*.key' \
  "$VAULT_DIR/" "$REPO_DIR/"

cd "$REPO_DIR"

if [ "${1:-}" = "--no-push" ]; then
  echo "✅ 镜像同步完成（--no-push 模式，未执行 commit/push）。"
  git status -s | head -30
  exit 0
fi

git add -A

if git diff --cached --quiet; then
  echo "✅ 没有新改动，GitHub 仓库已是最新状态。"
  exit 0
fi

COMMIT_MSG="${1:-sync: update obsidian notes ($(date '+%Y-%m-%d %H:%M'))}"
git commit -m "$COMMIT_MSG"
git push origin main

echo "🚀 已同步并推送到 GitHub！"
