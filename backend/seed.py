import json
from backend.database import DB_PATH, get_connection, init_db


CITIES = [
    # Egypt
    ("cairo", "القاهرة", "Cairo", "EG", "مصر", "Egypt", "EGP", 1),
    ("alex", "الإسكندرية", "Alexandria", "EG", "مصر", "Egypt", "EGP", 1),
    ("sharm", "شرم الشيخ", "Sharm El-Sheikh", "EG", "مصر", "Egypt", "EGP", 1),
    ("hurghada", "الغردقة", "Hurghada", "EG", "مصر", "Egypt", "EGP", 1),
    ("dahab", "دهب", "Dahab", "EG", "مصر", "Egypt", "EGP", 1),
    ("luxor", "الأقصر", "Luxor", "EG", "مصر", "Egypt", "EGP", 1),
    ("aswan", "أسوان", "Aswan", "EG", "مصر", "Egypt", "EGP", 0),
    ("assiut", "أسيوط", "Assiut", "EG", "مصر", "Egypt", "EGP", 0),
    ("north_coast", "الساحل الشمالي", "North Coast", "EG", "مصر", "Egypt", "EGP", 1),
    ("elgouna", "الجونة", "El Gouna", "EG", "مصر", "Egypt", "EGP", 1),
    ("sokhna", "العين السخنة", "Ain Sokhna", "EG", "مصر", "Egypt", "EGP", 1),
    ("marsa_alam", "مرسى علم", "Marsa Alam", "EG", "مصر", "Egypt", "EGP", 1),
    ("matrouh", "مرسى مطروح", "Marsa Matrouh", "EG", "مصر", "Egypt", "EGP", 1),
    ("nuweiba", "نويبع", "Nuweiba", "EG", "مصر", "Egypt", "EGP", 0),
    ("taba", "طابا", "Taba", "EG", "مصر", "Egypt", "EGP", 0),
    ("ras_sedr", "رأس سدر", "Ras Sedr", "EG", "مصر", "Egypt", "EGP", 0),
    ("sahl_hasheesh", "سهل حشيش", "Sahl Hasheesh", "EG", "مصر", "Egypt", "EGP", 0),
    ("portsaid", "بورسعيد", "Port Said", "EG", "مصر", "Egypt", "EGP", 1),
    ("suez", "السويس", "Suez", "EG", "مصر", "Egypt", "EGP", 0),
    ("ismailia", "الإسماعيلية", "Ismailia", "EG", "مصر", "Egypt", "EGP", 0),
    ("mansoura", "المنصورة", "Mansoura", "EG", "مصر", "Egypt", "EGP", 1),
    ("minya", "المنيا", "Minya", "EG", "مصر", "Egypt", "EGP", 0),
    ("sohag", "سوهاج", "Sohag", "EG", "مصر", "Egypt", "EGP", 0),
    ("qena", "قنا", "Qena", "EG", "مصر", "Egypt", "EGP", 0),
    ("tanta", "طنطا", "Tanta", "EG", "مصر", "Egypt", "EGP", 1),
    ("zagazig", "الزقازيق", "Zagazig", "EG", "مصر", "Egypt", "EGP", 0),
    ("damanhour", "دمنهور", "Damanhour", "EG", "مصر", "Egypt", "EGP", 0),
    ("banha", "بنها", "Banha", "EG", "مصر", "Egypt", "EGP", 0),
    ("damietta", "دمياط", "Damietta", "EG", "مصر", "Egypt", "EGP", 0),
    ("benisuef", "بني سويف", "Beni Suef", "EG", "مصر", "Egypt", "EGP", 0),
    ("fayoum", "الفيوم", "Fayoum", "EG", "مصر", "Egypt", "EGP", 0),
    # Saudi Arabia
    ("riyadh", "الرياض", "Riyadh", "SA", "السعودية", "Saudi Arabia", "SAR", 1),
    ("jeddah", "جدة", "Jeddah", "SA", "السعودية", "Saudi Arabia", "SAR", 1),
    ("dammam", "الدمام", "Dammam", "SA", "السعودية", "Saudi Arabia", "SAR", 1),
    ("makkah", "مكة المكرمة", "Makkah", "SA", "السعودية", "Saudi Arabia", "SAR", 1),
    ("madinah", "المدينة المنورة", "Madinah", "SA", "السعودية", "Saudi Arabia", "SAR", 1),
    ("abha", "أبها", "Abha", "SA", "السعودية", "Saudi Arabia", "SAR", 0),
    # UAE & Jordan
    ("dubai", "دبي", "Dubai", "AE", "الإمارات", "UAE", "AED", 1),
    ("abudhabi", "أبوظبي", "Abu Dhabi", "AE", "الإمارات", "UAE", "AED", 1),
    ("amman", "عمّان", "Amman", "JO", "الأردن", "Jordan", "JOD", 1),
    ("aqaba", "العقبة", "Aqaba", "JO", "الأردن", "Jordan", "JOD", 0),
]

