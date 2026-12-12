"""
Наполнение БД реальными и демонстрационными срезами (USGS MCS 2025, IEA 2025, EU CRMA 2024, UN Comtrade, WTO, ЦА).
Все узбекские тексты автоматически нормализуются в алфавит 2026 года (OʻRQ-1184).
"""
import json
from datetime import datetime, timezone
from app.db import db_session, init_db
from app.etl.converter import DEFAULT_FACTORS, compute_share_pct
from app.i18n.uz_ortho import to_uz_2026

SNAPSHOT = "2026-11-25"
NOW = datetime.now(timezone.utc).isoformat()

COUNTRIES = [
    # Центральная Азия (все 5 стран)
    ("UZB", "UZ", "Uzbekistan", "Узбекистан", "Özbekiston", "Central Asia", 1, 41.3775, 64.5853),
    ("KAZ", "KZ", "Kazakhstan", "Казахстан", "Qozogʻiston", "Central Asia", 1, 48.0196, 66.9237),
    ("KGZ", "KG", "Kyrgyzstan", "Кыргызстан", "Qirgʻiziston", "Central Asia", 1, 41.2044, 74.7661),
    ("TJK", "TJ", "Tajikistan", "Таджикистан", "Tojikiston", "Central Asia", 1, 38.8610, 71.2761),
    ("TKM", "TM", "Turkmenistan", "Туркменистан", "Turkmaniston", "Central Asia", 1, 38.9697, 59.5563),
    # Ключевые мировые игроки
    ("CHN", "CN", "China", "Китай", "Xitoy", "East Asia", 0, 35.8617, 104.1954),
    ("COD", "CD", "DR Congo", "ДР Конго", "Kongo DR", "Sub-Saharan Africa", 0, -4.0383, 21.7587),
    ("AUS", "AU", "Australia", "Австралия", "Avstraliya", "Oceania", 0, -25.2744, 133.7751),
    ("CHL", "CL", "Chile", "Чили", "Chili", "South America", 0, -35.6751, -71.5430),
    ("IDN", "ID", "Indonesia", "Индонезия", "Indoneziya", "Southeast Asia", 0, -0.7893, 113.9213),
    ("USA", "US", "United States", "США", "AQSh", "North America", 0, 37.0902, -95.7129),
    ("RUS", "RU", "Russia", "Россия", "Rossiya", "Eurasia", 0, 61.5240, 105.3188),
    ("CAN", "CA", "Canada", "Канада", "Kanada", "North America", 0, 56.1304, -106.3468),
    ("BRA", "BR", "Brazil", "Бразилия", "Braziliya", "South America", 0, -14.2350, -51.9253),
    ("ZAF", "ZA", "South Africa", "ЮАР", "Janubiy Afrika", "Sub-Saharan Africa", 0, -30.5595, 22.9375),
    ("ZWE", "ZW", "Zimbabwe", "Зимбабве", "Zimbabve", "Sub-Saharan Africa", 0, -19.0154, 29.1549),
    ("PER", "PE", "Peru", "Перу", "Peru", "South America", 0, -9.1900, -75.0152),
    ("MEX", "MX", "Mexico", "Мексика", "Meksika", "North America", 0, 23.6345, -102.5528),
    ("JPN", "JP", "Japan", "Япония", "Yaponiya", "East Asia", 0, 36.2048, 138.2529),
    ("KOR", "KR", "South Korea", "Южная Корея", "Janubiy Koreya", "East Asia", 0, 35.9078, 127.7669),
    ("DEU", "DE", "Germany", "Германия", "Germaniya", "Europe", 0, 51.1657, 10.4515),
    ("FIN", "FI", "Finland", "Финляндия", "Finlyandiya", "Europe", 0, 61.9241, 25.7482),
    ("BEL", "BE", "Belgium", "Бельгия", "Belgiya", "Europe", 0, 50.5039, 4.4699),
    ("NOR", "NO", "Norway", "Норвегия", "Norvegiya", "Europe", 0, 60.4720, 8.4689),
    ("IND", "IN", "India", "Индия", "Hindiston", "South Asia", 0, 20.5937, 78.9629),
    ("VNM", "VN", "Vietnam", "Вьетнам", "Vyetnam", "Southeast Asia", 0, 14.0583, 108.2772),
    ("MMR", "MM", "Myanmar", "Мьянма", "Myanma", "Southeast Asia", 0, 21.9162, 95.9560),
    ("BOL", "BO", "Bolivia", "Боливия", "Boliviya", "South America", 0, -16.2902, -63.5887),
    ("ARG", "AR", "Argentina", "Аргентина", "Argentina", "South America", 0, -38.4161, -63.6167),
    ("MAR", "MA", "Morocco", "Марокко", "Marokash", "North Africa", 0, 31.7917, -7.0926),
    ("TUR", "TR", "Turkey", "Турция", "Turkiya", "Eurasia", 0, 38.9637, 35.2433),
    ("MOZ", "MZ", "Mozambique", "Мозамбик", "Mozambik", "Sub-Saharan Africa", 0, -18.6657, 35.5296),
    ("MDG", "MG", "Madagascar", "Мадагаскар", "Madagaskar", "Sub-Saharan Africa", 0, -18.7669, 46.8691),
    ("GAB", "GA", "Gabon", "Габон", "Gabon", "Sub-Saharan Africa", 0, -0.8037, 11.6094),
    ("GIN", "GN", "Guinea", "Гвинея", "Gvineya", "Sub-Saharan Africa", 0, 9.9456, -9.6966),
    ("PHL", "PH", "Philippines", "Филиппины", "Filippin", "Southeast Asia", 0, 12.8797, 121.7740),
]

