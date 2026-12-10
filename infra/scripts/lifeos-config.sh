#!/usr/bin/env bash
# LifeOS control panel: AI provider/model, API keys, administrator, restart, admin site.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE=(docker compose)
if [ -f "$ROOT/.env" ]; then COMPOSE+=(--env-file "$ROOT/.env"); fi
COMPOSE+=(-f "$ROOT/infra/compose/docker-compose.yml")
ENVCTL=(python3 "$ROOT/infra/scripts/lifeos-env.py")
ADMIN_URL="http://localhost:27341/admin/"
APP_URL="http://localhost:27340/"

env_get() { "${ENVCTL[@]}" get "$1"; }
env_set() { "${ENVCTL[@]}" set "$1" "$2"; }

info() {
  local text="${*//\\n/$'\n'}"
  zenity --info --title="LifeOS" --width=460 --text="$text"
}
error() {
  local text="${*//\\n/$'\n'}"
  zenity --error --title="LifeOS" --width=460 --text="$text"
}

apply_ai() {
  cd "$ROOT"
  local output
  if ! output="$("${COMPOSE[@]}" up -d backend worker beat 2>&1)"; then
    error "Не удалось применить настройки.\n\n$output"
    return 1
  fi
}

choose_ollama_model() {
  local models
  models="$(curl -fsS --max-time 5 http://localhost:11434/api/tags 2>/dev/null \
    | python3 -c 'import sys,json; print("\n".join(m["name"] for m in json.load(sys.stdin).get("models", [])))' \
    || true)"
  if [ -z "$models" ]; then
    error "Локальный Ollama не отвечает.\n\nПроверьте: systemctl --user status ollama\nи что модели скачаны: ollama list"
    return 1
  fi
  local current choice
  choice="$(printf '%s\n' "$models" | zenity --list --title="LifeOS — локальная модель" \
    --text="Модели Ollama на этом ноутбуке:" --column="Модель" --width=420 --height=320 2>/dev/null || true)"
  [ -n "$choice" ] || return 1
  env_set AI_MODEL "$choice"
}

configure_ai() {
  local choice
  choice="$(zenity --list --title="LifeOS — AI-ассистент" --width=520 --height=360 \
    --text="Выберите, где работают модели. Ключ нужен только для облачных." \
    --column="Провайдер" --column="Описание" \
    "Ollama (локально)" "Бесплатно, работает на ноутбуке без интернета" \
    "OpenRouter" "Облако, много моделей, нужен API-ключ" \
    "Anthropic" "Claude напрямую, нужен ключ Anthropic" \
    "Демо (fake)" "Без сети и ключей, простые ответы" \
    --print-column=1 2>/dev/null || true)"
  [ -n "$choice" ] || return 1
  env_set AI_ENABLED true

  case "$choice" in
    "Ollama (локально)")
      env_set AI_PROVIDER ollama
      choose_ollama_model || return 1
      ;;
    OpenRouter)
      local key model default_model prev
      prev="$(env_get AI_PROVIDER)"
      default_model="openai/gpt-4o-mini"
      if [ "$prev" = openrouter ]; then default_model="$(env_get AI_MODEL)"; fi
      env_set AI_PROVIDER openrouter
      key="$(zenity --entry --title="LifeOS — OpenRouter" --width=520 --hide-text \
        --text="API-ключ OpenRouter (sk-or-v1-…):" 2>/dev/null || true)"
      [ -n "$key" ] && env_set OPENROUTER_API_KEY "$key"
      if [ -z "$(env_get OPENROUTER_API_KEY)" ]; then
        error "Без ключа OpenRouter облачные модели не работают.\nКлюч создаётся на openrouter.ai/keys"
        return 1
      fi
      model="$(zenity --entry --title="LifeOS — модель OpenRouter" --width=520 \
        --text="Идентификатор модели (например openai/gpt-4o-mini):" \
        --entry-text="$default_model" 2>/dev/null || true)"
      [ -n "$model" ] && env_set AI_MODEL "$model"
      ;;
    Anthropic)
      local key model default_model prev
      prev="$(env_get AI_PROVIDER)"
      default_model="claude-opus-5-5"
      if [ "$prev" = anthropic ]; then default_model="$(env_get AI_MODEL)"; fi
      env_set AI_PROVIDER anthropic
      key="$(zenity --entry --title="LifeOS — Anthropic" --width=520 --hide-text \
        --text="Ключ Anthropic (sk-ant-…):" 2>/dev/null || true)"
      [ -n "$key" ] && env_set ANTHROPIC_API_KEY "$key"
      if [ -z "$(env_get ANTHROPIC_API_KEY)" ]; then
        error "Без ключа Anthropic модели Claude не работают."
        return 1
      fi
      model="$(zenity --entry --title="LifeOS — модель Claude" --width=520 \
        --text="Модель:" --entry-text="$default_model" 2>/dev/null || true)"
      [ -n "$model" ] && env_set AI_MODEL "$model"
      ;;
    "Демо (fake)")
      env_set AI_PROVIDER fake
      env_set AI_MODEL ""
      ;;
  esac

  apply_ai || return 1
  local model_label
  model_label="$(env_get AI_MODEL)"
  [ -n "$model_label" ] || model_label="по умолчанию"
  info "Готово.\n\nПровайдер: $(env_get AI_PROVIDER)\nМодель: $model_label\n\nОткройте AI-ассистент и включите доступ к разделам."
}

