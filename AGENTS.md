# AGENTS.md — Регламент разработки и ИИ-вебмастера портала БРОО «Синяя птица» (`autism31-site`)

Референсный открытый портал (`BSD-3-Clause`) Белгородской региональной общественной организации помощи детям с расстройствами аутистического спектра (РАС) и другими ментальными нарушениями и их семьям **БРОО «Синяя птица»** (`autism31.ru`), построенный на стеке **Django 6.1 + [`django-edw 0.2.0`](https://github.com/infolabs/django-edw) + [`edw-publisher 0.5.0`](https://github.com/infolabs/edw-publisher) + PostgreSQL 16 + Redis**.

---

## 1. Регламент работы с контентом через MCP (`edw-publisher` + `edw-mcp`)

При управлении страницами, новостями, отчётами, карточками специалистов, историями родителей, меню или формами портала через MCP-сервер (`mcp__autism31__*` / `edw_mcp.server` с расширением `edw_publisher.mcp_ext`):

1. **Проверка политики публикации и дизайн-системы на старте**:
   - Вызовите `publisher_get_mcp_policy` для проверки текущего режима (`draft_only` или `allow_publish`), активного ролевого профиля (`webmaster` = 40 инструментов, `full` = 48 инструментов: `14 edw_*` + `34 publisher_*`) и состояния локального `System-One` ONNX pull-воркера (`Laya-EDW-S1`).
   - Вызовите `publisher_get_design_system` (или прочитайте ресурс `publisher://design-system/catalog`) для получения схем всех **24 типизированных блоков `ContentBlock`** и разрешённых CSS-токенов темы `bluebird-ui`.
   - Для проверки фактов, реквизитов, прошлых проектов, отчётов и специалистов используйте гибридный RAG-поиск **`publisher_knowledge_search`** (`FTS + Qwen3-Embedding ONNX + RRF`) вместо чтения всех страниц подряд.
2. **Точечная хирургия блоков вместо перезаписи массивов**:
   - На существующих сущностях (`Page`, `Publication`, `Person`) **всегда** используйте `publisher_patch_block`, `publisher_insert_block`, `publisher_move_block` и `publisher_delete_block`.
   - Никогда не передавайте параметр `blocks` в `publisher_upsert_page`, `publisher_upsert_publication` или `publisher_upsert_person`, если нужно обновить только метаданные (`title`, `subtitle`, `lead`, `geo_summary`, `key_facts`, `photo_file_id`, `term_ids`, `redirect_url`), чтобы случайно не перезаписать встроенные витрины `datamart_embed`.
3. **Строгие типизированные блоки вместо сырой HTML-вёрстки в `rich_text`**:
   - Не верстайте вручную сетки колонок, таблицы, карточки документов, таймлайны и фотогалереи в `rich_text`.
   - Применяйте нативные блоки:
     - `file_attachments` и `doc_links` — ежемесячные финансовые отчёты, годовые публичные отчёты, отчёты в Минюст России, устав и свидетельства (`django-filer`);
     - `gallery` (`layout: "showcase" | "grid"`) и `figure` — фоторепортажи занятий, мастерских и спецпроектов (с автоматическим лайтбоксом и очисткой технических имён файлов);
     - `step_timeline` — пошаговые маршруты ранней помощи семье, ПМПК и оформления документов;
     - `feature_cards`, `metrics_kpi`, `faq`, `callout`, `official_comment`, `expert_quote` — смысловые секции страниц и карточек грантовых проектов;
     - `datamart_embed` — встраивание реактивных фасетных витрин `DataMart` (с опцией хронологического фильтра `date_filter: "auto" | "sidebar" | "toolbar" | "off"` и SSR-снимком `.dm-snapshot` для GEO);
     - `form_embed` — форма первичной записи на консультацию (`form_slug: "consultation_intake"`).
   - Для материалов внешних СМИ о фонде (раздел `/o-nas/smi/`, витрина `bluebird-smi`) создавайте `Publication` с полем **`redirect_url`** (внешний URL СМИ или ссылка на PDF газетной полосы в Filer) и обложкой — никогда не оформляйте подборку СМИ обычной фотогалереей.
   - Витринные карточки `#40` («Фотопроект „Обнимая крыльями“») и `#46` («Отчёты в Минюст») также работают через `redirect_url` на канонические страницы `/proekty/obnimaya-krylyami/` и `/otchety/minyust/` — при актуализации их содержимого всегда редактируйте канонические `Page`, а не карточки-редиректы.
4. **Таксономия EDW (`Term`) и витрины данных (`DataMart`)**:
   - Перед тегированием сверяйте ID и пути терминов через `edw_datamart_map` или `edw_search_terms` — никогда не угадывайте целочисленные `term_id`:
     - **`publication-origin`** (`XOR` — строго один источник): `publication-origin/own` («Материалы „Синей птицы“»), `publication-origin/press-mention` («СМИ о „Синей птице“»), `publication-origin/external-digest` («Архивный дайджест инклюзивного образования»).
     - **`publication-genre`** (`OR` — тип материала): `news`, `program-project`, `monthly-report`, `annual-report`, `financial-report`, `minjust-report`, `media-mention`, `inclusive-digest`.
     - **`help-direction`** (`OR` — направление программы для `/proekty/`): `creative-studios`, `family-resource`, `mentors-volunteers`, `photo-stories`.
     - **`project-support`** (`XOR` — грантовая поддержка для `/proekty/`): `presidential-grant`, `regional-subsidy`, `asi-nko-sokrat`, `special-project`.
     - **`person-group`** (`XOR` — строго одна когорта персоны!): `person-group/team` (специалисты центра в `/o-nas/komanda/`, витрина `bluebird-team`) **или** `person-group/spasibo-mothers` (героини спецпроекта «Спасибо за тебя» в `/proekty/spasibo/`, витрина `bluebird-spasibo-mothers`, `layout_key="person_story"`). Никогда не смешивайте обе когорты у одной персоны.
     - **`person-competency`** (`OR` — профили специалистов): `management-consulting`, `speech-defectology`, `psychology`, `adaptive-pe`, `creative-workshops`, `pedagogy-tutoring`.
   - Активные витрины портала: `bluebird-projects` (`id=1`, `/proekty/`), `bluebird-reports` (`id=2`, `/otchety/`), `bluebird-team` (`id=3`, `/o-nas/komanda/`), `bluebird-news` (`id=4`, `/news/`), `bluebird-own-highlights` (`id=5`, тизер 4 новостей на главной `/`), `bluebird-spasibo-mothers` (`id=6`, `/proekty/spasibo/`), `bluebird-smi` (`id=9`, `/o-nas/smi/`).
5. **Медиагигиена, QA и приёмка в 1 клик (`draft_only`)**:
   - Ищите существующие файлы через `publisher_search_media`; новые фото и PDF загружайте через `publisher_attach_media` (для портретов передавайте точку фокуса лица `focal_x=0.5`, `focal_y=0.28..0.36`).
   - Проверяйте изменения через `publisher_preflight_check` (цель — `errors = []`, `geo_score >= 95`) и `publisher_visual_snapshot` (Desktop `1440×900` + Mobile `430×932`, `horizontal_overflow: false`).
   - Всегда проверяйте `public_reachability`: в режиме `draft_only` передавайте редактору фонда ссылку предпросмотра `/preview/<token>/` и мобильную карточку утверждения в 1 клик `/editorial/review/<token>/` (`publisher_manage_approvals`).
6. **Инвариант Zero-PII (152-ФЗ)**:
   - Заявки родителей из формы `consultation_intake` защищены режимом `purge_after_delivery=True`, клиентским `WebCrypto SHA-256 Micro-PoW` и обезличенным локальным `S1`-триажем. Никогда не запрашивайте персональные данные семей, телефоны или тексты обращений и не размещайте приватные контакты подопечных без явного публичного согласия.

---

## 2. Инварианты кода, доступности и дизайн-системы (при правке репозитория)

- **Доступность ГОСТ Р 52872 и сенсорно-бережный UX**: любые новые UI-компоненты в `bluebird/static/bluebird/bluebird.css` и `site.js` обязаны поддерживать масштабирование шрифта `data-bb-scale="85|100|125|150"`, высококонтрастные схемы `data-bb-theme="bw|wb|blue"` и сенсорный режим **«Спокойный тон»** (`html[data-bb-calm="1"]` и `prefers-reduced-motion: reduce` — мгновенное отключение анимаций и плавной прокрутки).
- **Сохранность исторических ссылок (`LegacyRedirect`)**: не удаляйте маршруты `301`-редиректов старого WordPress-сайта, `spasibo31.ru` и канонического редиректа `www.autism31.ru → autism31.ru` в `bluebird/middleware.py`.
- **Статический анализ (Astral `uv` + `Ruff` + `ty`), тесты и изоляция кэша**: перед коммитом проверяйте код через `uvx ruff check --no-cache .` и `uvx --with "django-stubs>=6.0" --with djangorestframework-stubs ty check` (конфигурация `[tool.ruff]`, `[tool.ty]` и PEP 735 `[dependency-groups]` `dev` в `pyproject.toml`), а также прогоняйте `pytest bluebird/tests/test_autism31_portal_and_redirects.py` (`settings.py` автоматически изолирует `pytest` на `LocMemCache`, не затрагивая Redis-кэш деревьев терминов `django-edw`).
