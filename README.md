# Правитель Теней

Desktop RPG-прототип на Python и Tkinter, где игрок управляет державой от первого лица. Мир реагирует на указы правителя, а политическая ситуация собирается через несколько ИИ-ролей: канцлера, маршала, казначея, шпионмейстера и арбитра истории.

Интерфейс оформлен в цельной стимпанк-эстетике: латунь, медь, графитовый металл, темное дерево, приборные панели, аккуратные рамки и кастомные скроллбары.

## Возможности

- создание новой кампании по имени правителя, названию державы и замыслу мира;
- загрузка и автосохранение последней сессии;
- расчет последствий указов на разные сроки;
- летопись ходов и история правления;
- аудитории и события срока перед выполнением указа;
- приватные разговоры с советниками;
- NPC-досье, память персонажей и разговоры с доступными NPC;
- DeepSeek-интеграция через OpenAI-совместимый API;
- mock/demo-режим, если API-ключ не настроен.

## Быстрый старт

Требуется Python 3.12+.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe main.py
```

Если хотите использовать DeepSeek, укажите ключ в локальном `.env`:

```env
DEEPSEEK_API_KEY=
USE_MOCK_LLM=false
```

Если ключа нет, можно включить demo/mock-режим:

```env
USE_MOCK_LLM=true
```

## Конфигурация

Основные переменные окружения:

```env
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_BOOTSTRAP_MODEL=deepseek-chat
DEEPSEEK_MODEL=deepseek-reasoner
DEEPSEEK_FAST_MODEL=deepseek-chat
DEEPSEEK_STREAM_MODEL=deepseek-chat
DEEPSEEK_JSON_FALLBACK_MODEL=deepseek-chat
USE_MOCK_LLM=false
GAME_LANGUAGE=ru
REQUEST_TIMEOUT=25
DEEPSEEK_RETRIES=1
```

Файл `.env` не должен попадать в Git. Для примера настроек используйте `.env.example`.

## Структура проекта

```text
main.py                  точка запуска приложения
ruler_game/              основная игровая логика и Tkinter UI
ruler_game/assets/       локальные визуальные ассеты интерфейса
tests/                   автоматические тесты
docs/                    проектные заметки и планы
requirements.txt         зависимости
.env.example             шаблон локальной конфигурации
```

## Тесты

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Безопасность

Не публикуйте `.env`, API-ключи, токены и сохранения игроков. Репозиторий настроен так, чтобы локальные секреты и runtime-файлы не попадали в коммиты.
