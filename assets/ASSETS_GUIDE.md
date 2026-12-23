# Гайд із 3D-рендерів та звуків Міку

Проєкт одразу працює «з коробки» з попередньо відрендереними 3D-спрайт-листами моделі *Hatsune Miku (Project DIVA F)* (`512 × 512 px`, усі 21 анімація в `assets/sprites/animations.json`, включно з плавними переходами, танцем `dance_miku` і сітками `track_mouse` / `track_mouse_sit` 5×3) та звуковими ефектами. Нижче описано, як перерендерити анімації або підключити власну модель / звуки.

---

## 1. 3D-модель Міку → Спрайт-листи (Blender 5.3)

### Основний пайплайн проєкту (`tools/render_diva_f_miku.py`)
Поточні спрайт-листи генеруються з FBX-моделі у `raw_models/extracted/Hatsune Miku (project diva f ).fbx` (та VMD-анімацій у `raw_models/motions/`, наприклад `walk.vmd`):

```powershell
# Перерендерити всі 21 анімацію
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --python tools/render_diva_f_miku.py

# Перерендерити лише одну конкретну анімацію (наприклад, dance_miku)
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --python tools/render_diva_f_miku.py -- --only dance_miku
```

Детальні стандарти кадрів, FPS, якорів і фізики волосся описані в [ANIMATIONS_GUIDE.md](../ANIMATIONS_GUIDE.md).

### Альтернативний рендер власної `.blend` / `.pmx` моделі
- Моделі формату `.pmx` / `.vmd` можна імпортувати у Blender через аддон **`blender_mmd_tools`** (`https://github.com/UuuNyaa/blender_mmd_tools`).
- Збережи сцену в `raw_models/miku.blend` із Blender Actions відповідно до `assets/sprites/animations.json` (для сітки `track_mouse` 5×3 додай `Empty` з іменем `LookTarget` і констрейнт `Track To` для голови/очей) та запусти:
  ```powershell
  & "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b raw_models/miku.blend --python tools/blender_render_sprites.py -- --out assets/sprites --size 512 --fps 14
  ```
Скрипт автоматично збере прозорі PNG спрайт-листи й оновить `assets/sprites/animations.json`.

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
