"""UI strings (English / Arabic). Track/category names stay English: they become Studio One track names."""
from . import paths

STRINGS = {
    "en": {
        "title": "StemPrep - stems to Studio One session",
        "add_files": "Add files...", "add_folder": "Add folder...", "clear": "Clear",
        "preset": "Preset:", "presets_folder": "Presets folder",
        "session_name": "Session name:", "songs_folder": "Songs folder:",
        "copy_media": "Copy wavs to Media folder",
        "c_n": "#", "c_file": "File", "c_type": "Detected type", "c_conf": "Conf.",
        "c_name": "Track name", "c_fader": "Fader dB", "c_notes": "Notes",
        "box": "Session settings (editable)", "bpm": "BPM:", "key": "Key:",
        "analyse": "Analyse", "export": "Export session folder + plan",
        "status_start": "Add wav files to begin.", "dnd_hint": "  (drag&drop: pip install tkinterdnd2)",
        "loaded": "{n} file(s) loaded", "cleared": "Cleared", "analysing": "Analysing {f} ({i}/{n})",
        "done": "Done. Double-click a row to change its type.", "copying": "Copying {f} ({i}/{n})",
        "exported": "Exported: {folder}", "add_first": "Add wav files first.",
        "export_msg": "Session folder created:\n{folder}\n\nThe plan file is ready. Writing the Studio One .song itself is the next step (needs sample sessions).",
        "tempo_info": "detected {bf} -> {b} BPM | ref: {ref} | confidence {conf} | grid offset {off:+.0f} ms | alt: {alt}",
        "tempo_none": "no tempo detected - enter BPM manually",
        "key_info": "confidence {conf} | runner-up {alt}  (major/minor model; maqam music may read off)",
        "lang_button": "العربية",
    },
    "ar": {
        "title": "StemPrep - من الـ stems إلى session في Studio One",
        "add_files": "إضافة ملفات...", "add_folder": "إضافة فولدر...", "clear": "مسح",
        "preset": "الـ Preset:", "presets_folder": "فولدر الـ Presets",
        "session_name": "اسم الـ session:", "songs_folder": "فولدر الـ Songs:",
        "copy_media": "نسخ الـ wav إلى فولدر Media",
        "c_n": "#", "c_file": "الملف", "c_type": "النوع المكتشف", "c_conf": "الثقة",
        "c_name": "اسم التراك", "c_fader": "الـ Fader dB", "c_notes": "ملاحظات",
        "box": "إعدادات الـ session (قابلة للتعديل)", "bpm": "BPM:", "key": "الـ Key:",
        "analyse": "تحليل", "export": "تصدير فولدر الـ session + الخطة",
        "status_start": "أضف ملفات wav للبدء.", "dnd_hint": "  (للسحب والإفلات: pip install tkinterdnd2)",
        "loaded": "تم تحميل {n} ملف", "cleared": "تم المسح", "analysing": "جاري تحليل {f} ({i}/{n})",
        "done": "تم. اضغط مرتين على أي صف لتغيير نوعه.", "copying": "جاري نسخ {f} ({i}/{n})",
        "exported": "تم التصدير: {folder}", "add_first": "أضف ملفات wav أولاً.",
        "export_msg": "تم إنشاء فولدر الـ session:\n{folder}\n\nملف الخطة جاهز. كتابة ملف الـ .song نفسه هي الخطوة التالية (محتاجة sessions نموذجية).",
        "tempo_info": "المكتشف {bf} -> {b} BPM | المرجع: {ref} | الثقة {conf} | إزاحة الـ grid {off:+.0f} ms | بدائل: {alt}",
        "tempo_none": "لم يتم اكتشاف tempo - اكتب الـ BPM يدوياً",
        "key_info": "الثقة {conf} | الاحتمال الثاني {alt}  (نموذج major/minor؛ الموسيقى الشرقية قد تعطي نتيجة غير دقيقة)",
        "lang_button": "English",
    },
}


def get_lang():
    return paths.load_settings().get("lang", "en")


def set_lang(lang):
    s = paths.load_settings()
    s["lang"] = lang
    paths.save_settings(s)


def make_tr(lang):
    table = STRINGS.get(lang, STRINGS["en"])

    def tr(key, **kw):
        s = table.get(key) or STRINGS["en"][key]
        return s.format(**kw) if kw else s
    return tr
