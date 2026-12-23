# Agent.md — Hatsune Miku Desktop Mascot

Головний технічний довідник та правила розробки проєкту **Hatsune Miku Desktop Mascot** (Windows, Python).

- **Репозиторій:** `https://github.com/xto-ia/Hatsune-Miku-desctop.git`
- **Цільова ОС:** Windows 10 / 11 (один основний монітор)
- **Стек:** Python 3.11+, `PySide6`, Win32 API через `ctypes` / `winreg`, `Pillow`, `pytest` + `pytest-qt`
- **Мова інтерфейсу:** англійська (шрифт `assets/fonts/basiic.ttf`)

---

## 1. Правила розробки (Agent Rules)

1. **Оптимізація понад усе:** Програма працює у фоні постійно. Заборонено:
   - масштабувати спрайти на кожному кадрі (масштабувати один раз у кеш `QPixmap` при зміні `scale`);
   - робити важке опитування всіх вікон Windows 60 разів на секунду (використовувати `SetWinEventHook` + кеш вікон і швидкий шлях для одного `target_window_hwnd`);
   - залишати активні таймери рендеру або `QMovie`, коли Міку або вікно налаштувань приховані (`hideEvent` / `HIDDEN_FULLSCREEN`).
   - Адаптивний FPS: ~30 FPS (`CoarseTimer`) у спокої, ~60 FPS (`PreciseTimer`) під час `DRAG` / `FALL`.
2. **Без ШІ в рантаймі:** Поведінка Міку реалізується скінченним автоматом (`core/fsm.py`), без ML/LLM.
3. **Без контекстного меню на аватарі:** ПКМ по Міку ігнорується. Керування — виключно через системний трей (`39`) та вікно налаштувань `Miku Desktop.exe`.
4. **Готовність до пакування в `.exe`:** Усі шляхи до `assets/` визначаються через `src/miku_desktop/paths.py` (`get_resource_path()`, `get_ui_dir()`, `get_fonts_dir()` тощо), сумісно з `sys._MEIPASS`.
5. **Тестованість без реальних вікон Windows:** Win32 API інкапсульовано за протоколами (`win32/types.py`) для мокування в unit- та integration-тестах. Після кожної суттєвої зміни проганяти `.\.venv\Scripts\pytest.exe tests`.
6. **Стандарти анімацій:** Рендери спрайтів мають відповідати [ANIMATIONS_GUIDE.md](ANIMATIONS_GUIDE.md).

---

## 2. Поточна архітектура та функціонал

### 2.1. Взаємодія та фізика
- **Drag & Throw:** затискання ЛКМ переводить Міку в `DRAG` із маятниковим гойданням (`GrabPendulum`). При відпусканні — м'яка посадка на верхню грань вікна (якщо відпущено повільно поруч) або фізика польоту (`PhysicsBody`: гравітація, опір повітря, відскок від країв екрана, приземлення на панель задач чи вікно).
- **Клік ЛКМ:** короткий клік без перетягування викликає `GREET` + звукову репліку.
- **Слідкування за мишею (`core/mouse_tracker.py`):** 5×3 сітка ракурсів (15 кадрів) із гістерезисом радіусу та плавним крокуванням; окремі стани `TRACK_MOUSE` (стоячи) та `TRACK_MOUSE_SIT` (сидячи).

### 2.2. Зонування екрана (`core/zones.py`, `ui/zone_overlay.py`)
- Користувач може дозволити весь екран (`zone_full_screen`) або налаштувати ліву й праву зони (`5% – 100%`). Якщо обидві зони вимкнені або перекриваються (`left_pct + right_pct >= 100`), автоматично вмикається `zone_full_screen`.
- Для вузьких зон (`< miku_width`, зокрема `5%`) застосовується `get_edge_overhangs()`, що дозволяє прозорим краям спрайта трохи виходити за межу екрана, аби Міку могла самостійно заходити й сидіти всередині 5%-ї зони зі збереженням фізики.
- Якщо Міку залишили в забороненому центрі на панелі задач, вона чекає 5–15 секунд і повертається в найближчу дозволену зону.
- Інтерактивний оверлей `ZoneOverlayManager` / `ZoneBandWidget`: біло-блакитна напівпрозора клітинка (gingham) із 3-ступеневим переходом палітри **`синій (25%) → лавандовий (37.5%) → рожевий (50%+)`**. Оверлей автоматично ховається при згортанні вікна налаштувань або при втраті фокусу додатком (`applicationStateChanged`).

### 2.3. Windows API, Z-order та автозапуск (`win32/`)
- **`window_tracker.py`:** `EnumWindows` із фільтрацією системних, прихованих (`DWMWA_CLOAKED`), клік-скрізних (`WS_EX_TRANSPARENT`, `WS_EX_NOACTIVATE`, `WS_EX_LAYERED` з `alpha < 20`) та перекритих вікон (`is_top_edge_occluded`), точні рамки через `DWMWA_EXTENDED_FRAME_BOUNDS` із масштабуванням DPI.
- **`zorder.py`:**
  - Вільний стан / панель задач → `HWND_TOPMOST` поверх `Shell_TrayWnd` (з автоматичним відновленням при перемиканні активних вікон).
  - Сидіння на вікні `T` → зняття `TOPMOST` і позиціонування рівно над `T` (із захистом від випадкової промоції в `TOPMOST`, коли `prev_hwnd` має `WS_EX_TOPMOST`).
