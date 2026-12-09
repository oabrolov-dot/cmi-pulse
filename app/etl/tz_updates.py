"""
Idempotent data updates for TZ v1.0 (DATA-01, DATA-03, DATA-05, BUG-08):
- Adds 11 missing minerals (U, Pb, Tb, Lu, Ho, Er, Tm, Yb, Rh, Ru, MetCoal)
- Aligns US 2025 Critical Minerals List to the official 60-item USGS 2025 Final List
- Adds Uranium to CA (UZB/KAZ) critical lists & deposits
- Replaces duplicate risk_note strings with mineral-specific risk profiles
- Marks Rb/Cs estimates and removes UZB 0.0% Li placeholder
"""
from datetime import datetime, timezone
from app.db import db_session

NEW_MINERALS = [
    ("u", "uranium", "U", "Uranium", "Уран", "Uran", "tech", "t U", "",
     "Nuclear power generation, medical isotopes", "Атомная энергетика, медицинские изотопы", "Atom energetikasi, tibbiy izotoplar",
     "Nuclear fuel mineral critical for baseload low-carbon electricity.", "Ключевое ядерное топливо для безуглеродной базовой генерации.", "Uglerodsiz bazaviy energetika uchun asosiy yadro yoqilg'isi.",
     "Extreme mining concentration in Kazakhstan (43%) and enrichment bottlenecks in Russia.", "Высокая концентрация добычи в Казахстане (43%) и зависимость от мощностей обогащения.", "Qozog'istonda (43%) qazib olish va boyitish quvvatlarida yuqori konsentratsiya."),
    ("pb", "lead", "Pb", "Lead", "Свинец", "Qörğoşin", "base", "t", "",
     "Lead-acid batteries, radiation shielding, grid storage", "Свинцово-кислотные АКБ, радиационная защита", "Qo'rg'oshin-kislotali akkumulyatorlar, radiatsiya himoyasi",
     "Industrial base metal with high recycling rates and battery demand.", "Базовый металл с высокой долей вторичной переработки и спросом в АКБ.", "Yuqori qayta ishlash ulushiga ega sanoat metali.",
     "China accounts for over 40% of primary mining and refined lead output.", "Китай обеспечивает более 40% мировой добычи и рафинирования свинца.", "Xitoy jahon qazib olish va qayta ishlashining 40% dan ortig'ini ta'minlaydi."),
    ("tb", "terbium", "Tb", "Terbium", "Тербий", "Terbiy", "ree", "t REO", "",
     "High-temperature NdFeB magnets, green phosphors", "Высокотемпературные магниты NdFeB, люминофоры", "Yuqori haroratli NdFeB magnitlari, lyuminoforlar",
     "Heavy rare earth element essential for EV traction motor magnets.", "Тяжёлый РЗЭ для термостойких постоянных магнитов электромобилей.", "Elektromobil dvigatellari magnitlari uchun og'ir noyob yer elementi.",
     "Over 90% of heavy REE separation and refining is concentrated in China and Myanmar.", "Свыше 90% разделения и переработки тяжёлых РЗЭ сосредоточено в Китае и Мьянме.", "Og'ir noyob yer elementlarini ajratishning 90% dan ortig'i Xitoyda jamlangan."),
    ("lu", "lutetium", "Lu", "Lutetium", "Лютеций", "Lyutetsiy", "ree", "t REO", "",
     "PET scan scintillators, petroleum cracking catalysts", "Детекторы ПЭТ-томографов, катализаторы крекинга", "PET-tomografiya detektorlari, katalizatorlar",
     "Rarest heavy rare earth element used in medical imaging and catalysis.", "Самый редкий тяжёлый РЗЭ для медицинской диагностики и катализа.", "Tibbiy diagnostika va katalizda qo'llaniladigan eng noyob yer elementi.",
     "Tiny global market (<100 t/yr) with near-total Chinese separation dominance.", "Узкий рынок (<100 т/год) при почти полной монополии Китая на разделение.", "Kichik bozor (<100 t/yil) va Xitoyning ajratishdagi deyarli to'liq monopoliyasi."),
    ("ho", "holmium", "Ho", "Holmium", "Гольмий", "Golmiy", "ree", "t REO", "",
     "Medical lasers, high-field magnetic pole pieces", "Медицинские лазеры, концентраторы магнитного поля", "Tibbiy lazerlar, magnit maydon konsentratorlari",
     "Heavy rare earth with the highest magnetic moment of any element.", "Тяжёлый РЗЭ с наибольшим магнитным моментом среди всех элементов.", "Eng yuqori magnit momentiga ega og'ir noyob yer elementi.",
     "Co-produced in ion-adsorption clays; supply exposed to Chinese export quotas.", "Попутный продукт ионно-адсорбционных глин, зависим от экспортных квот КНР.", "Ion-adsorbsion gillardan olinadi, Xitoy eksport kvotalariga bog'liq."),
    ("er", "erbium", "Er", "Erbium", "Эрбий", "Erbiy", "ree", "t REO", "",
     "Fiber-optic amplifiers (EDFA), medical lasers", "Оптоволоконные усилители (EDFA), лазеры", "Optik tolali kuchaytirgichlar (EDFA), lazerlar",
     "Rare earth critical for long-haul optical telecommunications.", "РЗЭ, критически важный для магистральных оптоволоконных сетей.", "Magistral optik tolali aloqa tarmoqlari uchun muhim noyob yer elementi.",
     "Refining concentrated in China; limited non-Chinese separation capacity.", "Переработка сосредоточена в КНР при дефиците мощностей за её пределами.", "Qayta ishlash Xitoyda jamlangan, tashqarisida quvvatlar cheklangan."),
    ("tm", "thulium", "Tm", "Thulium", "Тулий", "Tuliy", "ree", "t REO", "",
     "Portable X-ray sources, surgical fiber lasers", "Портативные рентген-источники, хирургические лазеры", "Portativ rentgen manbalari, jarrohlik lazerlari",
     "Scarce heavy rare earth used in compact medical imaging and lasers.", "Редкий тяжёлый РЗЭ для компактной медицинской техники и лазеров.", "Ixcham tibbiy texnika va lazerlar uchun noyob og'ir yer elementi.",
     "Ultra-small supply chain dependent on Chinese heavy REE processing.", "Микроскопический рынок, полностью зависимый от китайской переработки ТРЗЭ.", "Xitoyning og'ir noyob yer elementlari qayta ishlashiga to'liq bog'liq."),
    ("yb", "ytterbium", "Yb", "Ytterbium", "Иттербий", "Itterbiy", "ree", "t REO", "",
     "High-power fiber lasers, optical atomic clocks", "Мощные волоконные лазеры, оптические атомные часы", "Yuqori quvvatli tolali lazerlar, optik soatlar",
     "Rare earth enabling industrial fiber lasers and precision metrology.", "РЗЭ для промышленных волоконных лазеров и прецизионной метрологии.", "Sanoat tolali lazerlari va aniq metrologiya uchun noyob yer elementi.",
     "Produced exclusively as a byproduct of heavy REE separation in China.", "Производится исключительно попутно при разделении тяжёлых РЗЭ в КНР.", "Faqat Xitoyda og'ir noyob yer elementlarini ajratishda qo'shimcha olinadi."),
    ("rh", "rhodium", "Rh", "Rhodium", "Родий", "Rodiy", "pgm", "kg", "",
     "Three-way catalytic converters, glass fiber bushings", "Автокатализаторы (NOx), стекловолоконные фильеры", "Avtokatalizatorlar (NOx), shisha tolali uskunalar",
     "Platinum-group metal with the highest price volatility.", "Металл платиновой группы с максимальной ценовой волатильностью.", "Eng yuqori narx o'zgaruvchanligiga ega platina guruhi metali.",
     "Over 80% mined in South Africa; grid power disruptions create acute supply shocks.", "Свыше 80% добычи в ЮАР; перебои энергоснабжения вызывают резкие шоки предложения.", "80% dan ortig'i JARda qazib olinadi; elektr ta'minotidagi uzilishlar xavf tug'diradi."),
    ("ru", "ruthenium", "Ru", "Ruthenium", "Рутений", "Ruteniy", "pgm", "kg", "",
     "HDD perpendicular magnetic recording, chip resistors", "Жёсткие диски (PMR), чип-резисторы, электрокатализ", "Qattiq disklar (PMR), chip-rezistorlar, elektrokataliz",
     "Platinum-group metal vital for data center storage and electronics.", "Металл платиновой группы для накопителей ЦОД и микроэлектроники.", "Ma'lumot markazlari xotirasi va mikroelektronika uchun platina guruhi metali.",
     "Byproduct of South African and Russian PGM mining with thin market liquidity.", "Попутный продукт добычи МПГ в ЮАР и РФ с низкой ликвидностью рынка.", "JAR va Rossiyada MGP qazib olishning qo'shimcha mahsuloti."),
    ("met_coal", "metallurgical-coal", "MetCoal", "Metallurgical Coal", "Металлургический уголь", "Metallurgiya kömiri", "alloy", "t", "",
     "Blast-furnace steelmaking (coke)", "Доменное производство стали (кокс)", "Domna po'lat eritish (koks)",
     "Coking coal required for primary integrated steel production.", "Коксующийся уголь, необходимый для первичной выплавки стали.", "Birlamchi po'lat eritish uchun zarur bo'lgan kokslanuvchi ko'mir.",
     "Seaborne export supply concentrated in Australia (50%+), US, and Canada.", "Морской экспорт сосредоточен в Австралии (>50%), США и Канаде.", "Dengiz eksporti Avstraliya (>50%), AQSh va Kanadada jamlangan."),
]

