---
description: Показать список всех доступных команд `/o/*` с описаниями
model: neuralgate/nvidia/nemotron-3.5-lightning:free
---

Покажи на экране список всех доступных команд оркестрации.
Для этого перечисли файлы `.opencode/commands/o/*.md`, прочитай у каждого поле `description` из YAML-frontmatter и выведи таблицу «Команда — Что делает» в порядке: start, finish, topics, switch, close, archive, docs, help, update, model-strong, model-weak. В отдельной колонке укажи модель из поля `model` (если поля нет — модель текущей сессии).
В конце добавь: полный список команд OpenCode, включая встроенные, виден по `/` в TUI.
