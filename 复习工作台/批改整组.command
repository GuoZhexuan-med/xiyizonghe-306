#!/bin/zsh
# Only grades locally saved answer tables. Does not contact AI or change Anki.
python3 "$(dirname "$0")/工具/workflow.py" collect-ready
printf '\n批改结果请在 Obsidian 的“复习工作台/复盘”中查看。按回车关闭。\n'
read -r
