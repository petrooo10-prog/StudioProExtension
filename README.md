# StemPrep v0.9 (نسخة أولية)

برنامج مستقل (Windows 10/11) بياخد stems (wav) ويحلّلها:
- نوع الآلة من اسم الملف أولاً، ثم من الصوت كاحتياطي
- أسماء مرقّمة (Vocal 1, Vocal 2 ...) وألوان من الـ preset
- BPM (رقم صحيح) من الـ Kick/Drums، وقياس إزاحة الـ grid
- الـ key من التراكات اللحنية
- قيم fader مقترحة لـ rough mix (-12 لـ -6 dB)

## أسهل setup على أي جهاز: ملف StemPrep.exe واحد
بدون Python وبدون تثبيت. انسخ الملف وشغّله (Windows 10/11).
أول مرة على جهاز جديد: شغّل `StemPrep.exe --selftest` من CMD، أو انظر رسالة النتيجة.

للحصول على الـ exe (مرة واحدة فقط):
- **أ) على جهاز عليه Python:** دوس مرتين على `build_exe.bat` ← `dist\StemPrep.exe`
- **ب) من غير Python خالص:** ارفع المشروع على GitHub ← تبويب Actions ← "Build Windows exe" ← Run workflow ← نزّل `StemPrep-windows`

لو ظهرت شاشة "Windows protected your PC": More info ← Run anyway (لأن الملف غير موقّع).

## التشغيل بالـ Python (للتطوير)
دوس مرتين على `START_HERE_Windows.bat` (بيثبّت المكتبات أول مرة ويفتح البرنامج، ويعرض أي خطأ).
محتاج Python 3.10+ مثبّت وعليه "Add to PATH".

## التشغيل يدوي
    pip install numpy scipy soundfile tkinterdnd2
    python run_stemprep.py            # الواجهة
    python -m stemprep.cli <folder>   # سطر أوامر

## بناء الـ exe
شغّل `build_exe.bat` على Windows → `dist\StemPrep.exe`

## الاستماع للتراكات
بعد Analyse اختار أي تراك: بتشوف الـ waveform وعلامة **first sound** (أول مكان فيه صوت فعلي). اضغط على الـ waveform عشان يشتغل من النقطة دي.
Space تشغيل/إيقاف، ←/→ تقديم/تأخير 2 ثانية، ↑/↓ التراك اللي بعده من نفس النقطة (للمقارنة)، F أول صوت.
التشغيل بـ winsound (Windows فقط، بدون مكتبات إضافية).

## التصنيف والتعلّم
ترتيب الثقة: ما علّمته للبرنامج ← كلمات اسم الملف ← تراكات شبيهة اتصنّفت قبل كده ← قواعد صوتية.
غيّر أي نوع غلط بالضغط مرتين على الصف (بيتعلّم فوراً)، وبعد المراجعة اضغط **Remember labels**.
**Save feedback...** بيحفظ أرقام فقط (مش صوت) تقدر تبعتها عشان تتظبط القواعد على تراكاتك.

## الـ key والـ chords
الـ key والـ chords بيتحسبوا من **مجموع كل التراكات** (بوزن الـ fader) بعد فصل الجزء الهارموني، مع تقدير الـ tuning.
لو كتبت الـ key بإيدك (مثلاً A minor) الـ chords بتتبعه بقوة أكبر.

## الـ rough mix (الـ faders)
التوازن بيتحسب على **الـ loudness** (قياس شبه BS.1770 وقت ما التراك شغال) مش على الـ peak:
- الفوكال الـ lead هو المرجع، والـ backing تحته بـ 6 dB
- الـ kick/drums/bass أقوى (حوالي 4-6 dB تحت الفوكال)، والـ guitar/keys/oud/qanun خلف الفوكال، والـ pads والكمنجات أبعد
- المجموع يقع على **Mix loudness target** (افتراضي -20 LUFS)، وفيه حماية إن مفيش تراك يعدّي -3 dBFS بعد الـ fader
كل الأرقام قابلة للتعديل من **Edit colours & levels** (Balance لكل نوع). وضع **Peak range (legacy)** لسه موجود.

## الخطوات
1. Add files (أو اسحبهم) ← 2. Analyse ← 3. Export session ← 4. Open in Studio Pro (زرار تحت، أو بيسألك بعد الـ Export)

## الـ Presets
زرار **Edit colours & levels** فوق: بتختار لون كل نوع تراك وهدف الـ fader، وبتحفظ الـ preset أو تحفظه باسم جديد.
الملفات نفسها في `%APPDATA%\StemPrep\presets\*.json`.

## مكان الحفظ
افتراضياً: `Documents\Studio One\Songs\<اسم الـ session>\` (قابل للتغيير من الواجهة).

## الـ session الناتجة (.song)
- بتتكتب في `Documents\Studio One\Songs\<الاسم>\<الاسم>.song` + فولدر `Media` فيه الـ wavs
- كل التراكات عند صفر، الـ time stretch مقفول (tempoFollow=0، الأحداث بالثواني)، الـ BPM والـ key والـ faders متسجّلين
- الـ chords (major/minor triads فقط) بتتكتب في الـ Chord track لو الخيار مفعّل

## لسه ناقص / غير مُتحقَّق منه داخل Studio One
- أول فتح لـ session مولّدة لازم يتجرب؛ لو ظهرت رسالة خطأ ابعتها
- الـ key الـ major (كلمة `major`) والـ chords غير الـ major/minor مش متأكد منهم
- موديل ML لتمييز guitar/keys/synth (الحالي: اسم الملف + قواعد صوتية بسيطة)
- الواجهة لم تُختبر بعد (بيئة التطوير مفيهاش tkinter)
