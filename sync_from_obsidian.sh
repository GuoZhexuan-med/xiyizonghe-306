#!/usr/bin/env bash
set -euo pipefail

# 单向同步：
#   1) iCloud Obsidian 笔记库 -> 本地 Git 镜像目录
#   2) ~/.ankify/data/ 核心历年真题库（白名单） -> 本地 Git 镜像目录/历年真题库/
# 绝对不修改 iCloud 原库或 ~/.ankify/data/，且保留仓库根目录的 README.md / LICENSE / .gitignore / 本脚本

VAULT_DIR="${OBSIDIAN_VAULT_DIR:-$HOME/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记}"
ANKIFY_DATA_DIR="${ANKIFY_DATA_DIR:-$HOME/.ankify/data}"
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$VAULT_DIR" ]; then
  echo "❌ 找不到 Obsidian 笔记库目录: $VAULT_DIR" >&2
  exit 1
fi

echo "📂 [1/2] 正在从 Obsidian 笔记库镜像同步到本地 Git 仓库..."
rsync -av --delete --prune-empty-dirs \
  --exclude='.git/' \
  --exclude='README.md' \
  --exclude='LICENSE' \
  --exclude='.gitignore' \
  --exclude='sync_from_obsidian.sh' \
  --exclude='历年真题库/' \
  --exclude='.obsidian/' \
  --exclude='.trash/' \
  --exclude='.DS_Store' \
  --exclude='*.pdf' \
  --exclude='*.PDF' \
  --exclude='*.apkg' \
  --exclude='Anki卡片/' \
  --exclude='*[Aa]nki*' \
  --exclude='*新卡*' \
  --exclude='*卡片*' \
  --exclude='99_历史与参考归档/' \
  --exclude='_备份_*/' \
  --exclude='*.bak' \
  --exclude='*.bak-*' \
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

if [ -d "$ANKIFY_DATA_DIR" ]; then
  echo "🗂️ [2/2] 正在从 ~/.ankify/data/ 同步核心历年真题库（白名单）..."
  mkdir -p "$REPO_DIR/历年真题库"
  rsync -av --delete \
    --include='question_bank.json' \
    --include='xizong306.db' \
    --include='knowledge_index.json' \
    --include='exam_points.json' \
    --include='high_yield_index.json' \
    --include='point_frequency.json' \
    --include='disease_templates.json' \
    --include='zt_topic_frequency.json' \
    --include='chapter_stats.json' \
    --include='clean_name_mapping.json' \
    --include='type_corrections.json' \
    --include='data_guardrails.json' \
    --include='alias_mapping.json' \
    --exclude='*' \
    "$ANKIFY_DATA_DIR/" "$REPO_DIR/历年真题库/"
else
  echo "⚠️ 未找到 $ANKIFY_DATA_DIR，跳过历年真题库同步。"
fi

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

COMMIT_MSG="${1:-sync: update obsidian notes & question bank ($(date '+%Y-%m-%d %H:%M'))}"
git commit -m "$COMMIT_MSG"
git push origin main

echo "🚀 已同步并推送到 GitHub！"