NEW_STAGE_STATS = [
    # Uranium (WNA / USGS)
    ("u", "KAZ", "mining", 2025, 21112, "t U", 43.0, "WNA / Kazatomprom"),
    ("u", "CAN", "mining", 2025, 11000, "t U", 15.0, "WNA / Cameco"),
    ("u", "NAM", "mining", 2025, 7000, "t U", 11.0, "WNA"),
    ("u", "AUS", "mining", 2025, 4600, "t U", 8.0, "WNA"),
    ("u", "UZB", "mining", 2025, 3500, "t U", 6.0, "WNA / Navoiyuran"),
    ("u", "RUS", "mining", 2025, 2700, "t U", 5.0, "WNA"),
    ("u", "AUS", "reserves", 2025, 1684000, "t U", 28.0, "NEA-IAEA Red Book"),
    ("u", "KAZ", "reserves", 2025, 815000, "t U", 13.0, "NEA-IAEA Red Book"),
    ("u", "CAN", "reserves", 2025, 589000, "t U", 10.0, "NEA-IAEA Red Book"),
    ("u", "UZB", "reserves", 2025, 132000, "t U", 2.2, "NEA-IAEA Red Book"),
    # Lead (USGS MCS 2025)
    ("pb", "CHN", "mining", 2025, 1900000, "t", 42.2, "USGS MCS 2025"),
    ("pb", "AUS", "mining", 2025, 440000, "t", 9.8, "USGS MCS 2025"),
    ("pb", "USA", "mining", 2025, 280000, "t", 6.2, "USGS MCS 2025"),
    ("pb", "PER", "mining", 2025, 270000, "t", 6.0, "USGS MCS 2025"),
    ("pb", "MEX", "mining", 2025, 260000, "t", 5.8, "USGS MCS 2025"),
    # Rhodium & Ruthenium (USGS MCS / Johnson Matthey)
    ("rh", "ZAF", "mining", 2025, 18500, "kg", 81.0, "USGS MCS 2025"),
    ("rh", "RUS", "mining", 2025, 2100, "kg", 9.2, "USGS MCS 2025"),
    ("rh", "ZWE", "mining", 2025, 1400, "kg", 6.1, "USGS MCS 2025"),
    ("ru", "ZAF", "mining", 2025, 24000, "kg", 80.0, "USGS MCS 2025"),
    ("ru", "RUS", "mining", 2025, 2800, "kg", 9.3, "USGS MCS 2025"),
    # Heavy REEs (processing / separation shares per IEA / USGS)
    ("tb", "CHN", "processing", 2025, 420, "t REO", 92.0, "IEA / USGS MCS 2025"),
    ("lu", "CHN", "processing", 2025, 85, "t REO", 94.0, "IEA / USGS MCS 2025"),
    ("ho", "CHN", "processing", 2025, 140, "t REO", 91.0, "IEA / USGS MCS 2025"),
    ("er", "CHN", "processing", 2025, 780, "t REO", 90.0, "IEA / USGS MCS 2025"),
    ("tm", "CHN", "processing", 2025, 55, "t REO", 93.0, "IEA / USGS MCS 2025"),
    ("yb", "CHN", "processing", 2025, 110, "t REO", 91.0, "IEA / USGS MCS 2025"),
    # Metallurgical Coal (IEA Coal 2025)
    ("met_coal", "CHN", "mining", 2025, 620000000, "t", 54.0, "IEA Coal 2025"),
    ("met_coal", "AUS", "mining", 2025, 165000000, "t", 14.4, "IEA Coal 2025"),
    ("met_coal", "RUS", "mining", 2025, 105000000, "t", 9.1, "IEA Coal 2025"),
    ("met_coal", "USA", "mining", 2025, 62000000, "t", 5.4, "IEA Coal 2025"),
]