# (id, name_ar, name_en, mode, country, rating, reviews, color, initials, website_url, cpc_rate_usd, affiliate_pct)
OPERATORS = [
    # Egypt
    ("gobus", "جو باص", "Go Bus", "bus", "EG", 4.4, 3420, "#0066CC", "GB", "https://go-bus.com", 0.06, 6.0),
    ("bluebus", "بلو باص", "Blue Bus", "bus", "EG", 4.6, 1890, "#0EA5E9", "BB", "https://booking.bluebus.com.eg", 0.07, 7.0),
    ("superjet", "سوبر جيت", "Super Jet", "bus", "EG", 4.1, 2750, "#DC2626", "SJ", "https://www.superjet-eg.com", 0.05, 5.0),
    ("webus", "وي باص", "WE Bus", "bus", "EG", 4.5, 980, "#7C3AED", "WB", "https://www.webusegypt.com", 0.07, 8.0),
    ("highjet", "هاي باص / هاي جيت", "High Bus", "bus", "EG", 4.0, 640, "#EA580C", "HB", "https://highbus-eg.com", 0.05, 7.0),
    ("enr", "سكك حديد مصر (تالجو / VIP)", "Egypt National Railways", "train", "EG", 4.3, 4120, "#15803D", "ENR", "https://obs.enr.gov.eg", 0.04, 3.0),
    ("abela", "قطار النوم الفاخر (أبيلا)", "Abela Sleeper Trains", "train", "EG", 4.6, 1250, "#0F766E", "ABL", "https://abelatrains.com", 0.12, 4.0),
    ("egyptair", "مصر للطيران", "EgyptAir", "flight", "EG", 4.2, 5200, "#1E3A8A", "MS", "https://www.egyptair.com", 0.25, 2.5),
    ("aircairo", "إير كايرو", "Air Cairo", "flight", "EG", 4.1, 1450, "#0284C7", "SM", "https://aircairo.com", 0.20, 3.0),
    # Saudi Arabia
    ("saptco", "سابتكو", "SAPTCO", "bus", "SA", 4.3, 4600, "#0F766E", "SP", "https://www.saptco.com.sa", 0.15, 6.0),
    ("northwest", "نورث ويست باص", "Northwest Bus", "bus", "SA", 4.5, 1340, "#2563EB", "NW", "https://nwbus.sa", 0.14, 7.0),
    ("darb", "درب الوطن", "Darb Al Watan", "bus", "SA", 4.4, 890, "#059669", "DW", "https://darbalwatan.com", 0.12, 7.0),
    ("sar", "قطار سار (SAR)", "Saudi Arabia Railways", "train", "SA", 4.8, 6300, "#047857", "SAR", "https://www.sar.com.sa", 0.18, 3.0),
    ("haramain", "قطار الحرمين السريع", "Haramain High Speed", "train", "SA", 4.9, 9800, "#065F46", "HHR", "https://hhr.sa", 0.20, 3.0),
    ("flynas", "طيران ناس", "flynas", "flight", "SA", 4.3, 3900, "#00A88F", "XY", "https://www.flynas.com", 0.35, 2.5),
    ("flyadeal", "طيران أديل", "flyadeal", "flight", "SA", 4.1, 2800, "#6D28D9", "F3", "https://www.flyadeal.com", 0.30, 2.5),
    # UAE & Jordan
    ("rta_intercity", "حافلات بين المدن (RTA)", "RTA Intercity", "bus", "AE", 4.7, 3100, "#B91C1C", "RTA", "https://www.rta.ae", 0.10, 4.0),
    ("jett", "جت للنقل السياحي", "JETT", "bus", "JO", 4.6, 2150, "#1D4ED8", "JT", "https://www.jett.com.jo", 0.10, 6.0),
]

