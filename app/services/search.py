"""
Гибридный поиск с приоритетом страны (раздел 7 ТЗ):
1. Точное совпадение со страной (EN/RU/UZ, ISO2, ISO3, синонимы)
2. Комбинация страна + минерал ("Китай литий")
3. Частичное совпадение со страной
4. Минералы (название, символ, синонимы)
5. Месторождения и заводы
Поддержка опечаток (1 для <=5 букв, 2 для >5 букв) и узбекской орфографии 1995/2026/ASCII.
"""
from typing import Any, Dict, List, Optional
from app.db import db_session
from app.i18n import db_lang, tr_text
from app.i18n.uz_ortho import normalize_uz_for_search


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _fuzzy_match(query_norm: str, target_norm: str) -> Optional[int]:
    """Возвращает 0 для точного, 1 для начала слова, 2 для подстроки, 3+ для опечатки, None если не совпало."""
    if not query_norm or not target_norm:
        return None
    if query_norm == target_norm:
        return 0
    words = target_norm.split()
    if any(w.startswith(query_norm) for w in words):
        return 1
    if len(query_norm) >= 2 and query_norm in target_norm:
        return 2
    if len(query_norm) < 3:
        return None
    max_dist = 1 if len(query_norm) <= 5 else 2
    for word in words:
        if abs(len(word) - len(query_norm)) <= max_dist:
            d = _levenshtein(query_norm, word)
            if d <= max_dist:
                return 3 + d
    return None


REGION_LABELS = {
    "en": {"Central Asia": "Central Asia", "EU": "EU", "North America": "North America", "South America": "South America", "Asia": "Asia", "Europe": "Europe", "Africa": "Africa", "Sub-Saharan Africa": "Sub-Saharan Africa", "North Africa": "North Africa", "Eurasia": "Eurasia", "Middle East": "Middle East", "Oceania": "Oceania"},
    "ru": {"Central Asia": "Центральная Азия", "EU": "ЕС", "North America": "Северная Америка", "South America": "Южная Америка", "Asia": "Азия", "Europe": "Европа", "Africa": "Африка", "Sub-Saharan Africa": "Африка южнее Сахары", "North Africa": "Северная Африка", "Eurasia": "Евразия", "Middle East": "Ближний Восток", "Oceania": "Океания"},
    "uz": {"Central Asia": "Markaziy Osiyo", "EU": "YI", "North America": "Şimoliy Amerika", "South America": "Janubiy Amerika", "Asia": "Osiyo", "Europe": "Yevropa", "Africa": "Afrika", "Sub-Saharan Africa": "Sahroi Kabir janubi", "North Africa": "Şimoliy Afrika", "Eurasia": "Yevroosiyo", "Middle East": "Yaqin Şarq", "Oceania": "Okeaniya"},
}

SITE_ALIASES = {
    "алмалык": "almalyk",
    "олмалик": "almalyk",
    "калмакыр": "kalmakyr",
    "ёшлик": "yoshlik",
    "учкудук": "uchkuduk",
    "навои": "navoi",
    "жезказган": "zhezkazgan",
    "балхаш": "balkhash",
}


def _filter_mineral_ids_by_lists(conn, lists_param: str, mode: str) -> Optional[set]:
    if not lists_param:
        return None
    issuers = [x.strip().lower() for x in lists_param.split(",") if x.strip() in ("us", "eu", "iea", "ca")]
    if not issuers:
        return None
    sets = []
    for iss in issuers:
        rows = conn.execute(
            """
            SELECT DISTINCT cli.mineral_id FROM critical_list_item cli
            JOIN critical_list cl ON cl.id = cli.list_id
            WHERE cl.issuer = ?
            """,
            (iss,),
        ).fetchall()
        sets.append({r["mineral_id"] for r in rows})
    if not sets:
        return None
    if mode == "all":
        res = sets[0]
        for s in sets[1:]:
            res = res & s
        return res
    res = set()
    for s in sets:
        res |= s
    return res