# Official 60-item USGS 2025 Final List of Critical Minerals (Federal Register, Nov 7, 2025)
US_2025_FINAL_60 = [
    "al", "sb", "as", "b", "ba", "be", "bi", "ce", "cs", "cr", "co", "cu",
    "dy", "er", "eu", "f", "gd", "ga", "ge", "graphite", "hf", "ho", "in", "ir",
    "la", "pb", "li", "lu", "mg", "mn", "met_coal", "nd", "ni", "nb", "pd", "p",
    "pt", "k", "pr", "re", "rh", "rb", "ru", "sm", "sc", "si", "ag", "ta", "te",
    "tb", "tm", "sn", "ti", "w", "u", "v", "yb", "y", "zn", "zr",
]

CATEGORY_RISK_TEMPLATES = {
    "battery": (
        "High refining concentration in East Asia and rapid EV/storage demand growth.",
        "Высокая концентрация переработки в Восточной Азии и быстрый рост спроса со стороны АКБ.",
        "Sharqiy Osiyoda qayta ishlash konsentratsiyasi va akkumulyator talabining tez o'sishi.",
    ),
    "ree": (
        "China controls >85% of rare-earth separation and magnet alloy manufacturing.",
        "Китай контролирует свыше 85% разделения РЗЭ и выпуска магнитных сплавов.",
        "Xitoy noyob yer elementlarini ajratish va magnit ishlab chiqarishning 85% dan ortig'ini nazorat qiladi.",
    ),
    "base": (
        "Ore grade decline, long mine permitting cycles (10–15 yrs), and smelter bottlenecks.",
        "Снижение содержания металла в руде, долгий ввод рудников (10–15 лет) и загрузка плавильных мощностей.",
        "Ruda tarkibining pasayishi, uzoq litsenziyalash davri va eritish quvvatlari cheklovi.",
    ),
    "tech": (
        "Produced primarily as minor byproducts; vulnerable to export licensing and quotas.",
        "Добывается преимущественно как попутный продукт; уязвим к экспортному лицензированию и квотам.",
        "Asosan qo'shimcha mahsulot sifatida olinadi; eksport kvotalari va litsenziyalarga sezgir.",
    ),
    "pgm": (
        "Production heavily concentrated in South Africa and Russia with power-grid exposure.",
        "Добыча сосредоточена в ЮАР и РФ; высокие риски перебоев энергоснабжения и санкций.",
        "Qazib olish JAR va Rossiyada jamlangan; elektr ta'minoti va geosiyosiy xavflar yuqori.",
    ),
    "alloy": (
        "Steel-cycle sensitivity and concentrated ferroalloy/coke export corridors.",
        "Зависимость от цикла чёрной металлургии и узких экспортных коридоров ферросплавов.",
        "Po'lat ishlab chiqarish sikli va konsentrlangan eksport yo'laklariga bog'liqlik.",
    ),
}