TRIPS = [
    # --- EGYPT: Cairo <-> Sharm El-Sheikh ---
    ("gobus", "cairo", "sharm", "bus", "07:00", "13:30", 390, 385, "EGP",
     "إيليت بلس VIP", "Elite Plus VIP", "ميدان عبد المنعم رياض", "Tahrir Square", "الرويسات - شرم الشيخ", "Al Ruwaysat Station",
     ["wifi", "ac", "usb", "screen", "snack"], 14, 1),
    ("bluebus", "cairo", "sharm", "bus", "08:30", "14:45", 375, 420, "EGP",
     "بيزنس كلاس", "Business Class", "الشيخ زايد - أركان", "Sheikh Zayed", "خليج نعمة", "Naama Bay",
     ["wifi", "ac", "usb", "screen", "recline"], 9, 0),
    ("webus", "cairo", "sharm", "bus", "10:00", "16:30", 390, 340, "EGP",
     "كومفورت", "Comfort", "مدينة نصر - النادي الأهلي", "Nasr City", "شرم الشيخ الرئيسي", "Sharm Main Hub",
     ["ac", "usb", "recline"], 22, 0),
    ("superjet", "cairo", "sharm", "bus", "23:30", "06:00", 390, 310, "EGP",
     "اقتصادي مكيف", "Standard AC", "محطة عدلي منصور", "Adly Mansour Hub", "شرم الشيخ", "Sharm Station",
     ["ac", "recline"], 31, 0),
    ("highjet", "cairo", "sharm", "bus", "14:00", "20:45", 405, 295, "EGP",
     "عادي مكيف", "Classic AC", "رمسيس", "Ramses", "الرويسات - شرم الشيخ", "Al Ruwaysat",
     ["ac"], 18, 0),
    ("aircairo", "cairo", "sharm", "flight", "09:15", "10:15", 60, 2650, "EGP",
     "درجة اقتصادية", "Economy", "مطار القاهرة - مبنى 1", "Cairo Airport T1", "مطار شرم الشيخ الدولي", "Sharm Airport (SSH)",
     ["ac", "baggage"], 11, 0),
    ("egyptair", "cairo", "sharm", "flight", "16:40", "17:40", 60, 3150, "EGP",
     "درجة اقتصادية", "Economy", "مطار القاهرة - مبنى 3", "Cairo Airport T3", "مطار شرم الشيخ الدولي", "Sharm Airport (SSH)",
     ["ac", "snack", "baggage"], 6, 0),

    # Return: Sharm -> Cairo
    ("gobus", "sharm", "cairo", "bus", "09:00", "15:30", 390, 385, "EGP",
     "إيليت بلس VIP", "Elite Plus VIP", "الرويسات - شرم الشيخ", "Al Ruwaysat", "التحرير", "Tahrir Square",
     ["wifi", "ac", "usb", "screen"], 19, 0),
    ("bluebus", "sharm", "cairo", "bus", "15:00", "21:15", 375, 420, "EGP",
     "بيزنس كلاس", "Business Class", "خليج نعمة", "Naama Bay", "مدينة نصر", "Nasr City",
     ["wifi", "ac", "usb", "screen", "recline"], 12, 0),

    # --- EGYPT: Cairo <-> Alexandria ---
    ("enr", "cairo", "alex", "train", "08:00", "10:25", 145, 225, "EGP",
     "قطار تالجو - درجة أولى", "Talgo First Class", "محطة رمسيس (مصر)", "Ramses Station", "محطة سيدي جابر", "Sidi Gaber Station",
     ["wifi", "ac", "usb", "screen", "snack"], 16, 1),
    ("enr", "cairo", "alex", "train", "10:00", "12:35", 155, 145, "EGP",
     "VIP درجة ثانية", "VIP 2nd Class", "محطة رمسيس (مصر)", "Ramses Station", "محطة مصر - الإسكندرية", "Misr Station Alex",
     ["ac", "recline"], 28, 0),
    ("gobus", "cairo", "alex", "bus", "07:30", "10:15", 165, 160, "EGP",
     "ديلوكس بلس", "Deluxe Plus", "ميدان التحرير", "Tahrir Square", "محرم بك", "Moharam Bek",
     ["ac", "usb", "recline"], 21, 0),
    ("bluebus", "cairo", "alex", "bus", "09:00", "11:30", 150, 195, "EGP",
     "فيرست كلاس", "First Class", "المهندسين", "Mohandessin", "سموحة", "Smouha",
     ["wifi", "ac", "usb", "screen"], 8, 0),
    ("superjet", "cairo", "alex", "bus", "12:00", "14:45", 165, 130, "EGP",
     "مكيف", "Standard AC", "ألماظة", "Almaza", "محرم بك", "Moharam Bek",
     ["ac"], 35, 0),
    ("webus", "cairo", "alex", "bus", "17:00", "19:35", 155, 175, "EGP",
     "كومفورت", "Comfort", "التجمع الخامس", "New Cairo", "ميامي", "Miami",
     ["wifi", "ac", "usb"], 15, 0),

    # Return: Alex -> Cairo
    ("enr", "alex", "cairo", "train", "14:00", "16:25", 145, 225, "EGP",
     "قطار تالجو - درجة أولى", "Talgo First Class", "محطة سيدي جابر", "Sidi Gaber", "محطة رمسيس", "Ramses Station",
     ["wifi", "ac", "usb", "screen"], 14, 0),
    ("gobus", "alex", "cairo", "bus", "16:00", "18:45", 165, 160, "EGP",
     "ديلوكس بلس", "Deluxe Plus", "محرم بك", "Moharam Bek", "التحرير", "Tahrir Square",
     ["ac", "usb"], 24, 0),

    # --- EGYPT: Cairo <-> Hurghada ---
    ("gobus", "cairo", "hurghada", "bus", "06:30", "12:15", 345, 360, "EGP",
     "إيليت بلس", "Elite Plus", "التحرير", "Tahrir Square", "السقالة - الغردقة", "Sakkala Station",
     ["wifi", "ac", "usb", "screen", "snack"], 11, 1),
    ("bluebus", "cairo", "hurghada", "bus", "09:00", "14:30", 330, 395, "EGP",
     "بيزنس كلاس", "Business Class", "التجمع الخامس", "New Cairo", "الدهار - الغردقة", "El Dahar",
     ["wifi", "ac", "usb", "screen", "recline"], 7, 0),
    ("superjet", "cairo", "hurghada", "bus", "23:00", "04:45", 345, 290, "EGP",
     "مكيف ليلي", "Night AC", "عدلي منصور", "Adly Mansour", "الغردقة", "Hurghada",
     ["ac", "recline"], 29, 0),
    ("webus", "cairo", "hurghada", "bus", "13:30", "19:15", 345, 330, "EGP",
     "كومفورت", "Comfort", "مدينة نصر", "Nasr City", "الممشى السياحي", "Touristic Promenade",
     ["ac", "usb", "recline"], 17, 0),
    ("aircairo", "cairo", "hurghada", "flight", "11:00", "12:00", 60, 2490, "EGP",
     "درجة اقتصادية", "Economy", "مطار القاهرة - مبنى 1", "Cairo Airport T1", "مطار الغردقة الدولي", "Hurghada Airport (HRG)",
     ["ac", "baggage"], 9, 0),

    # --- EGYPT: Cairo <-> Dahab ---
    ("gobus", "cairo", "dahab", "bus", "22:30", "06:30", 480, 440, "EGP",
     "إيليت بلس", "Elite Plus", "التحرير", "Tahrir Square", "دهب - الممشى", "Dahab Station",
     ["wifi", "ac", "usb", "screen"], 13, 0),
    ("bluebus", "cairo", "dahab", "bus", "23:30", "07:15", 465, 470, "EGP",
     "بيزنس كلاس", "Business Class", "المعادي", "Maadi", "دهب", "Dahab Center",
     ["wifi", "ac", "usb", "recline"], 6, 0),
    ("webus", "cairo", "dahab", "bus", "07:30", "15:30", 480, 390, "EGP",
     "كومفورت", "Comfort", "مدينة نصر", "Nasr City", "دهب", "Dahab",
     ["ac", "usb"], 20, 0),

    # --- EGYPT: Cairo <-> Luxor ---
    ("enr", "cairo", "luxor", "train", "20:00", "05:30", 570, 550, "EGP",
     "قطار تالجو - درجة أولى", "Talgo 1st Class", "محطة بشتيل (صعيد مصر)", "Bashtil Station", "محطة الأقصر", "Luxor Station",
     ["wifi", "ac", "usb", "screen", "snack"], 18, 1),
    ("gobus", "cairo", "luxor", "bus", "21:00", "06:30", 570, 410, "EGP",
     "ديلوكس بلس", "Deluxe Plus", "التحرير", "Tahrir Square", "الأقصر", "Luxor Hub",
     ["ac", "usb", "recline"], 22, 0),
    ("egyptair", "cairo", "luxor", "flight", "07:00", "08:05", 65, 2950, "EGP",
     "درجة اقتصادية", "Economy", "مطار القاهرة - مبنى 3", "Cairo Airport T3", "مطار الأقصر الدولي", "Luxor Airport (LXR)",
     ["ac", "snack", "baggage"], 5, 0),

    # --- SAUDI ARABIA: Riyadh <-> Jeddah ---
    ("saptco", "riyadh", "jeddah", "bus", "08:00", "19:30", 690, 215, "SAR",
     "VIP إكسبريس", "VIP Express", "محطة العزيزية - الرياض", "Al Aziziyah Station", "محطة البلد - جدة", "Al Balad Station",
     ["wifi", "ac", "usb", "screen", "snack"], 16, 1),
    ("northwest", "riyadh", "jeddah", "bus", "10:30", "21:45", 675, 185, "SAR",
     "كومفورت بلس", "Comfort Plus", "شمال الرياض", "North Riyadh Hub", "جدة - طريق الحرمين", "Jeddah Haramain Rd",
     ["wifi", "ac", "usb", "recline"], 21, 0),
    ("darb", "riyadh", "jeddah", "bus", "21:00", "08:30", 690, 165, "SAR",
     "اقتصادي مكيف", "Standard AC", "جنوب الرياض", "South Riyadh", "جدة الرئيسي", "Jeddah Main",
     ["ac", "usb"], 29, 0),
    ("flyadeal", "riyadh", "jeddah", "flight", "09:20", "11:05", 105, 249, "SAR",
     "درجة اقتصادية (فلاي)", "Fly Economy", "مطار الملك خالد - صالة 5", "KKIA Terminal 5", "مطار الملك عبدالعزيز", "KAIA Jeddah",
     ["ac"], 14, 0),
    ("flynas", "riyadh", "jeddah", "flight", "14:15", "16:00", 105, 295, "SAR",
     "اقتصادية بلس", "Economy Value", "مطار الملك خالد - صالة 5", "KKIA Terminal 5", "مطار الملك عبدالعزيز - صالة 1", "KAIA Terminal 1",
     ["ac", "baggage", "snack"], 8, 0),

    # Return: Jeddah -> Riyadh
    ("saptco", "jeddah", "riyadh", "bus", "09:00", "20:30", 690, 215, "SAR",
     "VIP إكسبريس", "VIP Express", "محطة البلد - جدة", "Al Balad", "العزيزية - الرياض", "Al Aziziyah",
     ["wifi", "ac", "usb", "screen"], 18, 0),
    ("flynas", "jeddah", "riyadh", "flight", "18:00", "19:45", 105, 275, "SAR",
     "اقتصادية", "Economy", "مطار الملك عبدالعزيز", "KAIA Jeddah", "مطار الملك خالد", "KKIA Riyadh",
     ["ac", "baggage"], 10, 0),

    # --- SAUDI ARABIA: Riyadh <-> Dammam ---
    ("sar", "riyadh", "dammam", "train", "07:45", "11:25", 220, 130, "SAR",
     "درجة الأعمال", "Business Class", "محطة الرياض (الشرق)", "Riyadh East Station", "محطة الدمام", "Dammam Station",
     ["wifi", "ac", "usb", "snack", "recline"], 12, 1),
    ("sar", "riyadh", "dammam", "train", "13:15", "16:55", 220, 75, "SAR",
     "درجة اقتصادية", "Economy Class", "محطة الرياض (الشرق)", "Riyadh East Station", "محطة الدمام", "Dammam Station",
     ["wifi", "ac", "usb"], 34, 0),
    ("saptco", "riyadh", "dammam", "bus", "09:00", "13:45", 285, 85, "SAR",
     "VIP", "VIP", "العزيزية - الرياض", "Al Aziziyah", "الدمام الرئيسي", "Dammam Main",
     ["wifi", "ac", "usb"], 25, 0),
    ("darb", "riyadh", "dammam", "bus", "16:00", "20:45", 285, 62, "SAR",
     "اقتصادي", "Standard", "شمال الرياض", "North Riyadh", "الدمام", "Dammam",
     ["ac", "usb"], 30, 0),
    ("flyadeal", "riyadh", "dammam", "flight", "11:30", "12:35", 65, 199, "SAR",
     "اقتصادية", "Economy", "مطار الملك خالد", "KKIA", "مطار الملك فهد", "KFIA Dammam",
     ["ac"], 9, 0),

    # --- SAUDI ARABIA: Makkah <-> Madinah ---
    ("haramain", "makkah", "madinah", "train", "08:00", "10:20", 140, 172, "SAR",
     "درجة اقتصادية", "Economy Class", "محطة قطار الحرمين - مكة", "Makkah HHR Station", "محطة قطار الحرمين - المدينة", "Madinah HHR Station",
     ["wifi", "ac", "usb", "screen"], 26, 1),
    ("haramain", "makkah", "madinah", "train", "11:30", "13:50", 140, 315, "SAR",
     "درجة الأعمال", "Business Class", "محطة قطار الحرمين - مكة", "Makkah HHR Station", "محطة قطار الحرمين - المدينة", "Madinah HHR Station",
     ["wifi", "ac", "usb", "screen", "snack", "recline"], 9, 0),
    ("saptco", "makkah", "madinah", "bus", "09:30", "14:45", 315, 78, "SAR",
     "مكيف", "Standard AC", "محطة مكة", "Makkah Station", "محطة المدينة", "Madinah Station",
     ["ac", "usb"], 32, 0),
    ("northwest", "makkah", "madinah", "bus", "15:00", "20:00", 300, 95, "SAR",
     "كومفورت", "Comfort", "مكة - العزيزية", "Makkah Aziziyah", "المدينة المنورة", "Madinah",
     ["wifi", "ac", "usb", "recline"], 18, 0),

    # --- SAUDI ARABIA: Jeddah <-> Makkah ---
    ("haramain", "jeddah", "makkah", "train", "09:00", "09:54", 54, 46, "SAR",
     "درجة اقتصادية", "Economy", "محطة السليمانية - جدة", "Jeddah Sulaymaniyah", "محطة مكة", "Makkah HHR",
     ["wifi", "ac", "usb"], 40, 1),
    ("saptco", "jeddah", "makkah", "bus", "10:00", "11:25", 85, 25, "SAR",
     "مكيف", "Standard AC", "محطة البلد", "Al Balad", "مكة المكرمة", "Makkah",
     ["ac"], 36, 0),

    # --- UAE: Dubai <-> Abu Dhabi ---
    ("rta_intercity", "dubai", "abudhabi", "bus", "08:00", "09:50", 110, 25, "AED",
     "حافلة E101 السريعة", "Express E101", "محطة ابن بطوطة - دبي", "Ibn Battuta Station", "محطة أبوظبي المركزية", "Abu Dhabi Central",
     ["wifi", "ac", "usb"], 30, 1),
    ("rta_intercity", "dubai", "abudhabi", "bus", "10:30", "12:25", 115, 25, "AED",
     "حافلة E100", "Route E100", "الغبيبة - دبي", "Al Ghubaiba", "محطة أبوظبي المركزية", "Abu Dhabi Central",
     ["wifi", "ac", "usb"], 24, 0),

    # --- JORDAN: Amman <-> Aqaba ---
    ("jett", "amman", "aqaba", "bus", "07:00", "11:30", 270, 11, "JOD",
     "سياحي فاخر VIP", "Tourist VIP", "العبدلي - عمّان", "Abdali Station", "العقبة الرئيسي", "Aqaba Station",
     ["wifi", "ac", "usb", "recline"], 19, 1),
    ("jett", "amman", "aqaba", "bus", "14:00", "18:30", 270, 10, "JOD",
     "مكيف", "Standard AC", "الدوار السابع - عمّان", "7th Circle", "العقبة", "Aqaba",
     ["ac", "recline"], 27, 0),
]


