# Гайд з підключення реальних 3D-рендерів та звуків Міку

Проєкт одразу працює «з коробки» завдяки вбудованим стилізованим спрайтам Міку (усі 14 анімацій + сітка `track_mouse` 5×3) та веселим синтезованим WAV-ефектам. Коли захочеш замінити їх на 3D-рендери з *Project DIVA / Culture* та оригінальні голоси/SFX — виконай кроки нижче.

---

## 1. 3D-модель Міку → Спрайт-листи (Blender)

### Де взяти модель
- **DeviantArt / BowlRoll / Nico Nico Seiga:** шукай `TDA Hatsune Miku Project DIVA PMX` або `YYB Hatsune Miku PMX`.
- Для імпорту `.pmx` / `.vmd` у Blender встанови безкоштовний аддон **`blender_mmd_tools`** (`https://github.com/UuuNyaa/blender_mmd_tools` / `powroupi/blender_mmd_tools`).

### Як відрендерити всі анімації за 1 команду
1. Імпортуй `.pmx` модель у Blender і збережи сцену в `raw_models/miku.blend`.
2. Назви потрібні Blender Actions відповідно до `assets/sprites/animations.json`:
   - `idle`, `walk`, `sit_taskbar`, `sit_window`, `drag`, `fall`, `land`, `jump_to_window`, `jump_off_window`, `greet`, `dance_miku`, `special_leek`, `sleep`.
3. Для **сітки слідкування за мишею 5×3** створи об'єкт `Empty` з іменем `LookTarget` перед обличчям Міку і прив'яжи до нього кістку голови/очей через констрейнт `Track To`.
4. Запусти пакетний рендер:
   ```powershell
   blender -b raw_models/miku.blend --python tools/blender_render_sprites.py -- --out assets/sprites --size 256 --fps 24
   ```
Скрипт автоматично збере прозорі спрайт-листи й оновить `assets/sprites/animations.json`.

---

## 2. Звукові ефекти (*Project DIVA*) та репліки Міку

### Де взяти звуки
- **The Sounds Resource** (готові WAV-кліпи):
  - *Hatsune Miku: Project DIVA (PSP)*: `https://sounds.spriters-resource.com/psp/hatsunemikuprojectdiva/`
  - *Hatsune Miku: Project DIVA X*: `https://sounds.spriters-resource.com/playstation-vita/hatsunemikuprojectdivax/`
  - *Hatsune Miku: Project DIVA Future Tone DX*: `https://sounds.spriters-resource.com/playstation-4/hatsunemikuprojectdivafuturetonedx/`

### Як підключити
1. Поклади `.wav` файли (рекомендовано 22050 або 44100 Hz, mono/stereo PCM) у папку `assets/audio/`.
2. Додай їхні назви у `assets/audio/audio_manifest.json` для відповідних подій (`greet`, `grab`, `jump`, `land`, `dance`):
   ```json
   {
     "greet": ["miku_hello.wav", "miku_sankyuu.wav"],
     "grab": ["diva_select.wav"],
     "jump": ["diva_jump.wav"],
     "land": ["diva_ok.wav"],
     "dance": ["miku_ooeeoo.wav"]
   }
   ```
Програма автоматично підхопить нові звуки при наступному запуску й буде випадково чергувати репліки.