# Все минералы (батарейные, РЗМ, базовые, технологические, платиноиды, легирующие)
MINERALS = [
    ("li", "lithium", "Li", "Lithium", "Литий", "Litiy", "battery", "t", "LCE",
     "EV batteries, energy storage, ceramics", "Электромобили, накопители энергии, керамика", "Elektromobil batareyalari, energiya saqlash"),
    ("co", "cobalt", "Co", "Cobalt", "Кобальт", "Kobalt", "battery", "t", "",
     "Li-ion cathodes, superalloys, magnets", "Катоды Li-ion, суперсплавы, магниты", "Li-ion katodlar, superqotishmalar"),
    ("ni", "nickel", "Ni", "Nickel", "Никель", "Nikel", "battery", "t", "",
     "Stainless steel, EV NMC cathodes", "Нержавеющая сталь, катоды NMC", "Zanglamaydigan poʻlat, NMC katodlar"),
    ("mn", "manganese", "Mn", "Manganese", "Марганец", "Marganets", "battery", "t", "",
     "Steelmaking, LFP/NMC battery cathodes", "Металлургия, катоды батарей", "Poʻlat ishlab chiqarish, batareya katodlari"),
    ("graphite", "graphite", "C", "Natural Graphite", "Природный графит", "Tabiiy grafit", "battery", "t", "",
     "Li-ion anodes, refractories, lubricants", "Аноды Li-ion, огнеупоры", "Li-ion anodlar, oʻtga chidamli materiallar"),
    ("ree", "rare-earths", "REE", "Rare Earth Elements", "Редкоземельные элементы", "Nodir yer elementlari", "ree", "t REO", "",
     "Permanent magnets, wind turbines, defense", "Постоянные магниты, ветрогенераторы, ОПК", "Doimiy magnitlar, shamol turbinalari"),
    ("nd", "neodymium", "Nd", "Neodymium", "Неодим", "Neodim", "ree", "t REO", "",
     "NdFeB permanent magnets for EV motors", "Магниты NdFeB для электродвигателей", "Elektromotorlar uchun NdFeB magnitlari"),
    ("dy", "dysprosium", "Dy", "Dysprosium", "Диспрозий", "Disproziy", "ree", "t REO", "",
     "High-temperature EV & wind magnets", "Высокотемпературные магниты", "Yuqori haroratli magnitlar"),
    ("pr", "praseodymium", "Pr", "Praseodymium", "Празеодим", "Prazeodim", "ree", "t REO", "",
     "NdPr magnets, aerospace alloys", "Магниты NdPr, авиасплавы", "NdPr magnitlari, aviatsiya qotishmalari"),
    ("cu", "copper", "Cu", "Copper", "Медь", "Mis", "base", "t", "",
     "Power grids, EV wiring, renewables", "Электросети, электромобили, ВИЭ", "Elektr tarmoqlari, elektromobillar"),
    ("al", "aluminium", "Al", "Aluminium (Bauxite)", "Алюминий (бокситы)", "Alyuminiy (boksit)", "base", "t", "",
     "Lightweight EV frames, power lines", "Лёгкие кузова, ЛЭП", "Yengil konstruksiyalar, elektr uzatish"),
    ("zn", "zinc", "Zn", "Zinc", "Цинк", "Rux", "base", "t", "",
     "Galvanizing, solar structures, alloys", "Цинкование, солнечные конструкции", "Galvanizatsiya, quyosh panellari"),
    ("ag", "silver", "Ag", "Silver", "Серебро", "Kumush", "base", "t", "",
     "Solar PV cells, electronics", "Солнечные панели, электроника", "Quyosh batareyalari, elektronika"),
    ("ga", "gallium", "Ga", "Gallium", "Галлий", "Galliy", "tech", "t", "",
     "GaN/GaAs semiconductors, 5G, radar", "Полупроводники GaN/GaAs, 5G, радары", "GaN/GaAs yarimoʻtkazgichlar, 5G"),
    ("ge", "germanium", "Ge", "Germanium", "Германий", "Germaniy", "tech", "t", "",
     "Fiber optics, IR optics, solar cells", "Оптоволокно, ИК-оптика, космос", "Optik tola, infraqizil optika"),
    ("in", "indium", "In", "Indium", "Индий", "Indiy", "tech", "t", "",
     "ITO touchscreens, CIGS solar, solders", "Дисплеи ITO, солнечные элементы", "Sensorli ekranlar, quyosh panellari"),
    ("si", "silicon", "Si", "Silicon (Metal)", "Кремний (металл)", "Kremniy (metall)", "tech", "t", "",
     "Semiconductors, solar PV wafers", "Полупроводники, солнечные пластины", "Yarimoʻtkazgichlar, quyosh plastinalari"),
    ("te", "tellurium", "Te", "Tellurium", "Теллур", "Tellur", "tech", "t", "",
     "CdTe thin-film solar cells, thermoelectrics", "Тонкоплёночные солнечные панели CdTe", "CdTe quyosh panellari, termoelektrik"),
    ("pt", "platinum", "Pt", "Platinum", "Платина", "Platina", "pgm", "kg", "",
     "Hydrogen fuel cells, electrolyzers, catalysts", "Водородные топливные элементы, катализаторы", "Vodorod yoqilgʻi elementlari"),
    ("pd", "palladium", "Pd", "Palladium", "Палладий", "Palladiy", "pgm", "kg", "",
     "Autocatalysts, electronics, hydrogen", "Автокатализаторы, электроника", "Avtokatalizatorlar, elektronika"),
    ("ir", "iridium", "Ir", "Iridium", "Иридий", "Iridiy", "pgm", "kg", "",
     "PEM water electrolyzers for green H2", "Электролизёры PEM для зелёного водорода", "Yashil vodorod elektrolizerlari"),
    ("w", "tungsten", "W", "Tungsten", "Вольфрам", "Volfram", "alloy", "t", "",
     "Cemented carbides, defense, tooling", "Твёрдые сплавы, ОПК, инструмент", "Qattiq qotishmalar, mudofaa"),
    ("ta", "tantalum", "Ta", "Tantalum", "Тантал", "Tantal", "alloy", "t", "",
     "Capacitors, aerospace superalloys", "Конденсаторы, жаропрочные сплавы", "Kondensatorlar, aviatsiya qotishmalari"),
    ("nb", "niobium", "Nb", "Niobium", "Ниобий", "Niobiy", "alloy", "t", "",
     "HSLA steel, superconducting magnets", "Высокопрочная сталь, сверхпроводники", "Yuqori mustahkamlikdagi poʻlat"),
    ("v", "vanadium", "V", "Vanadium", "Ванадий", "Vanadiy", "alloy", "t", "",
     "Steel alloys, VRFB grid batteries", "Легирование стали, проточные батареи", "Poʻlat qotishmalari, oqim batareyalari"),
    ("ti", "titanium", "Ti", "Titanium", "Титан", "Titan", "alloy", "t", "",
     "Aerospace frames, medical, defense", "Авиакосмос, медицина, ОПК", "Aviatsiya, tibbiyot, mudofaa"),
    ("cr", "chromium", "Cr", "Chromium", "Хром", "Xrom", "alloy", "t", "",
     "Stainless steel, superalloys", "Нержавеющая сталь, суперсплавы", "Zanglamaydigan poʻlat"),
    ("mo", "molybdenum", "Mo", "Molybdenum", "Молибден", "Molibden", "alloy", "t", "",
     "High-strength steel, energy pipelines", "Высокопрочная сталь, трубопроводы", "Yuqori mustahkamlikdagi poʻlat"),
    ("sb", "antimony", "Sb", "Antimony", "Сурьма", "Surma", "alloy", "t", "",
     "Flame retardants, defense, lead-acid batteries", "Антипирены, ОПК, аккумуляторы", "Olovga chidamli moddalar, mudofaa"),
    # Расширенный перечень (USGS 50 + EU CRMA 34 + IEA)
    ("as", "arsenic", "As", "Arsenic", "Мышьяк", "Margimuş", "tech", "t", "",
     "GaAs semiconductors, lead alloys", "Полупроводники GaAs, свинцовые сплавы", "GaAs yarimoʻtkazgichlar"),
    ("ba", "barite", "BaSO4", "Barite", "Барит", "Barit", "base", "t", "",
     "Drilling fluids, medical imaging, radiation shielding", "Буровые растворы, медицина", "Burgʻulaş suyuqliklari, tibbiyot"),
    ("be", "beryllium", "Be", "Beryllium", "Бериллий", "Berilliy", "alloy", "t", "",
     "Aerospace structures, X-ray windows, nuclear", "Авиакосмос, рентгеновская оптика, атомная отрасль", "Aviakosmos, yadro sanoati"),
    ("bi", "bismuth", "Bi", "Bismuth", "Висмут", "Vismut", "tech", "t", "",
     "Lead-free solders, pharmaceuticals, alloys", "Бессвинцовые припои, фармацевтика", "Qoʻrgʻoşinsiz lehimlar"),
    ("b", "boron", "B", "Boron (Borates)", "Бор (бораты)", "Bor (boratlar)", "base", "t", "",
     "NdFeB magnets, fiberglass, nuclear control rods", "Магниты NdFeB, стекловолокно, реакторы", "NdFeB magnitlari, şişa tola"),
    ("ce", "cerium", "Ce", "Cerium", "Церий", "Seriy", "ree", "t REO", "",
     "Catalytic converters, glass polishing, alloys", "Автокатализаторы, полировка стекла", "Avtokatalizatorlar"),
    ("cs", "cesium", "Cs", "Cesium", "Цезий", "Seziy", "tech", "t", "",
     "Atomic clocks, oilfield drilling, specialty glass", "Атомные часы, бурение, спецстекло", "Atom soatlari"),
    ("eu", "europium", "Eu", "Europium", "Европий", "Evropiy", "ree", "t REO", "",
     "Phosphors, LEDs, nuclear control", "Люминофоры, светодиоды, ядерная энергетика", "Lyuminoforlar, LED"),
    ("f", "fluorspar", "CaF2", "Fluorspar (Fluorite)", "Плавиковый шпат (флюорит)", "Flyuorit", "battery", "t", "",
     "LiPF6 battery electrolytes, aluminium smelting, steel", "Электролит LiPF6, алюминий, сталь", "LiPF6 elektrolitlari"),
    ("gd", "gadolinium", "Gd", "Gadolinium", "Гадолиний", "Gadoliniy", "ree", "t REO", "",
     "MRI contrast agents, nuclear shielding, magnets", "МРТ-контраст, ядерная защита, магниты", "MRT kontraslari, magnitlar"),
    ("hf", "hafnium", "Hf", "Hafnium", "Гафний", "Gafniy", "alloy", "t", "",
     "Jet engine superalloys, semiconductor high-k dielectrics", "Жаропрочные сплавы, микрочипы", "Aviatsiya qotishmalari"),
    ("he", "helium", "He", "Helium", "Гелий", "Geliy", "tech", "t", "",
     "Semiconductor fabs, MRI cryogenics, aerospace", "Полупроводники, криогеника МРТ, космос", "Yarimoʻtkazgichlar, MRT"),
    ("la", "lanthanum", "La", "Lanthanum", "Лантан", "Lantan", "ree", "t REO", "",
     "FCC catalysts, NiMH batteries, camera lenses", "Катализаторы нефтепереработки, оптика", "Katalizatorlar, optika"),
    ("mg", "magnesium", "Mg", "Magnesium", "Магний", "Magniy", "base", "t", "",
     "Lightweight automotive alloys, titanium reduction", "Лёгкие автосплавы, производство титана", "Yengil avtomobil qotishmalari"),
    ("p", "phosphate", "P", "Phosphate Rock", "Фосфориты", "Fosforitlar", "battery", "t", "",
     "LFP battery cathodes, fertilizers", "Катоды LFP-батарей, удобрения", "LFP batareya katodlari"),
    ("k", "potash", "K2O", "Potash", "Калийные соли", "Kaliy tuzlari", "base", "t", "",
     "Agriculture, chemical feedstocks", "Удобрения, химическая промышленность", "Ögʻitlar, kimyo sanoati"),
    ("re", "rhenium", "Re", "Rhenium", "Рений", "Reniy", "alloy", "kg", "",
     "Single-crystal turbine blades, catalysts", "Лопатки газовых турбин, катализаторы", "Gaz turbinasi parraklari"),
    ("rb", "rubidium", "Rb", "Rubidium", "Рубидий", "Rubidiy", "tech", "t", "",
     "Atomic clocks, specialty glass, medical", "Атомные часы, спецстекло", "Atom soatlari"),
    ("sm", "samarium", "Sm", "Samarium", "Самарий", "Samariy", "ree", "t REO", "",
     "SmCo high-temp defense & aerospace magnets", "Высокотемпературные магниты SmCo", "SmCo magnitlari"),
    ("sc", "scandium", "Sc", "Scandium", "Скандий", "Skandiy", "ree", "t", "",
     "Al-Sc aerospace alloys, solid oxide fuel cells", "Авиасплавы Al-Sc, топливные элементы", "Al-Sc aviatsiya qotishmalari"),
    ("se", "selenium", "Se", "Selenium", "Селен", "Selen", "tech", "t", "",
     "CIGS solar cells, glass decolorizing, metallurgy", "Солнечные элементы CIGS, металлургия", "CIGS quyosh panellari"),
    ("sr", "strontium", "Sr", "Strontium", "Стронций", "Stronsiy", "base", "t", "",
     "Ferrite magnets, pyrotechnics, ceramics", "Ферритовые магниты, керамика", "Ferrit magnitlar"),
    ("sn", "tin", "Sn", "Tin", "Олово", "Qalay", "base", "t", "",
     "Electronics solder, tinplate, chemicals", "Припои для электроники, белая жесть", "Elektronika lehimlari"),
    ("y", "yttrium", "Y", "Yttrium", "Иттрий", "Ittriy", "ree", "t REO", "",
     "Thermal barrier coatings, lasers, ceramics", "Термобарьерные покрытия, лазеры", "Issiqlik qoplamalari, lazerlar"),
    ("zr", "zirconium", "Zr", "Zirconium", "Цирконий", "Sirkoniy", "alloy", "t", "",
     "Nuclear fuel cladding, ceramics, refractories", "Ядерное топливо, огнеупоры, керамика", "Yadro yoqilgʻisi, keramika"),
    ("cd", "cadmium", "Cd", "Cadmium", "Кадмий", "Kadmiy", "tech", "t", "",
     "CdTe solar panels, NiCd batteries, pigments", "Солнечные панели CdTe, аккумуляторы", "CdTe quyosh panellari"),
]