def seed_database(force: bool = False) -> None:
    if force and DB_PATH.exists():
        DB_PATH.unlink()
    init_db()
    conn = get_connection()
    try:
        existing = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
        if existing > 0 and not force:
            return

        conn.executemany(
            """
            INSERT OR IGNORE INTO cities
            (id, name_ar, name_en, country_code, country_ar, country_en, currency, is_popular)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            CITIES,
        )

        conn.executemany(
            """
            INSERT OR IGNORE INTO operators
            (id, name_ar, name_en, mode, country_code, rating, reviews_count, logo_color, logo_initials, website_url, cpc_rate_usd, affiliate_pct)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            OPERATORS,
        )

        trip_rows = [
            (
                t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8],
                t[9], t[10], t[11], t[12], t[13], t[14],
                json.dumps(t[15]), t[16], t[17],
            )
            for t in TRIPS
        ]
        conn.executemany(
            """
            INSERT INTO trips (
                operator_id, origin_city_id, dest_city_id, mode,
                departure_time, arrival_time, duration_mins, price, currency,
                seat_class_ar, seat_class_en,
                boarding_point_ar, boarding_point_en,
                dropoff_point_ar, dropoff_point_en,
                amenities_json, seats_available, is_sponsored
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            trip_rows,
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    seed_database(force=True)
    print("Database seeded successfully.")
