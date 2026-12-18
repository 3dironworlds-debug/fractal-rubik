from pathlib import Path
import os

TRANSLATIONS = {'بازی آزاد': 'Free play', 'بازی زمان\u200cدار': 'Timed play', 'روبیک بزرگ': 'Big cube', 'روبیک کوچک': 'Mini cube', 'چرخش -۹۰°': 'Turn -90°', 'چرخش +۹۰°': 'Turn +90°', 'مخلوط انتخابی': 'Shuffle selected', 'مخلوط همه روبیک\u200cها': 'Shuffle all cubes', 'بازگشت': 'Undo', 'انجام دوباره': 'Redo', 'توقف / ادامه': 'Pause / resume', 'لغو صف': 'Stop queue', 'ذخیره': 'Save', 'بارگذاری': 'Load', 'دوربین اولیه': 'Reset camera', 'راهنما': 'Help', 'سریع\u200cتر': 'Faster', 'آهسته\u200cتر': 'Slower', 'بازی جدید': 'New game', 'گزارش پیشرفت': 'Progress', 'یک حالت بازی را انتخاب کنید.': 'Choose a game mode.', 'روبیک تو در تو': 'Fractal Rubik', 'انتخاب حالت بازی': 'Game mode', 'انتخاب اندازه': 'Cube scale', 'محور چرخش': 'Rotation axis', 'لایه (بیرونی / وسط)': 'Layer (outer / middle)', 'چرخش دستی': 'Manual rotation', 'پازل و ابزارها': 'Puzzle and tools', 'روی خانهٔ رنگی بکشید تا بچرخد': 'Drag a colored sticker to turn', 'درگ راست: دوربین | چرخ ماوس: زوم': 'Right drag: orbit | Wheel: zoom', 'وضعیت بازی': 'Game status', 'حالت': 'Mode', 'زمان': 'Time', 'کوچک\u200cهای حل\u200cشده': 'Solved minis', 'حرکت\u200cها': 'Moves', 'رکورد زمان\u200cدار': 'Best time', 'وضعیت فعلی': 'Current state', 'پیروزی! روبیک تو در تو حل شد': 'Victory! Nested cube solved', 'برای بازی دوباره یکی از گزینه\u200cهای بالا را انتخاب کنید': 'Choose a mode above to play again', 'انتخاب': 'Select', 'زمان\u200cدار': 'Timed', 'آزاد': 'Free', 'حل شده': 'Solved', 'مخلوط': 'Mixed', 'آماده': 'Ready', 'در حال بازی': 'Playing', 'مکث': 'Paused', 'برنده!': 'Winner!', 'تبریک! همهٔ روبیک\u200cها حل شدند.': 'Congratulations! All cubes solved.', 'ماوس چپ: چرخش | ماوس راست: دوربین': 'Left mouse: turn | Right: orbit', 'برای شروع، یک حالت بازی انتخاب کنید.': 'Choose a game mode to begin.', 'بازی متوقف است؛ دکمهٔ ادامه را بزنید.': 'Paused; press resume to continue.', 'هدف: یک\u200cدست\u200cکردن رنگ همهٔ روبیک\u200cها': 'Goal: solve all cube colors', 'تبریک! روبیک\u200cها حل شدند!': 'Congratulations! Cubes solved!', 'نوع بازی را انتخاب کنید': 'Choose a game mode', 'بازی جدید شروع شد؛ رنگ\u200cها را یکدست کنید!': 'New game started; solve the colors!', 'راهنما: ماوس چپ چرخش، راست دوربین، وسط جابه\u200cجایی': 'Left: turn | Right: orbit | Middle: pan', 'ذخیره بارگذاری شد؛ برای ادامه، مکث را بردارید': 'Save loaded; resume to continue', 'بارگذاری ناموفق بود؛ گزارش کنسول را بررسی کنید': 'Load failed; see console', 'بازی در پوشه saves ذخیره شد': 'Game saved in saves folder', 'ذخیره ناموفق بود؛ گزارش کنسول را بررسی کنید': 'Save failed; see console', 'در مسابقهٔ زمان\u200cدار بازگشت غیرفعال است': 'Undo disabled in timed mode'}

PATH = Path(__file__).resolve().parent.parent / "saves" / "language.txt"

def language():
    try:
        value = PATH.read_text(encoding="utf-8").strip()
    except OSError:
        value = "fa"
    return os.environ.get("FRACTAL_LANGUAGE", value) if os.environ.get("FRACTAL_LANGUAGE", value) in ("fa", "en") else "fa"

def translate(value, lang):
    if lang != "en": return str(value)
    value = str(value)
    if value in TRANSLATIONS: return TRANSLATIONS[value]
    for pattern, replacement in [("کوچک‌های حل‌شده: ", "Solved minis: "), ("زمان ", "Time "), (" | حرکت‌ها ", " | Moves "), ("حل کامل با ", "Solved in "), (" حرکت", " moves")]:
        value = value.replace(pattern, replacement)
    return value

def toggle(current):
    new = "en" if current == "fa" else "fa"
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(new, encoding="utf-8")
    os.environ["FRACTAL_LANGUAGE"] = new
    return new