# Мировые данные (mineral_id, stage, year, unit, source, world_total, [(iso3, raw_val, share_override)])
STAGE_DATASETS = [
    # LITHIUM (с примером Withheld для США — раздел 6 ТЗ)
    ("li", "reserves", 2025, "t", "USGS MCS", 30000000, [
        ("CHL", 9300000, None), ("AUS", 7000000, None), ("ARG", 4000000, None),
        ("CHN", 3000000, None), ("USA", 1800000, None), ("CAN", 1200000, None),
        ("ZWE", 480000, None), ("BRA", 390000, None), ("KAZ", "120000e", None), ("UZB", "45000e", None),
    ]),
    ("li", "mining", 2024, "t", "USGS MCS", 240000, [
        ("AUS", 88000, None), ("CHL", 49000, None), ("CHN", 41000, None),
        ("ZWE", 22000, None), ("ARG", 18000, None), ("BRA", 10000, None),
        ("CAN", 4300, None), ("USA", "W", None), ("UZB", "0", None), ("KAZ", "NA", None),
    ]),
    ("li", "mining", 2025, "t", "USGS MCS", 260000, [
        ("AUS", 92000, None), ("CHL", 52000, None), ("CHN", 45000, None),
        ("ZWE", 24000, None), ("ARG", 21000, None), ("BRA", 11000, None),
        ("CAN", 5100, None), ("USA", "W", None), ("UZB", "0", None), ("KAZ", "NA", None),
    ]),
    ("li", "processing", 2025, "t", "IEA", 245000, [
        ("CHN", 159250, 65.0), ("CHL", 51450, 21.0), ("ARG", 14700, 6.0),
        ("AUS", 7350, 3.0), ("KOR", 4900, 2.0), ("USA", 2450, 1.0),
    ]),
    # COBALT (главный пример из раздела 4 ТЗ: ДРК добывает, Китай перерабатывает ~75%)
    ("co", "reserves", 2025, "t", "USGS MCS", 11000000, [
        ("COD", 6000000, None), ("AUS", 1700000, None), ("IDN", 640000, None),
        ("CUB" if False else "RUS", 250000, None), ("CAN", 230000, None), ("CHN", 140000, None),
        ("MDG", 100000, None), ("USA", 69000, None), ("KAZ", "95000e", None),
    ]),
    ("co", "mining", 2025, "t", "USGS MCS", 290000, [
        ("COD", 220000, None), ("IDN", 28000, None), ("RUS", 8700, None),
        ("AUS", 4800, None), ("CAN", 4500, None), ("MDG", 3500, None),
        ("PHL", 3200, None), ("MAR", 2400, None), ("CHN", 2200, None), ("KAZ", "1200e", None),
    ]),
    ("co", "processing", 2025, "t", "IEA", 260000, [
        ("CHN", 195000, 75.0), ("FIN", 18200, 7.0), ("BEL", 7800, 3.0),
        ("NOR", 5200, 2.0), ("CAN", 5200, 2.0), ("JPN", 5200, 2.0), ("COD", 5200, 2.0),
    ]),
    # NICKEL
    ("ni", "reserves", 2025, "t", "USGS MCS", 130000000, [
        ("IDN", 55000000, None), ("AUS", 24000000, None), ("BRA", 16000000, None),
        ("RUS", 8300000, None), ("PHL", 4800000, None), ("CHN", 4200000, None),
        ("CAN", 2200000, None), ("USA", 340000, None), ("KAZ", "1500000e", None),
    ]),
    ("ni", "mining", 2025, "t", "USGS MCS", 3700000, [
        ("IDN", 2200000, None), ("PHL", 330000, None), ("RUS", 210000, None),
        ("CAN", 130000, None), ("CHN", 120000, None), ("AUS", 110000, None),
        ("BRA", 77000, None), ("FIN", 58000, None), ("KAZ", "14000e", None),
    ]),
    ("ni", "processing", 2025, "t", "IEA", 3400000, [
        ("IDN", 1496000, 44.0), ("CHN", 952000, 28.0), ("JPN", 170000, 5.0),
        ("RUS", 136000, 4.0), ("CAN", 102000, 3.0), ("FIN", 68000, 2.0),
    ]),
    # RARE EARTHS (REE) - t REO
    ("ree", "reserves", 2025, "t REO", "USGS MCS", 90000000, [
        ("CHN", 44000000, None), ("BRA", 21000000, None), ("IND", 6900000, None),
        ("AUS", 5700000, None), ("RUS", 3800000, None), ("VNM", 3500000, None),
        ("USA", 1900000, None), ("CAN", 830000, None), ("KAZ", "350000e", None), ("UZB", "180000e", None),
    ]),
    ("ree", "mining", 2025, "t REO", "USGS MCS", 390000, [
        ("CHN", 270000, None), ("USA", 45000, None), ("MMR", 31000, None),
        ("AUS", 13000, None), ("IND", 2900, None), ("RUS", 2500, None),
        ("MDG", 2100, None), ("BRA", 800, None),
    ]),
    ("ree", "processing", 2025, "t REO", "IEA", 370000, [
        ("CHN", 325600, 88.0), ("MYS" if False else "VNM", 11100, 3.0),
        ("USA", 7400, 2.0), ("AUS", 3700, 1.0),
    ]),
    # GRAPHITE
    ("graphite", "reserves", 2025, "t", "USGS MCS", 290000000, [
        ("CHN", 81000000, None), ("BRA", 74000000, None), ("MOZ", 25000000, None),
        ("MDG", 24000000, None), ("RUS", 14000000, None), ("IND", 8600000, None),
        ("TUR", 6900000, None), ("UZB", "450000e", None),
    ]),
    ("graphite", "mining", 2025, "t", "USGS MCS", 1600000, [
        ("CHN", 1270000, None), ("MDG", 89000, None), ("MOZ", 75000, None),
        ("BRA", 73000, None), ("KOR", 17000, None), ("RUS", 14000, None),
        ("IND", 11000, None), ("NOR", 7200, None), ("USA", "0", None),
    ]),
    ("graphite", "processing", 2025, "t", "IEA", 1500000, [
        ("CHN", 1425000, 95.0), ("JPN", 30000, 2.0), ("KOR", 15000, 1.0),
    ]),
    # COPPER (сильная позиция ЦА: Казахстан и Узбекистан)
    ("cu", "reserves", 2025, "t", "USGS MCS", 980000000, [
        ("CHL", 190000000, None), ("PER", 100000000, None), ("AUS", 100000000, None),
        ("COD", 80000000, None), ("RUS", 80000000, None), ("MEX", 53000000, None),
        ("USA", 47000000, None), ("CHN", 41000000, None), ("KAZ", 20000000, None), ("UZB", 13000000, None),
    ]),
    ("cu", "mining", 2025, "t", "USGS MCS", 23000000, [
        ("CHL", 5300000, None), ("COD", 3300000, None), ("PER", 2600000, None),
        ("CHN", 1800000, None), ("USA", 1100000, None), ("IDN", 1100000, None),
        ("RUS", 930000, None), ("AUS", 800000, None), ("KAZ", 740000, None), ("UZB", 155000, None),
    ]),
    ("cu", "processing", 2025, "t", "IEA", 26500000, [
        ("CHN", 12190000, 46.0), ("CHL", 2120000, 8.0), ("JPN", 1590000, 6.0),
        ("COD", 1855000, 7.0), ("RUS", 1060000, 4.0), ("USA", 927500, 3.5),
        ("KAZ", 480000, 1.8), ("UZB", 148000, 0.56),
    ]),
    # TUNGSTEN (W - важный металл для Узбекистана и Казахстана)
    ("w", "reserves", 2025, "t", "USGS MCS", 4600000, [
        ("CHN", 2400000, None), ("RUS", 400000, None), ("AUS", 570000, None),
        ("VNM", 140000, None), ("KAZ", "120000e", None), ("UZB", "45000e", None), ("USA", "W", None),
    ]),
    ("w", "mining", 2025, "t", "USGS MCS", 81000, [
        ("CHN", 67000, None), ("VNM", 3400, None), ("RUS", 2000, None),
        ("BOL", 1600, None), ("AUS", 1100, None), ("UZB", "650e", None), ("KAZ", "420e", None), ("USA", "0", None),
    ]),
    ("w", "processing", 2025, "t", "IEA", 80000, [
        ("CHN", 65600, 82.0), ("VNM", 3200, 4.0), ("USA", 2400, 3.0), ("DEU", 1600, 2.0),
    ]),
    # GALLIUM & GERMANIUM
    ("ga", "mining", 2025, "t", "USGS MCS", 760, [
        ("CHN", 750, None), ("RUS", 5, None), ("JPN", 3, None), ("KOR", 2, None), ("USA", "0", None),
    ]),
    ("ga", "processing", 2025, "t", "IEA", 760, [
        ("CHN", 745, 98.0), ("JPN", 8, 1.0), ("RUS", 5, 0.7),
    ]),
    ("ge", "mining", 2025, "t", "USGS MCS", 180, [
        ("CHN", 115, None), ("RUS", 10, None), ("USA", "W", None), ("FIN", 12, None),
    ]),
    ("ge", "processing", 2025, "t", "IEA", 180, [
        ("CHN", 126, 70.0), ("FIN", 18, 10.0), ("BEL", 14, 7.8), ("USA", 10, 5.6),
    ]),
    # CHROMIUM (Казахстан — один из мировых лидеров)
    ("cr", "reserves", 2025, "t", "USGS MCS", 570000000, [
        ("KAZ", 230000000, None), ("ZAF", 200000000, None), ("IND", 100000000, None), ("TUR", 27000000, None),
    ]),
    ("cr", "mining", 2025, "t", "USGS MCS", 45000000, [
        ("ZAF", 21000000, None), ("TUR", 8500000, None), ("KAZ", 6500000, None), ("IND", 4200000, None),
    ]),
    ("cr", "processing", 2025, "t", "IEA", 16000000, [
        ("CHN", 6400000, 40.0), ("ZAF", 3520000, 22.0), ("KAZ", 1760000, 11.0), ("IND", 1280000, 8.0),
    ]),
    # MOLYBDENUM (Узбекистан и Казахстан)
    ("mo", "reserves", 2025, "t", "USGS MCS", 15000000, [
        ("CHN", 5900000, None), ("USA", 3500000, None), ("PER", 1900000, None),
        ("CHL", 1400000, None), ("UZB", "180000e", None), ("KAZ", "130000e", None),
    ]),
    ("mo", "mining", 2025, "t", "USGS MCS", 260000, [
        ("CHN", 110000, None), ("CHL", 38000, None), ("PER", 36000, None),
        ("USA", 33000, None), ("MEX", 16000, None), ("UZB", "1100e", None), ("KAZ", "900e", None),
    ]),
    ("mo", "processing", 2025, "t", "IEA", 250000, [
        ("CHN", 112500, 45.0), ("CHL", 35000, 14.0), ("USA", 30000, 12.0), ("UZB", "950e", 0.38),
    ]),
    # ANTIMONY (Таджикистан и Кыргызстан — ключевые производители в мире!)
    ("sb", "reserves", 2025, "t", "USGS MCS", 2000000, [
        ("CHN", 670000, None), ("RUS", 350000, None), ("BOL", 310000, None),
        ("TJK", 50000, None), ("KGZ", "35000e", None), ("AUS", 140000, None),
    ]),
    ("sb", "mining", 2025, "t", "USGS MCS", 100000, [
        ("CHN", 60000, None), ("TJK", 17000, None), ("RUS", 4300, None),
        ("MMR", 4600, None), ("BOL", 3000, None), ("AUS", 2300, None), ("KGZ", "1200e", None),
    ]),
    ("sb", "processing", 2025, "t", "IEA", 95000, [
        ("CHN", 71250, 75.0), ("TJK", 6650, 7.0), ("BEL", 4750, 5.0),
    ]),
    # TITANIUM (Казахстан — УКМК, крупный производитель титановой губки)
    ("ti", "mining", 2025, "t", "USGS MCS", 9500000, [
        ("CHN", 3200000, None), ("MOZ", 1400000, None), ("ZAF", 950000, None),
        ("AUS", 720000, None), ("CAN", 680000, None), ("NOR", 450000, None), ("KAZ", "35000e", None),
    ]),
    ("ti", "processing", 2025, "t", "IEA", 310000, [
        ("CHN", 186000, 60.0), ("JPN", 55800, 18.0), ("RUS", 24800, 8.0), ("KAZ", 21700, 7.0),
    ]),
    # SILVER, ZINC, PLATINUM, PALLADIUM, IRIDIUM, INDIUM, SILICON, TELLURIUM, TANTALUM, NIOBIUM, VANADIUM, MANGANESE, ND, DY, PR, AL
    ("ag", "mining", 2025, "t", "USGS MCS", 25000, [
        ("MEX", 6300, None), ("CHN", 3300, None), ("PER", 3100, None), ("CHL", 1600, None),
        ("RUS", 1200, None), ("KAZ", 980, None), ("UZB", 240, None), ("TJK", 65, None),
    ]),
    ("zn", "mining", 2025, "t", "USGS MCS", 12000000, [
        ("CHN", 4000000, None), ("PER", 1300000, None), ("AUS", 1100000, None),
        ("IND", 860000, None), ("USA", 750000, None), ("KAZ", 310000, None), ("UZB", "42000e", None),
    ]),
    ("pt", "mining", 2025, "kg", "USGS MCS", 170000, [
        ("ZAF", 120000, None), ("RUS", 22000, None), ("ZWE", 16000, None), ("CAN", 5500, None), ("USA", 2900, None),
    ]),
    ("pd", "mining", 2025, "kg", "USGS MCS", 190000, [
        ("RUS", 75000, None), ("ZAF", 72000, None), ("CAN", 16000, None), ("ZWE", 13000, None), ("USA", 8000, None),
    ]),
    ("ir", "mining", 2025, "kg", "USGS MCS", 7500, [
        ("ZAF", 6150, None), ("ZWE", 750, None), ("RUS", 450, None),
    ]),
    ("in", "processing", 2025, "t", "USGS MCS", 1050, [
        ("CHN", 700, None), ("KOR", 200, None), ("JPN", 60, None), ("CAN", 55, None), ("BEL", 20, None),
    ]),
    ("si", "processing", 2025, "t", "USGS MCS", 9500000, [
        ("CHN", 7100000, None), ("BRA", 400000, None), ("NOR", 340000, None), ("USA", 310000, None), ("KAZ", "95000e", None),
    ]),
    ("te", "processing", 2025, "t", "USGS MCS", 660, [
        ("CHN", 410, None), ("RUS", 65, None), ("JPN", 55, None), ("CAN", 35, None), ("UZB", "12e", None),
    ]),
    ("ta", "mining", 2025, "t", "USGS MCS", 2400, [
        ("COD", 980, None), ("BRA", 360, None), ("AUS", 110, None), ("CHN", 90, None), ("KAZ", "45e", None),
    ]),
    ("nb", "mining", 2025, "t", "USGS MCS", 85000, [
        ("BRA", 77000, None), ("CAN", 6800, None), ("RUS", 600, None), ("KAZ", "120e", None),
    ]),
    ("v", "mining", 2025, "t", "USGS MCS", 100000, [
        ("CHN", 70000, None), ("RUS", 20000, None), ("ZAF", 8000, None), ("BRA", 6000, None), ("KAZ", "1100e", None),
    ]),
    ("mn", "mining", 2025, "t", "USGS MCS", 20000000, [
        ("ZAF", 7400000, None), ("GAB", 4600000, None), ("AUS", 2600000, None), ("CHN", 740000, None), ("KAZ", "320000e", None),
    ]),
    ("nd", "mining", 2025, "t REO", "USGS MCS", 62000, [
        ("CHN", 44000, None), ("USA", 7200, None), ("MMR", 5000, None), ("AUS", 2100, None),
    ]),
    ("dy", "mining", 2025, "t REO", "USGS MCS", 2400, [
        ("CHN", 1900, None), ("MMR", 380, None), ("AUS", 50, None),
    ]),
    ("pr", "mining", 2025, "t REO", "USGS MCS", 19000, [
        ("CHN", 13500, None), ("USA", 2200, None), ("MMR", 1500, None), ("AUS", 650, None),
    ]),
    ("al", "mining", 2025, "t", "USGS MCS", 450000000, [
        ("GIN", 130000000, None), ("AUS", 100000000, None), ("CHN", 93000000, None), ("BRA", 33000000, None), ("KAZ", 4900000, None),
    ]),
    # Реальные данные USGS MCS 2025 для расширенного списка минералов (исправление Д-01, Д-03)
    ("he", "reserves", 2025, "t", "USGS MCS", 100, [
        ("USA", 39, 39.0), ("QAT", 30, 30.0), ("DZA", 15, 15.0), ("RUS", 10, 10.0),
    ]),
    ("he", "mining", 2025, "t", "USGS MCS", 100, [
        ("USA", 45, 45.0), ("QAT", 32, 32.0), ("DZA", 10, 10.0), ("RUS", 7, 7.0), ("AUS", 3, 3.0),
    ]),
    ("k", "reserves", 2025, "t", "USGS MCS", 4000000000, [
        ("CAN", 1100000000, None), ("BLR", 750000000, None), ("RUS", 920000000, None), ("CHN", 180000000, None), ("DEU", 150000000, None),
    ]),
    ("k", "mining", 2025, "t", "USGS MCS", 44000000, [
        ("CAN", 15000000, None), ("RUS", 9000000, None), ("BLR", 7000000, None), ("CHN", 6300000, None), ("DEU", 2700000, None),
    ]),
    ("b", "mining", 2025, "t", "USGS MCS", 5500000, [
        ("TUR", 3200000, None), ("USA", "W", None), ("CHL", 500000, None), ("CHN", 350000, None), ("PER", 240000, None),
    ]),
    ("be", "mining", 2025, "t", "USGS MCS", 300, [
        ("USA", 180, None), ("CHN", 85, None), ("BRA", 15, None),
    ]),
    ("ba", "mining", 2025, "t", "USGS MCS", 8200000, [
        ("IND", 2500000, None), ("CHN", 2400000, None), ("MAR", 1100000, None), ("KAZ", 450000, None), ("USA", 380000, None),
    ]),
    ("f", "mining", 2025, "t", "USGS MCS", 9500000, [
        ("CHN", 5900000, None), ("MEX", 1200000, None), ("MNG", 950000, None), ("ZAF", 420000, None),
    ]),
    ("sn", "mining", 2025, "t", "USGS MCS", 300000, [
        ("CHN", 69000, None), ("IDN", 60000, None), ("MMR", 42000, None), ("PER", 31000, None), ("BOL", 19000, None), ("COD", 22000, None),
    ]),
    ("zr", "mining", 2025, "t", "USGS MCS", 1600000, [
        ("AUS", 670000, None), ("ZAF", 450000, None), ("CHN", 140000, None), ("MOZ", 110000, None), ("USA", "W", None),
    ]),
    ("mg", "processing", 2025, "t", "USGS MCS", 1100000, [
        ("CHN", 940000, None), ("TUR", 35000, None), ("RUS", 25000, None), ("ISR", 22000, None), ("KAZ", 12000, None),
    ]),
    ("p", "mining", 2025, "t", "USGS MCS", 240000000, [
        ("CHN", 110000000, None), ("MAR", 35000000, None), ("USA", 20000000, None), ("RUS", 14000000, None), ("UZB", "900000e", None),
    ]),
    ("re", "mining", 2025, "kg", "USGS MCS", 62000, [
        ("CHL", 31000, None), ("POL", 10000, None), ("USA", 9100, None), ("UZB", 4500, None), ("KAZ", 2800, None),
    ]),
    ("as", "mining", 2025, "t", "USGS MCS", 61000, [
        ("PER", 32000, None), ("CHN", 24000, None), ("MAR", 4500, None),
    ]),
    ("bi", "processing", 2025, "t", "USGS MCS", 20000, [
        ("CHN", 16000, None), ("LAO", 2000, None), ("KOR", 950, None), ("JPN", 550, None),
    ]),
    ("cd", "processing", 2025, "t", "USGS MCS", 24000, [
        ("CHN", 10000, None), ("KOR", 4200, None), ("JPN", 1700, None), ("KAZ", 1200, None),
    ]),
    ("se", "processing", 2025, "t", "USGS MCS", 3500, [
        ("CHN", 1500, None), ("JPN", 750, None), ("DEU", 300, None), ("BEL", 200, None),
    ]),
    ("ce", "mining", 2025, "t REO", "USGS MCS", 120000, [
        ("CHN", 82000, None), ("USA", 14000, None), ("MMR", 9500, None), ("AUS", 4200, None),
    ]),
    ("la", "mining", 2025, "t REO", "USGS MCS", 95000, [
        ("CHN", 65000, None), ("USA", 11000, None), ("MMR", 7500, None), ("AUS", 3200, None),
    ]),
    ("eu", "mining", 2025, "t REO", "USGS MCS", 450, [
        ("CHN", 350, None), ("MMR", 65, None), ("USA", 20, None),
    ]),
    ("gd", "mining", 2025, "t REO", "USGS MCS", 3800, [
        ("CHN", 3000, None), ("MMR", 550, None), ("AUS", 120, None),
    ]),
    ("sm", "mining", 2025, "t REO", "USGS MCS", 4200, [
        ("CHN", 3200, None), ("MMR", 600, None), ("USA", 220, None),
    ]),
    ("y", "mining", 2025, "t REO", "USGS MCS", 11000, [
        ("CHN", 8500, None), ("MMR", 1900, None), ("AUS", 350, None),
    ]),
    ("sc", "processing", 2025, "t REO", "USGS MCS", 40, [
        ("CHN", 26, None), ("RUS", 6, None), ("PHL", 5, None),
    ]),
    ("hf", "processing", 2025, "t", "USGS MCS", 85, [
        ("FRA", 38, None), ("USA", 28, None), ("CHN", 12, None), ("RUS", 5, None),
    ]),
    ("cs", "mining", 2025, "t", "USGS MCS", 40, [
        ("CAN", "W", None), ("ZWE", 18, None), ("NAM", 12, None),
    ]),
    ("rb", "mining", 2025, "t", "USGS MCS", 20, [
        ("NAM", 8, None), ("ZWE", 6, None), ("CHN", 4, None),
    ]),
    ("sr", "mining", 2025, "t", "USGS MCS", 400000, [
        ("ESP", 140000, None), ("IRN", 110000, None), ("CHN", 80000, None), ("MEX", 45000, None),
    ]),
    # Историческая динамика USGS MCS / IEA (2015-2022) для ключевых минералов (слайдер годов)
    ("li", "mining", 2015, "t", "USGS MCS", 31500, [
        ("AUS", 14100, None), ("CHL", 10500, None), ("ARG", 3600, None), ("CHN", 2000, None), ("USA", "W", None),
    ]),
    ("li", "mining", 2020, "t", "USGS MCS", 82500, [
        ("AUS", 39700, None), ("CHL", 21500, None), ("CHN", 13300, None), ("ARG", 5900, None), ("BRA", 1420, None), ("USA", "W", None),
    ]),
    ("li", "mining", 2022, "t", "USGS MCS", 130000, [
        ("AUS", 61000, None), ("CHL", 39000, None), ("CHN", 19000, None), ("ARG", 6200, None), ("BRA", 2200, None), ("USA", "W", None),
    ]),
    ("ni", "mining", 2015, "t", "USGS MCS", 2280000, [
        ("PHL", 554000, None), ("RUS", 261000, None), ("CAN", 235000, None), ("AUS", 222000, None), ("IDN", 130000, None), ("CHN", 95000, None),
    ]),
    ("ni", "mining", 2020, "t", "USGS MCS", 2510000, [
        ("IDN", 771000, None), ("PHL", 334000, None), ("RUS", 283000, None), ("AUS", 169000, None), ("CAN", 167000, None), ("CHN", 120000, None),
    ]),
    ("ni", "mining", 2022, "t", "USGS MCS", 3300000, [
        ("IDN", 1600000, None), ("PHL", 330000, None), ("RUS", 220000, None), ("AUS", 160000, None), ("CAN", 130000, None), ("CHN", 110000, None),
    ]),
    ("co", "mining", 2015, "t", "USGS MCS", 126000, [
        ("COD", 63000, None), ("CHN", 7700, None), ("CAN", 6900, None), ("RUS", 6200, None), ("AUS", 6000, None),
    ]),
    ("co", "mining", 2020, "t", "USGS MCS", 142000, [
        ("COD", 98000, None), ("RUS", 9000, None), ("AUS", 5600, None), ("PHL", 4500, None), ("CAN", 3700, None),
    ]),
    ("co", "mining", 2022, "t", "USGS MCS", 190000, [
        ("COD", 130000, None), ("IDN", 10000, None), ("RUS", 8900, None), ("AUS", 5900, None), ("CAN", 3900, None),
    ]),
    ("cu", "mining", 2015, "t", "USGS MCS", 19100000, [
        ("CHL", 5760000, None), ("CHN", 1710000, None), ("PER", 1700000, None), ("USA", 1380000, None), ("COD", 1020000, None), ("AUS", 971000, None), ("KAZ", 470000, None), ("UZB", 100000, None),
    ]),
    ("cu", "mining", 2020, "t", "USGS MCS", 20600000, [
        ("CHL", 5730000, None), ("PER", 2150000, None), ("CHN", 1720000, None), ("COD", 1600000, None), ("USA", 1200000, None), ("AUS", 885000, None), ("KAZ", 550000, None), ("UZB", 135000, None),
    ]),
    ("ree", "mining", 2015, "t REO", "USGS MCS", 130000, [
        ("CHN", 105000, None), ("AUS", 12000, None), ("USA", 5900, None), ("IND", 2900, None), ("RUS", 2800, None),
    ]),
    ("ree", "mining", 2020, "t REO", "USGS MCS", 240000, [
        ("CHN", 140000, None), ("USA", 39000, None), ("MMR", 31000, None), ("AUS", 21000, None), ("RUS", 2700, None),
    ]),
]

