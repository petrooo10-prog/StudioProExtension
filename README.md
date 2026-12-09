# StemPrep v0.3 (نسخة أولية)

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

## الـ Presets
`%APPDATA%\StemPrep\presets\*.json` (الألوان، الترتيب، target الـ fader، قواعد الترقيم).
انسخ `Default.json` وعدّل عليه.

## مكان الحفظ
افتراضياً: `Documents\Studio One\Songs\<اسم الـ session>\` (قابل للتغيير من الواجهة).

## لسه ناقص
- كتابة ملف .song نفسه (محتاج الـ sessions النموذجية)
- موديل ML لتمييز guitar/keys/synth (الحالي: اسم الملف + قواعد صوتية بسيطة)
- الاختبارات لحد الآن على صوت اصطناعي؛ الواجهة لم تُختبر بعد