create_admin() {
  local email
  email="$(zenity --entry --title="LifeOS — администратор" --width=460 \
    --text="Email администратора:" --entry-text="admin@lifeos.local" 2>/dev/null || true)"
  [ -n "$email" ] || return 1
  local output status password
  output="$(cd "$ROOT" && "${COMPOSE[@]}" exec -T backend python manage.py create_admin "$email" 2>&1)" || {
    error "Не удалось создать администратора:\n$output"
    return 1
  }
  password="$(printf '%s\n' "$output" | sed -n 's/^Password: //p')"
  info "Администратор готов.\n\nEmail: $email\nПароль: $password\n\nВход в админку: $ADMIN_URL\nПароль можно сменить там же."
}

restart_stack() {
  cd "$ROOT"
  if ! "$ROOT/infra/scripts/lifeos-start-stack.sh"; then
    error "Стек не поднялся. Лог: ~/.local/state/lifeos/stack.log"
    return 1
  fi
  info "Приложение запущено: $APP_URL"
}

show_status() {
  cd "$ROOT"
  local docker_status ai
  docker_status="$("${COMPOSE[@]}" ps 2>&1 || true)"
  ai="AI_ENABLED=$(env_get AI_ENABLED)  AI_PROVIDER=$(env_get AI_PROVIDER)  AI_MODEL=$(env_get AI_MODEL)"
  printf '%s\n\n%s\n' "$ai" "$docker_status" \
    | zenity --text-info --title="LifeOS — статус" --width=780 --height=420
}

while true; do
  action="$(zenity --list --title="LifeOS — настройки" --width=520 --height=380 \
    --text="Что сделать?" --column="Действие" --hide-header \
    "AI: провайдер и модель" \
    "Создать администратора" \
    "Перезапустить приложение" \
    "Открыть приложение" \
    "Открыть админку Django" \
    "Показать статус" \
    "Открыть файл настроек (.env)" 2>/dev/null || true)"
  case "$action" in
    "AI: провайдер и модель") configure_ai ;;
    "Создать администратора") create_admin ;;
    "Перезапустить приложение") restart_stack ;;
    "Открыть приложение") "$ROOT/infra/scripts/lifeos-app.sh" & ;;
    "Открыть админку Django") xdg-open "$ADMIN_URL" ;;
    "Показать статус") show_status ;;
    "Открыть файл настроек (.env)") xdg-open "$ROOT/.env" ;;
    *) exit 0 ;;
  esac
done
