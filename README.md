# AudioClean — تنقية الصوت بالزر الأيمن في ويندوز

اضغط بالزر الأيمن على أي ملف صوت أو فيديو ← **تنقية الصوت** ← تظهر بجانبه نسخة بدون ضجيج
(مكيف، مروحة، ريح، زحمة ناس)، وصوتها أوضح وأعلى قليلًا.
بدون موقع، بدون اشتراك، وبدون رفع ملفاتك لأي مكان: كل المعالجة على جهازك.

**[⬇ تحميل AudioClean.zip](https://github.com/Alidev29/AudioClean/releases/latest/download/AudioClean-portable.zip)**
(ويندوز 10 / 11، 64-بت · حوالي 95 ميجا · كل شيء مرفق، ما يحتاج إنترنت بعد التحميل)

[English summary below](#english) · **[⬇ Download AudioClean.zip](https://github.com/Alidev29/AudioClean/releases/latest/download/AudioClean-portable.zip)**

---

## التحميل

اضغط **[⬇ تحميل AudioClean.zip](https://github.com/Alidev29/AudioClean/releases/latest/download/AudioClean-portable.zip)**
فيتحمّل الملف مباشرة (دائمًا آخر إصدار). أو من صفحة **[الإصدارات (Releases)](../../releases/latest)**.

> ⚠️ لا تحمّل "Source code"، فهذا كود البرنامج وليس البرنامج الجاهز.

## التثبيت

1. فك ضغط الملف في أي مكان (مثلًا التنزيلات).
2. اضغط مرتين على **`AudioClean.cmd`**.
   - إذا ظهر "Windows protected your PC": اضغط **More info** ثم **Run anyway**
     (يظهر لأن البرنامج غير موقّع رقميًا).
3. تفتح نافذة سوداء تعرض الخطوات وتنتهي بـ **`Ready.`**
   النصوص فيها بالإنجليزية، لأن هذه النافذة في ويندوز تعرض العربي مقلوبًا.
4. تقدر الآن تحذف المجلد الذي فككته. البرنامج مثبّت في `%LOCALAPPDATA%\Programs\AudioClean`.

لا يحتاج إنترنت: كل شيء داخل الملف المضغوط.

## الاستخدام

اضغط بالزر الأيمن على ملف صوت أو فيديو
← في ويندوز 11: **إظهار المزيد من الخيارات** (أو Shift+F10)
← **تنقية الصوت** ← اختر المستوى:

| المستوى | متى تستخدمه |
|---|---|
| **عادي** | الافتراضي. يشيل الضجيج بقوة في الأصوات المنخفضة (هواء، طنين، دقات المطر) وبلطف في الحادة (خشخشة المطر، حرف "س")، حتى ما يصفّر "س" |
| **خفيف** | أكثر طبيعية: يترك شيئًا من جو المكان (مقابلات، مكيف هادئ) |
| **قوي — ريح وزحمة** | مثل "عادي" مع فلتر إضافي للمقاطع المزعجة جدًا: ريح قوية أو زحمة ناس |

- يظهر الملف الجديد بجانب الأصلي واسمه فيه المستوى، مثل **`الاسم_clean_خفيف`**. الملف الأصلي لا يتغير أبدًا.
- **الفيديو:** الصورة تبقى كما هي بالضبط (بدون إعادة ضغط)، والصوت فقط يتغير، ويبقى متزامنًا مع الصورة.
- **رفع الصوت:** يُضبط على مستوى قياسي (−16 LUFS، مثل البودكاست ومنصات التواصل)، بحد أقصى +12 ديسيبل،
  ومع سقف يمنع التشويش. المقطع العالي أصلًا لا يُخفض.
- **المقاطع الطويلة** تُعالج على أجزاء (10 دقائق لكل جزء) حتى لا تمتلئ الذاكرة، ويظهر إشعار "جزء 2 من 6".
- **الصيغ:** mp3, wav, m4a, aac, flac, ogg, opus, wma, amr, mp4, mov, m4v, mkv, 3gp, webm.
  يطلع الملف بنفس صيغته، ما عدا wma و amr فيطلعان m4a.
- **زحمة الناس** هي الأصعب لأنها أصوات بشر مثل المتكلم: تخف كثيرًا لكن قد لا تختفي كلها.

**عدة ملفات:** من القائمة حتى 15 ملفًا في المرة (حد من ويندوز). لأكثر من ذلك اسحب الملفات وأفلتها على
`AudioClean.cmd` (تستخدم المستوى "عادي").

## التحديث

حمّل النسخة الجديدة، فك الضغط، واضغط مرتين على `AudioClean.cmd`.
لا تحتاج تحذف القديمة: يستبدلها تلقائيًا (ويغلقها لو كانت شغّالة).

## إزالة البرنامج

افتح cmd في `%LOCALAPPDATA%\Programs\AudioClean` واكتب:

```bat
AudioClean.cmd --uninstall
```

ثم احذف المجلد. سجل الأخطاء في `%LOCALAPPDATA%\AudioClean\log.txt`.

---

<a id="english"></a>
## English

**AudioClean** adds a right-click menu to Windows Explorer that removes background noise
(air conditioner, fan, wind, crowd) from audio and video files, then raises loudness a little.
Fully offline: nothing is uploaded.

- **Download:** **[⬇ Download AudioClean.zip](https://github.com/Alidev29/AudioClean/releases/latest/download/AudioClean-portable.zip)** (Windows 10 / 11, 64-bit · about 95 MB · everything included),
  unzip, double-click `AudioClean.cmd`. It installs to `%LOCALAPPDATA%\Programs\AudioClean`
  (no admin rights) and replaces an older version automatically.
- **Levels:** deep-filter runs once at full strength; part of the removed noise is then given back per band (gently above 4 kHz, so "s" sounds do not whistle). Normal: no noise given back below 4 kHz, 18 dB below the original above; light: 30 dB / 6 dB below the original; strong: like normal, with the post-filter on the deep-filter pass.
- **Output:** `<name>_clean_<level>.<ext>` next to the original. Video pictures are copied untouched; audio stays in sync.
  Loudness is raised to −16 LUFS (raise only, at most +12 dB, peaks under −1.5 dB).
- **How it works:** [DeepFilterNet 3](https://github.com/Rikorose/DeepFilterNet) (`deep-filter`) does the
  denoising; ffmpeg decodes, splits long files into 10-minute parts, joins them with a crossfade, measures
  loudness and encodes. A small Python app ties it together (queue, menu, toasts, self-install).

### Bundled components and licences

| Component | Licence |
|---|---|
| AudioClean | MIT (see `LICENSE`) |
| DeepFilterNet `deep-filter` 0.5.6 (code and model weights) | MIT / Apache-2.0 |
| ffmpeg 8.1.3, LGPL build with shared libraries | LGPL v2.1+ (source link in `licenses/ffmpeg-source.txt`) |
| Python 3.11 | PSF |

All allow commercial use of the cleaned files.

### Development

```bash
python -m pip install -e ".[test]"
python -m pytest -q                      # unit tests + ffmpeg tests (skip without ffmpeg)
AUDIOCLEAN_DEEP_FILTER=/path/to/deep-filter python -m pytest -q -o addopts=""   # + real deep-filter tests
python scripts/build_portable.py --out dist                                      # build the zip
```

Test markers: `ffmpeg` (needs ffmpeg/ffprobe on PATH), `deepfilter` (needs the real tool; off by default).
CI: `tests.yml` (Linux, every test), `windows.yml` (builds the zip and runs the user's flow on Windows),
`release.yml` (attaches the zip to a published release).

Design and plan: `docs/superpowers/specs/`, `docs/superpowers/plans/`.