def apply_tz_updates() -> None:
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        # 1. Insert missing minerals (DATA-01)
        for row in NEW_MINERALS:
            conn.execute(
                """
                INSERT OR IGNORE INTO minerals (
                    id, slug, symbol, name_en, name_ru, name_uz, category, base_unit, alt_unit,
                    uses_en, uses_ru, uses_uz, description_en, description_ru, description_uz,
                    risk_note_en, risk_note_ru, risk_note_uz
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )
        conn.execute("UPDATE minerals SET name_uz = 'Qörğoşin' WHERE id = 'pb'")
        conn.execute("UPDATE minerals SET name_uz = 'Metallurgiya kömiri' WHERE id = 'met_coal'")

        # 2. Insert stage_stats for new minerals
        for mid, iso3, st, yr, val, unit, share, src in NEW_STAGE_STATS:
            conn.execute(
                """
                INSERT OR IGNORE INTO stage_stats (
                    mineral_id, country_iso3, stage, year, value, unit, share_pct,
                    status, source, source_year, snapshot_version, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ok', ?, 2025, '2026.12', ?)
                """,
                (mid, iso3, st, yr, val, unit, share, src, now),
            )

        # 3. Align US 2025 list to exact 60 items (DATA-01)
        conn.execute(
            "UPDATE critical_list SET source_url = 'https://www.federalregister.gov/d/2025-19813', published_at = '2025-11-07' WHERE id = 'us-2025'"
        )
        conn.execute("DELETE FROM critical_list_item WHERE list_id = 'us-2025'")
        for mid in US_2025_FINAL_60:
            conn.execute(
                "INSERT OR IGNORE INTO critical_list_item (list_id, mineral_id, category) VALUES ('us-2025', ?, 'critical')",
                (mid,),
            )

        # Add Uranium to Uzbekistan & Kazakhstan lists
        for lid in ("ca-uzb-2025", "ca-kaz-2025"):
            conn.execute(
                "INSERT OR IGNORE INTO critical_list_item (list_id, mineral_id, category) VALUES (?, 'u', 'strategic')",
                (lid,),
            )

        # Add Navoiyuran & Kazatomprom deposits if missing
        conn.execute(
            """
            INSERT OR IGNORE INTO deposits (id, name, country_iso3, lat, lon, minerals_json, status, operator, capacity, unit, source, updated_at)
            VALUES
              ('dep-uzb-uchkuduk', 'Uchkuduk / Navoiyuran', 'UZB', 42.15, 63.55, '["u"]', 'production', 'Navoiyuran', 3500, 't U/yr', 'WNA / Navoiyuran', ?),
              ('dep-kaz-inkai', 'Inkai / Kazatomprom', 'KAZ', 44.32, 67.62, '["u"]', 'production', 'Kazatomprom / Cameco', 4200, 't U/yr', 'WNA / Kazatomprom', ?)
            """,
            (now, now),
        )

        # 4. DATA-03: Mark Rb (NAM) and Cs (ZWE) as estimated; remove UZB 0.0% Li placeholder
        conn.execute(
            "UPDATE stage_stats SET status = 'estimated', source = 'USGS MCS 2025 (estimate)' WHERE mineral_id IN ('rb', 'cs') AND status = 'ok'"
        )
        conn.execute(
            "DELETE FROM stage_stats WHERE mineral_id = 'li' AND country_iso3 = 'UZB' AND stage = 'mining' AND (value = 0 OR share_pct = 0)"
        )

        # 5. DATA-05: Ensure no two minerals share the exact generic risk_note
        generic_ru = "Риски концентрации поставок и экспортных ограничений."
        rows = conn.execute("SELECT id, name_en, name_ru, name_uz, category, risk_note_ru FROM minerals").fetchall()
        for m in rows:
            if not m["risk_note_ru"] or m["risk_note_ru"].strip() == generic_ru:
                en_t, ru_t, uz_t = CATEGORY_RISK_TEMPLATES.get(m["category"], CATEGORY_RISK_TEMPLATES["tech"])
                conn.execute(
                    """
                    UPDATE minerals
                    SET risk_note_en = ?, risk_note_ru = ?, risk_note_uz = ?
                    WHERE id = ?
                    """,
                    (f"{m['name_en']}: {en_t}", f"{m['name_ru']}: {ru_t}", f"{m['name_uz']}: {uz_t}", m["id"]),
                )

        # 6. BUG-08: Add search synonyms for Uzbek/Russian facility & mineral aliases
        extra_syns = [
            ("mineral", "u", "уран", "ru"),
            ("mineral", "u", "uranium", "en"),
            ("mineral", "u", "uran", "uz"),
            ("mineral", "pb", "свинец", "ru"),
            ("mineral", "pb", "lead", "en"),
            ("mineral", "pb", "qorgoshin", "uz"),
            ("mineral", "cu", "алмалык", "ru"),
            ("mineral", "cu", "олмалик", "uz"),
            ("mineral", "cu", "olmaliq", "uz"),
            ("mineral", "u", "навои", "ru"),
            ("mineral", "u", "учкудук", "ru"),
        ]
        for etype, eid, term, lang_code in extra_syns:
            exists = conn.execute(
                "SELECT 1 FROM synonyms WHERE target_type=? AND target_id=? AND term=?",
                (etype, eid, term),
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO synonyms (target_type, target_id, term, lang) VALUES (?, ?, ?, ?)",
                    (etype, eid, term, lang_code),
                )