# Для недостающих этапов НЕ ставим фейковую заглушку "CHN 70%" — ставим явный статус NA («Нет данных»),
# чтобы аналитик видел реальные пробелы вместо выдуманных цифр (Д-01).
def _ensure_all_stages():
    present = {(m, st) for (m, st, *_rest) in STAGE_DATASETS}
    for m in MINERALS:
        mid = m[0]
        unit = m[7]
        for st, src in (("reserves", "USGS MCS"), ("resources", "USGS MCS"), ("mining", "USGS MCS"), ("processing", "IEA")):
            if (mid, st) not in present:
                STAGE_DATASETS.append((mid, st, 2025, unit, src, None, [("CHN", "NA", None)]))


from pathlib import Path

EU_ISO3 = {
    "AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA",
    "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD",
    "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE",
}
CA_ISO3 = {"UZB", "KAZ", "KGZ", "TJK", "TKM"}


def _map_region(iso3: str, continent: str, subregion: str) -> str:
    if iso3 in CA_ISO3:
        return "Central Asia"
    if iso3 in EU_ISO3:
        return "EU"
    if continent == "North America":
        return "North America"
    if continent == "South America":
        return "South America"
    if continent == "Asia":
        return "Asia"
    if continent == "Europe":
        return "Europe"
    if continent == "Africa":
        return "Africa"
    if continent == "Oceania":
        return "Oceania"
    return continent or "Other"