- **`hooks.py`:** `SetWinEventHook` для реакції на активацію/переміщення/закриття вікон без постійного опитування.
- **`autostart.py`:** керування автозапуском поточного користувача через `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`MikuDesktop`, тихий запуск через `pythonw.exe` або зібраний `.exe`).

### 2.4. Інтерфейс користувача (`ui/`)
- **`settings_dialog.py`:** світле frameless-вікно у стилі **Windows 95 / Neocities** (`#D4D0C8` / `#DFDCD5`, чорно-коричневий текст `#2B211C`, шрифт `basiic`, 3D bevel-рамки):
  - Кастомний перетягуваний заголовок `Miku Desktop.exe` із піксельними Win95-кнопками згортання/закриття.
  - Верхній анімований пастельний банер (`assets/ui/top_banner.gif`).
  - Ліва колонка: 4 пунктирні `QGroupBox` (`Behavior`, `Scale`, `Audio`, `Screen Zoning`) з анімованими піксельними іконками біля заголовків, міні-зірочками у вільних областях і піксельними трикутниками `▲`/`▼` на `QSpinBox`.
  - Права колонка: заглиблена сцена `StageFrame` із пререндереним пастельним фоном (`miku_stage_bg.png`), анімованою Міку (`angai313-miku.gif`) та піксельними GIF-стікерами (`assets/ui/stickers/`).
  - Нижня біжуча строка `BlinkieMarqueeWidget` із циклом `Miku → Miku → Beam` (`assets/ui/blinkies/`).
  - Усі `QMovie` та таймер біжучої строки автоматично ставляться на паузу при `hideEvent` / `closeEvent`.
- **`tray.py`:** піксельна іконка `39` у стилі Win95 (`assets/icons/tray_39.png` + програмний fallback) та світле Win95-меню (`Settings`, `Hide Miku` / `Show Miku`, `Quit`).

---

## 3. Структура проєкту

```text
Hatsune Miku desctop/
├── Agent.md                          # Цей документ (архітектура, правила, тести)
├── README.md                         # Опис проєкту та інструкція запуску
├── ANIMATIONS_GUIDE.md               # Стандарти рендеру анімацій
├── Start Miku.bat                    # Тихий запуск без консолі (pythonw.exe)
├── main.py                           # Лаунчер у корені
├── pyproject.toml / requirements.txt # Конфігурація та залежності
│
├── assets/
│   ├── fonts/basiic.ttf              # Ретро-шрифт UI
│   ├── icons/tray_39.png             # Піксельна іконка трею "39" (Win95)
│   ├── ui/                           # UI-графіка: angai313-miku.gif, miku_stage_bg.png,
│   │   ├── blinkies/                 # top_banner.gif, arrow_up/down.png, blinkies/, stickers/
│   │   └── stickers/
│   ├── sprites/                      # animations.json та спрайт-листи анімацій
│   └── audio/                        # audio_manifest.json та WAV-файли
│
├── tools/                            # Офлайн-скрипти генерації асетів
│   ├── generate_ui_assets.py         # Пререндер фону сцени, банера, стікерів, стрілок
│   ├── generate_tray_icon.py         # Генерація піксельної іконки Win95 "39"
│   ├── generate_placeholders.py      # Генератор тестових спрайтів та WAV
│   ├── blender_render_sprites.py     # Пакетний рендер 3D-моделі в Blender
│   ├── render_diva_f_miku.py         # Скрипт рендеру моделі Project DIVA F
│   └── vmd_loader.py                 # Завантажувач VMD-анімацій
│
├── src/miku_desktop/
│   ├── main.py                       # Точка входу, зв'язування модулів, single-instance mutex
│   ├── paths.py                      # Шляхи до ресурсів і config.json (PyInstaller-ready)
│   ├── config.py                     # AppConfig + атомарне збереження JSON
│   ├── core/
│   │   ├── geometry.py               # Rect, Point, headroom, придатність вікон
│   │   ├── physics.py                # PhysicsBody, GrabPendulum, DragVelocityTracker
│   │   ├── mouse_tracker.py          # 5x3 сітка слідкування за курсором
│   │   ├── zones.py                  # Зонування екрана та get_edge_overhangs()
│   │   └── fsm.py                    # Автономний скінченний автомат Міку
│   ├── win32/
│   │   ├── types.py                  # Протоколи WindowProvider / ZOrderBackend
│   │   ├── window_tracker.py         # EnumWindows, DWM bounds, occlusion, fullscreen
│   │   ├── zorder.py                 # ZOrderManager (TOPMOST vs above target)
│   │   ├── hooks.py                  # SetWinEventHook
│   │   └── autostart.py              # Автозапуск через HKCU\...\Run
│   ├── assets/sprite_manager.py      # Завантаження спрайт-листів і кеш QPixmap
│   ├── audio/sound_manager.py        # QSoundEffect, гучність, mute
│   └── ui/
│       ├── avatar_window.py          # Прозоре вікно аватара, адаптивний FPS, drag/click
│       ├── settings_dialog.py        # Світле Win95/Neocities вікно налаштувань
│       ├── zone_overlay.py           # Пастельний gingham-оверлей редагування зон
│       └── tray.py                   # Системний трей "39"
│
└── tests/
    ├── conftest.py
    ├── unit/                         # test_config, test_geometry, test_physics,
    │                                 # test_mouse_tracker, test_fsm, test_zones, test_zorder_logic
    └── integration/                  # test_sprite_manager, test_sound_manager,
                                      # test_avatar_window, test_settings_dialog
```

---

## 4. Тестування

```powershell
# Повний набір тестів (unit + integration)
.\.venv\Scripts\pytest.exe tests
```

Усі модулі ядра (`config`, `geometry`, `physics`, `mouse_tracker`, `zones`, `fsm`, `zorder`, `window_tracker`) та UI (`avatar_window`, `settings_dialog`, `sprite_manager`, `sound_manager`) покриті автоматичними тестами без залежності від реального робочого столу.