def hybrid_search(query: str, lang: str = "ru", lists: str = "", mode: str = "any") -> Dict[str, Any]:
    q_raw = (query or "").strip()
    if lang not in ("en", "ru", "uz", "uz-cyrl"):
        lang = "ru"

    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        allowed_minerals = _filter_mineral_ids_by_lists(conn, lists, mode)
        countries = [dict(r) for r in conn.execute("SELECT * FROM countries").fetchall()]
        minerals = [dict(r) for r in conn.execute("SELECT * FROM minerals").fetchall()]
        if allowed_minerals is not None:
            minerals = [m for m in minerals if m["id"] in allowed_minerals]
        syns = [dict(r) for r in conn.execute("SELECT * FROM synonyms").fetchall()]
        deposits = [dict(r) for r in conn.execute("SELECT * FROM deposits").fetchall()]
        facilities = [dict(r) for r in conn.execute("SELECT * FROM facilities").fetchall()]

        # Значимость стран (суммарная макс. доля в мире)
        imp_rows = conn.execute(
            "SELECT country_iso3, COALESCE(MAX(share_pct), 0) AS imp FROM stage_stats GROUP BY country_iso3"
        ).fetchall()
        importance = {r["country_iso3"]: float(r["imp"]) for r in imp_rows}

        if not q_raw:
            popular = sorted(countries, key=lambda c: importance.get(c["iso3"], 0), reverse=True)[:3]
            return {
                "query": "",
                "results": [],
                "popular_countries": [{"iso3": c["iso3"], "name": tr_text(c[name_col], lang), "url": f"/{'' if lang=='en' else lang+'/'}country/{c['iso3']}"} for c in popular],
            }

        q_norm = normalize_uz_for_search(q_raw)
        if not any(ch.isalnum() for ch in q_norm):
            return {"query": q_raw, "results": [], "popular_countries": []}
        tokens = [t for t in q_norm.split() if t]

        syn_country = {normalize_uz_for_search(s["term"]): s["target_id"] for s in syns if s["target_type"] == "country"}
        syn_mineral = {normalize_uz_for_search(s["term"]): s["target_id"] for s in syns if s["target_type"] == "mineral"}

        def match_country(tok: str, c: dict) -> Optional[int]:
            if tok == c["iso3"].lower():
                return 0
            if syn_country.get(tok) == c["iso3"]:
                return 0
            if tok == c["iso2"].lower():
                return 1
            best = None
            for col in ("name_en", "name_ru", "name_uz"):
                m = _fuzzy_match(tok, normalize_uz_for_search(c[col]))
                if m is not None:
                    sc = 0 if m == 0 else m + 1
                    if best is None or sc < best:
                        best = sc
            return best

        def match_mineral(tok: str, m: dict) -> Optional[int]:
            if tok == m["symbol"].lower() or tok == m["id"].lower():
                return 0
            if syn_mineral.get(tok) == m["id"]:
                return 0
            best = None
            for col in ("name_en", "name_ru", "name_uz"):
                res = _fuzzy_match(tok, normalize_uz_for_search(m[col]))
                if res is not None and (best is None or res < best):
                    best = res
            return best

        prefix = "" if lang == "en" else f"/{lang}"
        exact_countries = []
        partial_countries = []
        combo_results = []
        intent_results = []
        mineral_results = []
        site_results = []

        # 0. Умные аналитические запросы (ChatOEC-style intents)
        if any(k in q_norm for k in ("центральная азия", "central asia", "markaziy osiyo")):
            intent_results.append({
                "type": "region",
                "id": "CA",
                "title": tr_text({"en": "Central Asia (5 Countries) — Regional Profile", "ru": "Центральная Азия (5 стран) — Сводный профиль", "uz": "Markaziy Osiyo (5 mamlakat) — Hudud profili"}[dl], lang),
                "subtitle": "UZB · KAZ · KGZ · TJK · TKM",
                "url": f"{prefix}/region/CA",
                "action_label": tr_text({"en": "Region", "ru": "Регион", "uz": "Hudud"}[dl], lang),
                "score": 0,
                "importance": 100,
            })
        if q_norm in ("ес", "евросоюз", "eu", "european union", "yi"):
            intent_results.append({
                "type": "region",
                "id": "EU",
                "title": tr_text({"en": "European Union (27 Countries) — Regional Profile", "ru": "Европейский Союз (27 стран) — Сводный профиль", "uz": "Yevropa Ittifoqi (27 mamlakat) — Hudud profili"}[dl], lang),
                "subtitle": "27 EU",
                "url": f"{prefix}/region/EU",
                "action_label": tr_text({"en": "Region", "ru": "Регион", "uz": "Hudud"}[dl], lang),
                "score": 0,
                "importance": 100,
            })
        is_trade_intent = any(k in tokens for k in ("импорт", "экспорт", "торговля", "import", "export", "trade", "savdo"))
        is_leader_intent = any(k in tokens for k in ("лидер", "топ", "leader", "top", "yetakchi"))
        if is_trade_intent or is_leader_intent:
            for t in tokens:
                for m in minerals:
                    sm = match_mineral(t, m)
                    if sm is not None and sm <= 1:
                        st_target = "trade" if is_trade_intent else "mining"
                        intent_results.append({
                            "type": "intent",
                            "id": f"intent:{m['id']}:{st_target}",
                            "title": f"{tr_text(m[name_col], lang)} — {('Trade' if dl=='en' else ('Торговля' if dl=='ru' else 'Savdo')) if is_trade_intent else ('Leaders' if dl=='en' else ('Лидеры' if dl=='ru' else 'Yetakchilar'))}",
                            "subtitle": f"{m['symbol']} · {tr_text({'en': 'Analyze', 'ru': 'Анализ', 'uz': 'Tahlil'}[dl], lang)}",
                            "url": f"{prefix}/?mineral={m['id']}&stage={st_target}&mode_ui=analyze",
                            "action_label": tr_text({"en": "Analyze", "ru": "Анализ", "uz": "Tahlil"}[dl], lang),
                            "score": sm,
                            "importance": 50,
                        })

        # 1 & 3. Страны
        reg_map = REGION_LABELS.get(dl, REGION_LABELS["ru"])
        for c in countries:
            score = match_country(q_norm, c)
            if score is not None:
                reg_disp = tr_text(reg_map.get(c["region"], c["region"]), lang)
                item = {
                    "type": "country",
                    "id": c["iso3"],
                    "title": tr_text(c[name_col], lang),
                    "subtitle": f"{c['iso3']} · {reg_disp}",
                    "url": f"{prefix}/country/{c['iso3']}",
                    "action_label": tr_text({"en": "Open profile", "ru": "Открыть профиль", "uz": "Profilni ochish"}[dl], lang),
                    "score": score,
                    "importance": importance.get(c["iso3"], 0),
                }
                if score == 0:
                    exact_countries.append(item)
                else:
                    partial_countries.append(item)

        # 2. Комбинация страна + минерал (например "Китай литий")
        if len(tokens) >= 2:
            matched_c = []
            matched_m = []
            for t in tokens:
                for c in countries:
                    sc = match_country(t, c)
                    if sc is not None and sc <= 2:
                        matched_c.append((sc, c))
                for m in minerals:
                    sm = match_mineral(t, m)
                    if sm is not None and sm <= 2:
                        matched_m.append((sm, m))
            seen_combo = set()
            for sc, c in matched_c:
                for sm, m in matched_m:
                    key = (c["iso3"], m["id"])
                    if key in seen_combo:
                        continue
                    seen_combo.add(key)
                    combo_results.append({
                        "type": "combo",
                        "id": f"{c['iso3']}:{m['id']}",
                        "country_iso3": c["iso3"],
                        "mineral_id": m["id"],
                        "title": f"{tr_text(c[name_col], lang)} → {tr_text(m[name_col], lang)}",
                        "subtitle": tr_text({"en": "mining, processing, export", "ru": "добыча, переработка, экспорт", "uz": "qazib olish, qayta ishlash, eksport"}[dl], lang),
                        "url": f"{prefix}/country/{c['iso3']}?mineral={m['id']}",
                        "score": sc + sm,
                        "importance": importance.get(c["iso3"], 0),
                    })

        # 4. Минералы
        for m in minerals:
            sc = match_mineral(q_norm, m)
            if sc is not None:
                mineral_results.append({
                    "type": "mineral",
                    "id": m["id"],
                    "symbol": m["symbol"],
                    "category": m["category"],
                    "title": f"{tr_text(m[name_col], lang)} ({m['symbol']})",
                    "subtitle": tr_text(m[f"uses_{dl}"], lang),
                    "url": f"{prefix}/mineral/{m['slug']}",
                    "score": sc,
                    "importance": 0,
                })

        # 5. Месторождения и заводы (с русскими/узбекскими алиасами)
        site_q = SITE_ALIASES.get(q_norm, q_norm)
        is_site_alias = q_norm in SITE_ALIASES
        status_labels = {
            "en": {"production": "production", "development": "development", "exploration": "exploration"},
            "ru": {"production": "добыча", "development": "разработка", "exploration": "разведка"},
            "uz": {"production": "qazib olish", "development": "özlashtirish", "exploration": "qidiruv"},
        }[dl]
        for d in deposits:
            target = normalize_uz_for_search(f"{d['name']} {d.get('operator', '')}")
            sc = _fuzzy_match(site_q, target)
            if sc is not None:
                site_results.append({
                    "type": "deposit",
                    "id": d["id"],
                    "title": d["name"],
                    "subtitle": f"{d['country_iso3']} · {tr_text(status_labels.get(d['status'], d['status']), lang)}",
                    "lat": d["lat"],
                    "lon": d["lon"],
                    "url": f"{prefix}/?lat={d['lat']}&lon={d['lon']}&zoom=6",
                    "action_label": tr_text({"en": "Deposit", "ru": "Объект", "uz": "Kon"}[dl], lang),
                    "score": sc,
                    "importance": 0,
                })
        for f in facilities:
            target = normalize_uz_for_search(f"{f['name']} {f.get('operator', '')}")
            sc = _fuzzy_match(site_q, target)
            if sc is not None:
                site_results.append({
                    "type": "facility",
                    "id": f["id"],
                    "title": f["name"],
                    "subtitle": f"{f['country_iso3']} · {f['type']}",
                    "lat": f["lat"],
                    "lon": f["lon"],
                    "url": f"{prefix}/?lat={f['lat']}&lon={f['lon']}&zoom=6",
                    "action_label": tr_text({"en": "Facility", "ru": "Завод", "uz": "Zavod"}[dl], lang),
                    "score": sc,
                    "importance": 0,
                })

        exact_minerals = [m for m in mineral_results if m["score"] == 0]
        other_minerals = [m for m in mineral_results if m["score"] > 0]
        for grp in (exact_minerals, exact_countries, combo_results, other_minerals, partial_countries, site_results):
            grp.sort(key=lambda x: (x["score"], -x["importance"], x["title"]))

        if is_site_alias and site_results:
            results = site_results + intent_results + exact_minerals + exact_countries + combo_results + other_minerals + partial_countries
        else:
            results = intent_results + exact_minerals + exact_countries + combo_results + other_minerals + partial_countries + site_results
        if not results:
            conn.execute("INSERT INTO search_misses (query, lang) VALUES (?, ?)", (q_raw, lang))
            popular = sorted(countries, key=lambda c: importance.get(c["iso3"], 0), reverse=True)[:3]
            return {
                "query": q_raw,
                "results": [],
                "popular_countries": [{"iso3": c["iso3"], "name": tr_text(c[name_col], lang), "url": f"{prefix}/country/{c['iso3']}"} for c in popular],
            }

        return {"query": q_raw, "results": results[:20], "popular_countries": []}