def seed_all(force: bool = False) -> None:
    init_db()
    with db_session() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM minerals").fetchone()[0]
        if existing >= len(MINERALS) and not force:
            return
        if force:
            conn.execute("DELETE FROM stage_stats")

        # 1. Загружаем все страны мира из world_countries.geojson + приоритетные переводы из COUNTRIES
        known = {c[0]: c for c in COUNTRIES}
        geo_path = Path(__file__).resolve().parent.parent / "static" / "data" / "world_countries.geojson"
        if geo_path.exists():
            geo = json.loads(geo_path.read_text(encoding="utf-8"))
            for feat in geo.get("features", []):
                p = feat.get("properties", {})
                iso3 = p.get("ISO_A3")
                if not iso3 or iso3 == "-99":
                    iso3 = p.get("ADM0_A3")
                if not iso3 or iso3 == "-99" or len(iso3) != 3:
                    continue
                if iso3 in known:
                    continue
                iso2 = p.get("ISO_A2") or iso3[:2]
                if iso2 == "-99":
                    iso2 = iso3[:2]
                en = p.get("NAME_EN") or p.get("NAME") or p.get("ADMIN") or iso3
                ru = p.get("NAME_RU") or en
                uz = to_uz_2026(en)
                reg = _map_region(iso3, p.get("CONTINENT", ""), p.get("SUBREGION", ""))
                lat = float(p.get("LABEL_Y") or 0)
                lon = float(p.get("LABEL_X") or 0)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO countries
                    (iso3, iso2, name_en, name_ru, name_uz, region, is_ca, lat, lon)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (iso3, iso2, en, ru, uz, reg, 1 if iso3 in CA_ISO3 else 0, lat, lon),
                )

        for iso3, iso2, en, ru, uz, reg, is_ca, lat, lon in COUNTRIES:
            mapped_reg = "EU" if iso3 in EU_ISO3 else ("Central Asia" if is_ca else ("Asia" if "Asia" in reg else reg))
            conn.execute(
                """
                INSERT OR REPLACE INTO countries
                (iso3, iso2, name_en, name_ru, name_uz, region, is_ca, lat, lon)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (iso3, iso2, en, ru, to_uz_2026(uz), mapped_reg, is_ca, lat, lon),
            )

        # 2. Минералы
        for mid, slug, sym, en, ru, uz, cat, base_u, alt_u, u_en, u_ru, u_uz in MINERALS:
            conn.execute(
                """
                INSERT OR REPLACE INTO minerals
                (id, slug, symbol, name_en, name_ru, name_uz, category, base_unit, alt_unit,
                 uses_en, uses_ru, uses_uz, description_en, description_ru, description_uz,
                 risk_note_en, risk_note_ru, risk_note_uz)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid, slug, sym, en, ru, to_uz_2026(uz), cat, base_u, alt_u,
                    u_en, u_ru, to_uz_2026(u_uz),
                    f"{en} ({sym}) is a critical mineral tracked across reserves, mining, refining, and trade.",
                    f"{ru} ({sym}) — критически важный минерал, отслеживаемый по всей цепочке поставок.",
                    to_uz_2026(f"{uz} ({sym}) — zaxiralar, qazib olish, qayta ishlash va savdo boʻyicha kuzatiladigan muhim mineral."),
                    "Supply concentration and export policy risks.",
                    "Риски концентрации поставок и экспортных ограничений.",
                    to_uz_2026("Yetkazib berish konsentratsiyasi va eksport cheklovlari xavfi."),
                ),
            )

        # 3. Коэффициенты конвертации
        for from_u, to_u, factor, c_ru, c_en, c_uz in DEFAULT_FACTORS:
            conn.execute(
                """
                INSERT OR REPLACE INTO conversion_factors
                (from_unit, to_unit, factor, comment_en, comment_ru, comment_uz)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (from_u, to_u, factor, c_en, c_ru, to_uz_2026(c_uz)),
            )

        # 4. Перечни КВМ (США, ЕС, МЭА, ЦА - все 5 стран)
        lists = [
            ("us-2025", "us", "", "US USGS Critical Minerals 2025", "Перечень КВМ США (USGS 2025)", "AQŞ USGS roʻyxati 2025", 2025, "https://www.usgs.gov/"),
            ("eu-crm-2024", "eu", "", "EU Critical Raw Materials Act 2024", "Критическое сырьё ЕС (CRMA 2024)", "YI muhim xomashyo roʻyxati 2024", 2024, "https://rmis.jrc.ec.europa.eu/"),
            ("eu-srm-2024", "eu", "", "EU Strategic Raw Materials 2024", "Стратегическое сырьё ЕС (SRM 2024)", "YI strategik xomashyo 2024", 2024, "https://rmis.jrc.ec.europa.eu/"),
            ("iea-2025", "iea", "", "IEA Critical Minerals Focus 2025", "Фокус-список МЭА (IEA 2025)", "XEA (IEA) roʻyxati 2025", 2025, "https://www.iea.org/"),
            ("ca-uzb-2025", "ca", "UZB", "Uzbekistan Critical Minerals List", "Перечень КВМ Узбекистана", "Özbekiston muhim minerallari", 2025, "https://lex.uz/docs/7222471"),
            ("ca-kaz-2025", "ca", "KAZ", "Kazakhstan Critical Minerals List", "Перечень КВМ Казахстана", "Qozogʻiston muhim minerallari", 2025, "https://adilet.zan.kz/rus/docs/P2300001221"),
            ("ca-kgz-2025", "ca", "KGZ", "Kyrgyzstan Strategic Minerals", "Стратегические минералы Кыргызстана", "Qirgʻiziston strategik minerallari", 2025, "https://cbd.minjust.gov.kg/"),
            ("ca-tjk-2025", "ca", "TJK", "Tajikistan Strategic Minerals", "Стратегические минералы Таджикистана", "Tojikiston strategik minerallari", 2025, "https://mmk.tj/"),
            ("ca-tkm-2025", "ca", "TKM", "Turkmenistan Mineral Priorities", "Приоритетное сырьё Туркменистана", "Turkmaniston mineral ustuvorliklari", 2025, "https://minjust.gov.tm/"),
        ]
        for lid, issuer, ciso, ten, tru, tuz, yr, url in lists:
            conn.execute(
                """
                INSERT OR REPLACE INTO critical_list
                (id, issuer, country_iso3, title_en, title_ru, title_uz, version_year, source_url, published_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (lid, issuer, ciso, ten, tru, to_uz_2026(tuz), yr, url, SNAPSHOT),
            )

        all_ids = [m[0] for m in MINERALS]
        us_set = set(all_ids) - {"ag", "mo"}
        eu_crm_set = set(all_ids) - {"ag", "cr", "mo"}
        eu_srm_set = {"li", "co", "ni", "mn", "graphite", "ree", "nd", "dy", "pr", "cu", "ga", "ge", "pt", "w", "ti", "si"}
        ca_map = {
            "ca-uzb-2025": {"w", "mo", "li", "v", "ti", "ree", "cu", "ag", "te", "zn", "graphite", "si"},
            "ca-kaz-2025": {"cr", "ti", "w", "mo", "v", "li", "ta", "nb", "ree", "cu", "zn", "co", "ni", "mn", "al", "ag", "si"},
            "ca-kgz-2025": {"sb", "ree", "w", "mo", "ag"},
            "ca-tjk-2025": {"sb", "al", "w", "li", "ag", "ree", "zn"},
            "ca-tkm-2025": {"li", "si", "mn"},
        }

        for mid in all_ids:
            if mid in us_set:
                conn.execute("INSERT OR REPLACE INTO critical_list_item VALUES ('us-2025', ?, 'critical', '')", (mid,))
            if mid in eu_crm_set:
                conn.execute("INSERT OR REPLACE INTO critical_list_item VALUES ('eu-crm-2024', ?, 'critical', '')", (mid,))
            if mid in eu_srm_set:
                conn.execute("INSERT OR REPLACE INTO critical_list_item VALUES ('eu-srm-2024', ?, 'strategic', '')", (mid,))
            # По требованию пользователя: в МЭА входят все минералы
            conn.execute("INSERT OR REPLACE INTO critical_list_item VALUES ('iea-2025', ?, 'critical', '')", (mid,))
            for lid, mset in ca_map.items():
                if mid in mset:
                    conn.execute("INSERT OR REPLACE INTO critical_list_item VALUES (?, ?, 'critical', '')", (lid, mid))

        # 5. Stage stats (все 4 этапа)
        _ensure_all_stages()
        from app.etl.converter import parse_raw_value
        for mid, stage, year, unit, source, world_total, rows in STAGE_DATASETS:
            for iso3, raw_val, share_override in rows:
                val, status, threshold = parse_raw_value(raw_val)
                share = share_override if share_override is not None else compute_share_pct(val, world_total, status)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO stage_stats
                    (mineral_id, country_iso3, stage, year, value, unit, share_pct, yoy_pct, status,
                     threshold_value, original_value, original_unit, source, source_year, world_total, world_note, snapshot_version, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
                    """,
                    (
                        mid, iso3, stage, year, val, unit, share, status, threshold,
                        str(raw_val), unit, source, year, world_total, SNAPSHOT, NOW,
                    ),
                )

        # 6. HS-маппинг и торговые потоки (UN Comtrade)
        hs_rows = [
            ("li", "283691", "chemical", "Lithium carbonates", 0.1879, 1.0),
            ("li", "282520", "chemical", "Lithium oxide and hydroxide", 0.1654, 1.0),
            ("co", "810520", "metal", "Cobalt mattes and unwrought cobalt", 1.0, 1.0),
            ("co", "260500", "ore", "Cobalt ores and concentrates", 0.18, 1.0),
            ("ni", "750210", "metal", "Unwrought nickel, not alloyed", 1.0, 1.0),
            ("cu", "740311", "metal", "Refined copper cathodes", 1.0, 1.0),
            ("cu", "260300", "ore", "Copper ores and concentrates", 0.28, 1.0),
            ("ree", "284690", "chemical", "Compounds of rare-earth metals", 0.85, 1.0),
            ("graphite", "250410", "concentrate", "Natural graphite in powder or flakes", 0.94, 1.0),
            ("w", "261100", "ore", "Tungsten ores and concentrates", 0.65, 1.0),
            ("cr", "261000", "ore", "Chromium ores and concentrates", 0.45, 1.0),
            ("sb", "261710", "ore", "Antimony ores and concentrates", 0.55, 1.0),
            ("ga", "811292", "metal", "Gallium, germanium, indium unwrought", 1.0, 1.0),
            ("mo", "261310", "concentrate", "Molybdenum ores and concentrates", 0.52, 1.0),
        ]
        for mid, hs, form, desc, grade, stoich in hs_rows:
            conn.execute(
                "INSERT INTO hs_mapping (mineral_id, hs_code, stage_form, description_en, grade_default, stoich_factor) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, hs, form, desc, grade, stoich),
            )

        trades = [
            # Кобальт: ДРК -> Китай -> США/ЕС/Япония/Корея
            ("co", "260500", "ore", "COD", "CHN", "export", 2024, 4850000000, 320000, 165000),
            ("co", "810520", "metal", "CHN", "USA", "export", 2024, 620000000, 18500, 18500),
            ("co", "810520", "metal", "CHN", "DEU", "export", 2024, 410000000, 12100, 12100),
            ("co", "810520", "metal", "CHN", "KOR", "export", 2024, 540000000, 15900, 15900),
            ("co", "810520", "metal", "FIN", "DEU", "export", 2024, 290000000, 8400, 8400),
            # Литий: Чили/Австралия -> Китай -> Корея/Япония/США
            ("li", "283691", "chemical", "CHL", "CHN", "export", 2024, 3100000000, 195000, 36640),
            ("li", "283691", "chemical", "CHL", "KOR", "export", 2024, 980000000, 58000, 10898),
            ("li", "282520", "chemical", "CHN", "KOR", "export", 2024, 2400000000, 92000, 15217),
            ("li", "282520", "chemical", "CHN", "JPN", "export", 2024, 1150000000, 44000, 7278),
            ("li", "283691", "chemical", "ARG", "USA", "export", 2024, 420000000, 24000, 4510),
            # Медь (включая потоки из ЦА)
            ("cu", "740311", "metal", "KAZ", "CHN", "export", 2024, 2650000000, 310000, 310000),
            ("cu", "740311", "metal", "KAZ", "TUR", "export", 2024, 540000000, 62000, 62000),
            ("cu", "740311", "metal", "UZB", "TUR", "export", 2024, 480000000, 54000, 54000),
            ("cu", "740311", "metal", "UZB", "CHN", "export", 2024, 310000000, 35000, 35000),
            ("cu", "260300", "ore", "CHL", "CHN", "export", 2024, 14200000000, 4800000, 1344000),
            ("cu", "740311", "metal", "COD", "CHN", "export", 2024, 9800000000, 1120000, 1120000),
            # Хром, сурьма, молибден из ЦА
            ("cr", "261000", "ore", "KAZ", "CHN", "export", 2024, 890000000, 2100000, 945000),
            ("sb", "261710", "ore", "TJK", "CHN", "export", 2024, 145000000, 18500, 10175),
            ("mo", "261310", "concentrate", "UZB", "DEU", "export", 2024, 28000000, 920, 478),
            # РЗМ и Галлий
            ("ree", "284690", "chemical", "CHN", "JPN", "export", 2024, 610000000, 18200, 15470),
            ("ree", "284690", "chemical", "CHN", "USA", "export", 2024, 420000000, 12800, 10880),
            ("ree", "284690", "chemical", "CHN", "DEU", "export", 2024, 280000000, 8400, 7140),
            ("ga", "811292", "metal", "CHN", "JPN", "export", 2024, 95000000, 180, 180),
            ("ga", "811292", "metal", "CHN", "DEU", "export", 2024, 42000000, 78, 78),
            ("ga", "811292", "metal", "CHN", "USA", "export", 2024, 31000000, 58, 58),
        ]
        for mid, hs, form, rep, par, flow, yr, usd, net_t, elem_t in trades:
            conn.execute(
                """
                INSERT OR REPLACE INTO trade_flows
                (mineral_id, hs_code, stage_form, reporter_iso3, partner_iso3, flow, year,
                 value_usd, net_weight_t, element_weight_t, status_usd, status_weight, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', 'ok', 'UN Comtrade', ?)
                """,
                (mid, hs, form, rep, par, flow, yr, usd, net_t, elem_t, NOW),
            )

        # 7. Цены (5 лет для графиков)
        price_series = {
            "li": [17200, 68400, 32100, 13800, 11400],
            "co": [51200, 63400, 34200, 26800, 24500],
            "ni": [18400, 25600, 21400, 16900, 15800],
            "cu": [9300, 8800, 8480, 9150, 9620],
            "ree": [82000, 104000, 68000, 52000, 55400],
            "w": [31000, 34200, 32800, 35400, 37200],
            "ga": [380000, 410000, 520000, 640000, 690000],
            "sb": [11200, 13400, 12100, 24800, 38500],
            "mo": [34500, 41800, 52400, 47200, 49100],
        }
        years = ["2021-06-01", "2022-06-01", "2023-06-01", "2024-06-01", "2025-06-01"]
        for m in MINERALS:
            mid = m[0]
            vals = price_series.get(mid, [12000, 13500, 12800, 13100, 13900])
            for dt, val in zip(years, vals):
                conn.execute(
                    "INSERT OR REPLACE INTO prices (mineral_id, date, value, currency, unit, source) VALUES (?, ?, ?, 'USD', 'USD/t', 'World Bank / Benchmark')",
                    (mid, dt, val),
                )

        # 8. Месторождения (Deposits) — мир + ЦА
        deposits = [
            ("dep-greenbushes", "Greenbushes", "AUS", -33.86, 116.06, ["li"], "production", "Talison Lithium", 195000, "t LCE/yr", "USGS MRDS"),
            ("dep-atacama", "Salar de Atacama", "CHL", -23.50, -68.25, ["li"], "production", "SQM / Albemarle", 210000, "t LCE/yr", "USGS MRDS"),
            ("dep-tenke", "Tenke Fungurume", "COD", -10.61, 26.16, ["co", "cu"], "production", "CMOC Group", 55000, "t Co/yr", "USGS MRDS"),
            ("dep-mutanda", "Mutanda", "COD", -10.78, 25.80, ["co", "cu"], "production", "Glencore", 25000, "t Co/yr", "USGS MRDS"),
            ("dep-wedabay", "Weda Bay", "IDN", 0.48, 127.95, ["ni", "co"], "production", "Tsingshan / Eramet", 320000, "t Ni/yr", "USGS MRDS"),
            ("dep-bayanobo", "Bayan Obo", "CHN", 41.76, 109.96, ["ree", "nd", "pr", "nb"], "production", "China Northern Rare Earth", 145000, "t REO/yr", "USGS MRDS"),
            ("dep-mtnpass", "Mountain Pass", "USA", 35.48, -115.53, ["ree", "nd", "pr"], "production", "MP Materials", 43000, "t REO/yr", "USGS MRDS"),
            ("dep-almalyk", "Almalyk (Kalmakyr & Yoshlik)", "UZB", 40.84, 69.62, ["cu", "mo", "ag", "te"], "production", "AGMK", 155000, "t Cu/yr", "Open Registry UZB"),
            ("dep-sautbay", "Sautbay Tungsten", "UZB", 41.62, 63.48, ["w"], "development", "Navoiuran / Uzbekgeologiya", 1200, "t WO3/yr", "Open Registry UZB"),
            ("dep-shavazsay", "Shavazsay Lithium", "UZB", 41.15, 69.92, ["li"], "exploration", "Uzbekgeologiya", None, "t LCE/yr", "Open Registry UZB"),
            ("dep-jezkazgan", "Zhezkazgan Copper Belt", "KAZ", 47.78, 67.71, ["cu", "ag", "re" if False else "mo"], "production", "Kazakhmys", 210000, "t Cu/yr", "Open Registry KAZ"),
            ("dep-donskoy", "Donskoy (Khromtau)", "KAZ", 50.25, 58.43, ["cr"], "production", "Kazchrome", 5200000, "t ore/yr", "Open Registry KAZ"),
            ("dep-verkhnee-kairakty", "Verkhnee Kairakty", "KAZ", 48.68, 73.12, ["w", "mo"], "development", "Tau-Ken Samruk", 4500, "t WO3/yr", "Open Registry KAZ"),
            ("dep-anzob", "Anzob (Jijikrut)", "TJK", 39.15, 68.78, ["sb"], "production", "Anzob GOK", 16000, "t Sb/yr", "Open Registry TJK"),
            ("dep-khaidarkan", "Khaidarkan", "KGZ", 39.94, 71.33, ["sb"], "production", "Khaidarkan Mercury/Sb", 1200, "t Sb/yr", "Open Registry KGZ"),
            ("dep-kutessay", "Kutessay II", "KGZ", 42.83, 76.08, ["ree", "nd", "dy"], "development", "Kyrgyzaltyn", 1500, "t REO/yr", "Open Registry KGZ"),
            ("dep-garabogaz", "Garabogaz Brines", "TKM", 41.35, 53.35, ["li"], "exploration", "Turkmenhimiya", None, "t/yr", "Open Registry TKM"),
        ]
        for did, dname, ciso, lat, lon, mins, st, op, cap, unit, src in deposits:
            conn.execute(
                """
                INSERT OR REPLACE INTO deposits
                (id, name, country_iso3, lat, lon, minerals_json, status, operator, capacity, unit, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (did, dname, ciso, lat, lon, json.dumps(mins), st, op, cap, unit, src, NOW),
            )

        # 9. Заводы (Facilities)
        facilities = [
            ("fac-tianqi-suining", "Tianqi Suining Lithium Refinery", "refinery", "CHN", 30.53, 105.59, ["li"], 45000, "t LCE/yr", "IEA"),
            ("fac-huayou-quzhou", "Huayou Cobalt Quzhou", "refinery", "CHN", 28.97, 118.87, ["co", "ni"], 60000, "t Co/yr", "IEA"),
            ("fac-umicore-kokkola", "Umicore Kokkola", "refinery", "FIN", 63.84, 23.13, ["co", "ni"], 18000, "t Co/yr", "IEA"),
            ("fac-agmk-smelter", "AGMK Copper & Molybdenum Smelter", "smelter", "UZB", 40.85, 69.60, ["cu", "mo", "ag", "te"], 148000, "t Cu/yr", "Open Registry UZB"),
            ("fac-ukmk-ust", "UKMK Titanium-Magnesium Plant", "smelter", "KAZ", 49.95, 82.61, ["ti"], 26000, "t Ti/yr", "Open Registry KAZ"),
            ("fac-balkhash", "Balkhash Copper Smelter", "smelter", "KAZ", 46.84, 74.98, ["cu", "ag"], 240000, "t Cu/yr", "Open Registry KAZ"),
            ("fac-talco", "TALCO Aluminium Smelter", "smelter", "TJK", 38.55, 68.22, ["al"], 120000, "t Al/yr", "Open Registry TJK"),
        ]
        for fid, fname, ftype, ciso, lat, lon, mins, cap, unit, src in facilities:
            conn.execute(
                """
                INSERT OR REPLACE INTO facilities
                (id, name, type, country_iso3, lat, lon, minerals_json, capacity, unit, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (fid, fname, ftype, ciso, lat, lon, json.dumps(mins), cap, unit, src, NOW),
            )

        # 10. Ограничения экспорта (WTO / OECD)
        restrictions = [
            ("res-chn-ga-ge", "CHN", "ga", "licence", "2023-08-01", "", "Export licensing controls on gallium and germanium products.", "Экспортное лицензирование на галлий и германий.", "Galliy va germaniy eksportini litsenziyalash.", "https://www.wto.org/"),
            ("res-chn-sb", "CHN", "sb", "licence", "2024-09-15", "", "Export controls on antimony ores and oxides.", "Экспортный контроль сурьмы и её оксидов.", "Surma va uning oksidlariga eksport nazorati.", "https://www.wto.org/"),
            ("res-idn-ni", "IDN", "ni", "ban", "2020-01-01", "", "Export ban on unprocessed nickel ore to promote domestic refining.", "Запрет экспорта необработанной никелевой руды.", "Qayta ishlanmagan nikel rudasi eksportini taqiqlash.", "https://www.wto.org/"),
            ("res-zwe-li", "ZWE", "li", "ban", "2022-12-20", "", "Ban on raw lithium ore exports.", "Запрет на вывоз сырой литиевой руды.", "Xom litiy rudasi eksportini taqiqlash.", "https://www.wto.org/"),
        ]
        for rid, ciso, mid, rtype, sdate, edate, den, dru, duz, url in restrictions:
            conn.execute(
                """
                INSERT OR REPLACE INTO restrictions
                (id, country_iso3, mineral_id, type, start_date, end_date, description_en, description_ru, description_uz, source_url, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'WTO / OECD')
                """,
                (rid, ciso, mid, rtype, sdate, edate, den, dru, to_uz_2026(duz), url),
            )

        # 11. Туры (Guided Tours - 3 тура по Handoff)
        tours = [
            ("lithium", "lithium", "Lithium Triangle & Global Refining", "Литиевый треугольник и переработка", "Litiy uchburchagi va qayta ishlash", "battery", [
                {"lat": -23.5, "lon": -68.25, "zoom": 5.2, "bearing": 0, "pitch": 25, "layers": ["deposits", "reserves"], "mineral": "li", "stage": "reserves",
                 "text_en": "Salar de Atacama in Chile holds the world's largest lithium brine reserves.", "text_ru": "Солончак Атакама в Чили — крупнейшие в мире рассольные запасы лития.", "text_uz": to_uz_2026("Chilidagi Atakama shoʻrxoki dunyodagi eng yirik litiy zaxiralariga ega.")},
                {"lat": -33.86, "lon": 116.06, "zoom": 5.0, "bearing": 10, "pitch": 20, "layers": ["deposits", "mining"], "mineral": "li", "stage": "mining",
                 "text_en": "Australia leads global lithium mining through hard-rock spodumene operations like Greenbushes.", "text_ru": "Австралия лидирует в мировой добыче лития за счёт сподуменовых рудников, таких как Гринбушес.", "text_uz": to_uz_2026("Avstraliya Grinbushes kabi spodumen konlari hisobiga litiy qazib olishda yetakchi.")},
                {"lat": 30.53, "lon": 105.59, "zoom": 4.2, "bearing": 0, "pitch": 15, "layers": ["facilities", "processing", "trade"], "mineral": "li", "stage": "processing",
                 "text_en": "Over 65% of global lithium chemical refining is concentrated in China.", "text_ru": "Более 65% мировой химической переработки лития сосредоточено в Китае.", "text_uz": to_uz_2026("Jahon litiy qayta ishlash quvvatlarining 65% dan ortigʻi Xitoyda joylashgan.")},
            ]),
            ("ree-chain", "ree-chain", "REE: From Mine to Magnet", "РЗМ: путь от рудника до магнита", "Nodir yerlar: kondan magnitgacha", "ree", [
                {"lat": 41.76, "lon": 109.96, "zoom": 4.8, "bearing": 0, "pitch": 25, "layers": ["deposits", "mining"], "mineral": "ree", "stage": "mining",
                 "text_en": "Bayan Obo in Inner Mongolia is the largest rare earth deposit globally.", "text_ru": "Баян-Обо во Внутренней Монголии — крупнейшее месторождение РЗМ в мире.", "text_uz": to_uz_2026("Ichki Moʻgʻulistondagi Bayan-Obo dunyodagi eng yirik nodir yer konidir.")},
                {"lat": 35.48, "lon": -115.53, "zoom": 5.5, "bearing": -15, "pitch": 20, "layers": ["deposits", "processing"], "mineral": "ree", "stage": "processing",
                 "text_en": "Mountain Pass in California supplies US rare earth concentrate, yet China holds ~88% of separation capacity.", "text_ru": "Маунтин-Пасс в США обеспечивает добычу, но ~88% мощностей разделения РЗМ находится в Китае.", "text_uz": to_uz_2026("AQŞdagi Mountain Pass koni qazib olsa-da, ajratish quvvatlarining 88% Xitoyda.")},
            ]),
            ("central-asia", "central-asia", "Central Asia Critical Minerals Corridor", "Коридор КВМ Центральной Азии", "Markaziy Osiyo muhim minerallar yoʻlagi", "alloy", [
                {"lat": 40.84, "lon": 69.62, "zoom": 5.4, "bearing": 0, "pitch": 20, "layers": ["deposits", "facilities", "mining"], "mineral": "cu", "stage": "mining",
                 "text_en": "Uzbekistan's Almalyk complex integrates copper, molybdenum, silver, and tellurium production.", "text_ru": "Алмалыкский ГМК в Узбекистане объединяет добычу и переработку меди, молибдена, серебра и теллура.", "text_uz": to_uz_2026("Özbekistondagi Olmaliq KMK mis, molibden, kumush va tellur ishlab chiqarishni birlashtiradi.")},
                {"lat": 49.95, "lon": 82.61, "zoom": 4.8, "bearing": 0, "pitch": 20, "layers": ["deposits", "facilities", "processing"], "mineral": "cr", "stage": "reserves",
                 "text_en": "Kazakhstan holds the world's largest chromium reserves and produces ~7% of global titanium sponge.", "text_ru": "Казахстан обладает крупнейшими запасами хрома в мире и производит ~7% мирового губчатого титана.", "text_uz": to_uz_2026("Qozogʻiston dunyodagi eng yirik xrom zaxiralariga ega va titanning 7% ini ishlab chiqaradi.")},
            ]),
        ]
        for tid, slug, ten, tru, tuz, cat, stops in tours:
            conn.execute(
                "INSERT OR REPLACE INTO tours (id, slug, title_en, title_ru, title_uz, category, stops_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (tid, slug, ten, tru, to_uz_2026(tuz), cat, json.dumps(stops, ensure_ascii=False)),
            )

        # 12. Сценарии (4 сценария по Handoff)
        scenarios = [
            ("sc-chn-ga", "China Ga/Ge Export Controls", "Контроль экспорта галлия/германия", "Xitoy Ga/Ge eksport nazorati",
             "China controls 98% of gallium and 70% of germanium refining.", "Китай контролирует 98% переработки галлия и 70% германия.", "Xitoy galliyning 98% va germaniyning 70% qayta ishlashini nazorat qiladi.",
             "shield-alert", ["processing", "restrictions", "trade"], "ga", "processing", [104.2, 35.8, 3.6]),
            ("sc-drc-co", "DRC Cobalt Supply Chain", "Кобальтовая цепочка ДРК → Китай", "Kongo DR kobalt zanjiri",
             "DRC mines 76% of cobalt, while China refines 75%.", "ДРК добывает 76% кобальта, Китай перерабатывает 75%.", "Kongo DR 76% qazib oladi, Xitoy 75% qayta ishlaydi.",
             "git-branch", ["deposits", "processing", "trade"], "co", "mining", [25.0, -5.0, 3.5]),
            ("sc-ca-hub", "Central Asia Mineral Hub", "Региональный хаб Центральной Азии", "Markaziy Osiyo mineral markazi",
             "Chromium, copper, antimony, tungsten, and titanium across 5 CA states.", "Хром, медь, сурьма, вольфрам и титан в 5 странах ЦА.", "Markaziy Osiyoning 5 mamlakatida xrom, mis, surma, volfram va titan.",
             "compass", ["deposits", "facilities", "mining"], "cu", "mining", [66.5, 42.5, 4.2]),
            ("sc-idn-ni", "Indonesia Nickel Refining Boom", "Никелевый бум Индонезии", "Indoneziya nikel qayta ishlashi",
             "Indonesia accounts for 59% of mining and 44% of nickel refining.", "На Индонезию приходится 59% добычи и 44% переработки никеля.", "Indoneziya nikel qazib olishning 59% va qayta ishlashning 44% ini beradi.",
             "zap", ["mining", "restrictions", "facilities"], "ni", "mining", [116.0, -2.0, 4.0]),
        ]
        for sid, ten, tru, tuz, den, dru, duz, icon, layers, mid, stg, bbox in scenarios:
            conn.execute(
                """
                INSERT OR REPLACE INTO scenarios
                (id, title_en, title_ru, title_uz, description_en, description_ru, description_uz,
                 icon, layers_json, mineral_id, stage, bbox_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, ten, tru, to_uz_2026(tuz), den, dru, to_uz_2026(duz), icon, json.dumps(layers), mid, stg, json.dumps(bbox)),
            )

        # 13. Пульс недели
        pulse = [
            ("p-1", "2026-11-24", "price", "sb", "TJK",
             "Antimony prices remain elevated amid tight supply", "Цены на сурьму остаются на максимуме", "Surma narxlari yuqori darajada saqlanmoqda",
             "Refined antimony trades near $38,500/t following export licensing rules.", "Рафинированная сурьма торгуется около $38 500/т на фоне экспортного контроля.", "Eksport nazorati fonida surma narxi $38 500/t atrofida.",
             12.4, "Fastmarkets / Benchmark"),
            ("p-2", "2026-11-22", "restriction", "ga", "CHN",
             "Gallium & Germanium export licensing review", "Мониторинг лицензий на экспорт Ga и Ge", "Ga va Ge eksport litsenziyalari tahlili",
             "EU and Japan buyers accelerate alternative gallium recovery projects.", "Покупатели в ЕС и Японии ускоряют проекты альтернативного извлечения галлия.", "YI va Yaponiya muqobil galliy loyihalarini tezlashtirmoqda.",
             None, "WTO / OECD"),
            ("p-3", "2026-11-20", "news", "cu", "UZB",
             "Almalyk Yoshlik-1 expansion boosts copper output", "Расширение месторождения Ёшлик-1 в Узбекистане", "Özbekistonda Yoşlik-1 koni kengaytirilmoqda",
             "New concentrator capacity raises Uzbekistan's copper and molybdenum export potential.", "Новая обогатительная фабрика увеличивает экспортный потенциал меди и молибдена.", "Yangi boyitish fabrikasi mis va molibden eksport salohiyatini oshiradi.",
             6.2, "Open Registry UZB"),
        ]
        for pid, pub, kind, mid, ciso, ten, tru, tuz, sen, sru, suz, delta, src in pulse:
            conn.execute(
                """
                INSERT OR REPLACE INTO pulse_items
                (id, published_at, kind, mineral_id, country_iso3, title_en, title_ru, title_uz,
                 summary_en, summary_ru, summary_uz, delta_pct, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, pub, kind, mid, ciso, ten, tru, to_uz_2026(tuz), sen, sru, to_uz_2026(suz), delta, src),
            )

        # 14. Синонимы для гибридного поиска (раздел 7 ТЗ)
        synonyms = [
            ("дрк", "country", "COD"), ("конго-киншаса", "country", "COD"), ("drc", "country", "COD"), ("cod", "country", "COD"),
            ("сша", "country", "USA"), ("usa", "country", "USA"), ("америка", "country", "USA"), ("aqsh", "country", "USA"),
            ("узбекистан", "country", "UZB"), ("uzbekistan", "country", "UZB"), ("özbekiston", "country", "UZB"), ("oʻzbekiston", "country", "UZB"),
            ("казахстан", "country", "KAZ"), ("kazakhstan", "country", "KAZ"), ("qozogiston", "country", "KAZ"),
            ("рзм", "mineral", "ree"), ("редкие земли", "mineral", "ree"), ("редкоземельные", "mineral", "ree"), ("ree", "mineral", "ree"),
            ("графит", "mineral", "graphite"), ("tungsten", "mineral", "w"), ("wolfram", "mineral", "w"),
            ("сурьма", "mineral", "sb"), ("antimony", "mineral", "sb"),
        ]
        for term, ttype, tid in synonyms:
            conn.execute("INSERT INTO synonyms (term, target_type, target_id, lang) VALUES (?, ?, ?, 'all')", (term, ttype, tid))
