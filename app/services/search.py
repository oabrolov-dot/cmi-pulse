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
    """Возвращает 0 для точного, 1 для подстроки, 2..3 для опечатки, None если не совпало."""
    if not query_norm or not target_norm:
        return None
    if query_norm == target_norm:
        return 0
    if query_norm in target_norm:
        return 1
    max_dist = 1 if len(query_norm) <= 5 else 2
    # Сравниваем со словами цели
    for word in target_norm.split():
        if abs(len(word) - len(query_norm)) <= max_dist:
            d = _levenshtein(query_norm, word)
            if d <= max_dist:
                return 2 + d
    return None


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
    if lang not in ("en", "ru", "uz"):
        lang = "ru"

    name_col = f"name_{lang}"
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
                "popular_countries": [{"iso3": c["iso3"], "name": c[name_col], "url": f"/{'' if lang=='en' else lang+'/'}country/{c['iso3']}"} for c in popular],
            }

        q_norm = normalize_uz_for_search(q_raw)
        tokens = [t for t in q_norm.split() if t]

        syn_country = {normalize_uz_for_search(s["term"]): s["target_id"] for s in syns if s["target_type"] == "country"}
        syn_mineral = {normalize_uz_for_search(s["term"]): s["target_id"] for s in syns if s["target_type"] == "mineral"}

        def match_country(tok: str, c: dict) -> Optional[int]:
            if tok == c["iso3"].lower() or tok == c["iso2"].lower():
                return 0
            if syn_country.get(tok) == c["iso3"]:
                return 0
            best = None
            for col in ("name_en", "name_ru", "name_uz"):
                m = _fuzzy_match(tok, normalize_uz_for_search(c[col]))
                if m is not None and (best is None or m < best):
                    best = m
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
                "title": {"en": "Central Asia (5 Countries) — Regional Profile", "ru": "Центральная Азия (5 стран) — Сводный профиль", "uz": "Markaziy Osiyo (5 mamlakat) — Hudud profili"}[lang],
                "subtitle": "UZB · KAZ · KGZ · TJK · TKM",
                "url": f"{prefix}/region/CA",
                "action_label": "Region",
                "score": 0,
                "importance": 100,
            })
        if q_norm in ("ес", "евросоюз", "eu", "european union", "yi"):
            intent_results.append({
                "type": "region",
                "id": "EU",
                "title": {"en": "European Union (27 Countries) — Regional Profile", "ru": "Европейский Союз (27 стран) — Сводный профиль", "uz": "Yevropa Ittifoqi (27 mamlakat) — Hudud profili"}[lang],
                "subtitle": "27 EU Member States",
                "url": f"{prefix}/region/EU",
                "action_label": "Region",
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
                            "title": f"{m[name_col]} — {('Trade' if lang=='en' else ('Торговля' if lang=='ru' else 'Savdo')) if is_trade_intent else ('Leaders' if lang=='en' else ('Лидеры' if lang=='ru' else 'Yetakchilar'))}",
                            "subtitle": f"{m['symbol']} · Map Analyze",
                            "url": f"{prefix}/?mineral={m['id']}&stage={st_target}&mode_ui=analyze",
                            "action_label": "Analyze",
                            "score": sm,
                            "importance": 50,
                        })

        # 1 & 3. Страны
        for c in countries:
            score = match_country(q_norm, c)
            if score is not None:
                item = {
                    "type": "country",
                    "id": c["iso3"],
                    "title": c[name_col],
                    "subtitle": f"{c['iso3']} · {c['region']}",
                    "url": f"{prefix}/country/{c['iso3']}",
                    "action_label": {"en": "Open profile", "ru": "Открыть профиль", "uz": "Profilni ochish"}[lang],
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
                        "title": f"{c[name_col]} → {m[name_col]}",
                        "subtitle": {"en": "mining, processing, export", "ru": "добыча, переработка, экспорт", "uz": "qazib olish, qayta ishlash, eksport"}[lang],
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
                    "title": f"{m[name_col]} ({m['symbol']})",
                    "subtitle": m[f"uses_{lang}"],
                    "url": f"{prefix}/mineral/{m['slug']}",
                    "score": sc,
                    "importance": 0,
                })

        # 5. Месторождения и заводы
        for d in deposits:
            sc = _fuzzy_match(q_norm, normalize_uz_for_search(d["name"]))
            if sc is not None:
                site_results.append({
                    "type": "deposit",
                    "id": d["id"],
                    "title": d["name"],
                    "subtitle": f"{d['country_iso3']} · {d['status']}",
                    "lat": d["lat"],
                    "lon": d["lon"],
                    "url": f"{prefix}/?lat={d['lat']}&lon={d['lon']}&zoom=6",
                    "score": sc,
                    "importance": 0,
                })
        for f in facilities:
            sc = _fuzzy_match(q_norm, normalize_uz_for_search(f["name"]))
            if sc is not None:
                site_results.append({
                    "type": "facility",
                    "id": f["id"],
                    "title": f["name"],
                    "subtitle": f"{f['country_iso3']} · {f['type']}",
                    "lat": f["lat"],
                    "lon": f["lon"],
                    "url": f"{prefix}/?lat={f['lat']}&lon={f['lon']}&zoom=6",
                    "score": sc,
                    "importance": 0,
                })

        for grp in (exact_countries, combo_results, partial_countries, mineral_results, site_results):
            grp.sort(key=lambda x: (x["score"], -x["importance"], x["title"]))

        results = intent_results + exact_countries + combo_results + partial_countries + mineral_results + site_results
        if not results:
            conn.execute("INSERT INTO search_misses (query, lang) VALUES (?, ?)", (q_raw, lang))
            popular = sorted(countries, key=lambda c: importance.get(c["iso3"], 0), reverse=True)[:3]
            return {
                "query": q_raw,
                "results": [],
                "popular_countries": [{"iso3": c["iso3"], "name": c[name_col], "url": f"{prefix}/country/{c['iso3']}"} for c in popular],
            }

        return {"query": q_raw, "results": results[:20], "popular_countries": []}
