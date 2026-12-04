import copy
import json
import re
from collections import defaultdict
from pathlib import Path

BASE = Path(r"c:\Users\chase\OneDrive\바탕 화면\골프어때 데이터수집\domestic-golf-catalog")
SRC_PATH = BASE / "data" / "products.json"
OUT_PATH = BASE / "data" / "myteegolf_products.json"


def norm_course(name: str) -> str:
    s = re.sub(r"\(.*?\)", "", str(name or ""))
    for token in [
        "골프앤리조트", "골프&리조트", "컨트리클럽", "골프클럽",
        "리조트", "CC", "GC", "cc", "gc", " ", "·", "-", "_",
    ]:
        s = s.replace(token, "")
    # Unify known regional/alias prefixes
    alias_map = {
        "여수경도": "세이지우드여수경도",
        "세이지우드경도": "세이지우드여수경도",
        "SG아름다운": "아름다운",
        "영종스카이72": "클럽72",
        "천안": "골프존카운티천안",
        "오션힐스": "오션힐스포항",
        "통영동원로얄": "동원로얄",
        "카운티선운": "골프존카운티선운",
        "강동디아너스": "블루원디아너스",
    }
    return alias_map.get(s, s).lower()


def fmt_man(won: int) -> str:
    man = won / 10000
    if abs(man - round(man)) < 1e-6:
        return f"{int(round(man))}만"
    return f"{round(man, 1)}만"


def pick_score(it: dict) -> tuple:
    dp = it.get("daily_prices") or {}
    open_cnt = sum(1 for v in dp.values() if v and v.get("s") == "open" and v.get("p"))
    prio_cnt = sum(1 for v in dp.values() if v and v.get("s") == "priority")
    pass_flag = 1 if it.get("d053_status") == "PASS" else 0
    has_price = 1 if it.get("price_min") is not None else 0
    cats = len(set(it.get("gallery_categories") or []))
    imgs = len(it.get("gallery_urls") or [])
    return (pass_flag, 1 if open_cnt > 0 else 0, open_cnt, prio_cnt, has_price, cats, imgs)


# Famous hotel/resort brands & 2-course stay disambiguation (A-plan hybrid rule, 2026-12-04 CEO approved)
BRAND_HOTEL_MAP = {
    ("더헤븐",): "더 헤븐 리조트",
    ("평창명문",): "알펜시아 홀리데이 인 콘도",
    ("알펜시아700",): "알펜시아 홀리데이 인 콘도",
    ("알펜시아", "알펜시아700"): "알펜시아 홀리데이 인 콘도",
    ("오크밸리",): "오크밸리 콘도",
    ("성문안", "오크밸리"): "오크밸리 콘도",
    ("샌드파인",): "라카이 샌드파인",
    ("휘닉스",): "휘닉스 콘도",
    ("웰리힐리",): "웰리힐리파크 콘도",
    ("버치힐", "용평"): "드래곤밸리호텔",
    ("하이원",): "하이원 팰리스호텔",
    ("세이지우드홍천",): "세이지우드 홍천",
    ("엘리시안강촌",): "엘리시안 강촌 리조트",
    ("오투",): "오투리조트",
    ("롯데스카이힐부여",): "롯데리조트 부여",
    ("일라이트",): "일라이트 호텔",
    ("메이플비치",): "메이플비치 호텔",
    ("마우나오션",): "경주 마우나오션 리조트",
    ("아난티남해",): "아난티 남해",
    ("사우스케이프", "아난티남해"): "아난티 남해",
    ("문경",): "문경새재리조트",
    ("보성",): "호텔 다향",
    ("디오션",): "디오션호텔",
    ("디오션", "세이지우드여수경도"): "디오션호텔",
    ("덕유산",): "무주덕유산리조트",
    ("세이지우드여수경도",): "세이지우드 여수경도",
    ("아난티제주",): "아난티 클럽 제주",
    ("사이프러스", "해비치"): "해비치호텔",
    ("테디밸리",): "머큐어 앰배서더 제주",
    # 2-course packages staying at one of the two courses' golftel
    ("오로라", "킹즈락"): "오로라CC 골프텔",
    ("마린", "오션힐스포항"): "오션힐스포항CC 골프텔",
    ("디오션", "파인힐스"): "파인힐스CC 골프텔",
    ("라헨느", "오라"): "라헨느CC 골프텔",
}


def clean_display_hotel(group: list[dict], primary: dict, course_key: tuple) -> tuple[str, str, list[str]]:
    raw_hotels = []
    for it in group:
        h = (it.get("hotel") or "").strip()
        if h and h not in raw_hotels:
            raw_hotels.append(h)
    official_h = (primary.get("hotel") or "").strip()
    official_h = re.sub(r"\s*\(일정표상[^)]*\)", "", official_h).strip()
    display_h = BRAND_HOTEL_MAP.get(course_key, "구장 내 골프텔")
    return display_h, official_h or display_h, raw_hotels


def merge_group(group: list[dict], course_key: tuple) -> dict:
    ranked = sorted(group, key=pick_score, reverse=True)
    base = copy.deepcopy(ranked[0])

    # Merge daily_prices across all sources in the group (open beats priority; lower price wins)
    merged_dp = {}
    latest_updated = base.get("daily_prices_updated_at") or ""
    for it in ranked:
        u = it.get("daily_prices_updated_at") or ""
        if u > latest_updated:
            latest_updated = u
        for dt, val in (it.get("daily_prices") or {}).items():
            if not val:
                continue
            cur = merged_dp.get(dt)
            if cur is None:
                merged_dp[dt] = copy.deepcopy(val)
            else:
                if val.get("s") == "open" and val.get("p"):
                    if cur.get("s") != "open" or not cur.get("p") or val["p"] < cur["p"]:
                        merged_dp[dt] = {
                            "p": int(val["p"]),
                            "s": "open",
                            "l": fmt_man(int(val["p"])),
                        }
                elif val.get("s") == "priority" and cur.get("s") not in ("open", "priority"):
                    merged_dp[dt] = copy.deepcopy(val)

    merged_dp = dict(sorted(merged_dp.items()))
    base["daily_prices"] = merged_dp
    if latest_updated:
        base["daily_prices_updated_at"] = latest_updated

    # Recompute lowest price from merged calendar or lowest non-null price_min in group
    open_prices = [v["p"] for v in merged_dp.values() if v.get("s") == "open" and v.get("p")]
    group_mins = [it["price_min"] for it in group if it.get("price_min") is not None]
    if open_prices and group_mins:
        best_min = min(min(open_prices), min(group_mins))
    elif open_prices:
        best_min = min(open_prices)
    elif group_mins:
        best_min = min(group_mins)
    else:
        best_min = None

    base["price_min"] = best_min
    base["price_raw"] = f"{best_min:,}원 ~" if best_min is not None else "별도 문의"

    # Merge onsite_fees if missing on primary
    if not base.get("onsite_fees"):
        for it in ranked[1:]:
            if it.get("onsite_fees"):
                base["onsite_fees"] = copy.deepcopy(it["onsite_fees"])
                base["onsite_fee_summary"] = it.get("onsite_fee_summary")
                break

    # Clean hotel (A-plan hybrid display name) & preserve official name + source traceability
    clean_h, official_h, all_h = clean_display_hotel(group, base, course_key)
    base["hotel"] = clean_h
    base["hotel_official"] = official_h
    if len(all_h) > 1:
        base["hotel_variants"] = all_h
    base["merged_sources"] = sorted(set(it["source_site"] for it in group))
    base["merged_uids"] = [it["uid"] for it in group]
    return base


def main():
    items = json.loads(SRC_PATH.read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for it in items:
        key = tuple(sorted(norm_course(c) for c in (it.get("golf_courses") or [it.get("title", "")])))
        groups[key].append(it)

    merged = [merge_group(g, k) for k, g in groups.items()]

    # Deduplicate representative thumbnails across all customer products
    # Process single-course products first so they claim their primary signature thumbnail,
    # then 2-course products pick a distinct unused course/clubhouse photo from their own gallery.
    merged.sort(key=lambda x: (len(x.get("golf_courses") or []), x.get("region", ""), x.get("title", "")))
    used_thumbs = set()
    reassigned = []
    for it in merged:
        th = it.get("thumbnail_url")
        if th not in used_thumbs:
            used_thumbs.add(th)
            continue

        # Need a distinct unused photo from gallery_urls (prefer course > clubhouse > golftel > facilities)
        urls = it.get("gallery_urls") or []
        cats = it.get("gallery_categories") or ["course"] * len(urls)
        alts = it.get("gallery_alts") or [it.get("title", "")] * len(urls)
        cat_priority = {"course": 0, "clubhouse": 1, "golftel": 2, "facilities": 3}

        candidates = []
        for idx, u in enumerate(urls):
            if u not in used_thumbs:
                c = cats[idx] if idx < len(cats) else "course"
                a = alts[idx] if idx < len(alts) else it.get("title", "")
                candidates.append((cat_priority.get(c, 9), idx, u, a))

        if candidates:
            candidates.sort()
            _, _, new_u, new_a = candidates[0]
            old_u = th
            it["thumbnail_url"] = new_u
            it["thumbnail_alt"] = new_a
            used_thumbs.add(new_u)
            reassigned.append((it["uid"], it["title"], old_u.split("/")[-1], new_u.split("/")[-1]))
        else:
            used_thumbs.add(th)

    # Sort nicely by region order + price
    region_idx = {"경기": 0, "강원": 1, "충청": 2, "경상": 3, "전라": 4, "제주": 5}
    merged.sort(key=lambda x: (region_idx.get(x.get("region"), 9), x.get("price_min") or 99999999, x.get("title", "")))

    OUT_PATH.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Audit summary
    thumb_counts = defaultdict(int)
    for it in merged:
        thumb_counts[it.get("thumbnail_url")] += 1
    dup_thumbs = {k: v for k, v in thumb_counts.items() if v > 1}
    with_cal = sum(1 for x in merged if x.get("daily_prices"))
    with_open = sum(1 for x in merged if any(v.get("s") == "open" for v in (x.get("daily_prices") or {}).values()))
    total_cells = sum(len(x.get("daily_prices") or {}) for x in merged)

    print(f"INPUT_SUPPLIER_RECORDS: {len(items)}")
    print(f"OUTPUT_CUSTOMER_UNIQUE: {len(merged)}")
    print(f"MERGED_DUPLICATES_REMOVED: {len(items) - len(merged)}")
    print(f"CALENDAR_WITH_DATA: {with_cal}/{len(merged)} (with_open_prices: {with_open}, total_cells: {total_cells})")
    print(f"THUMBNAILS_REASSIGNED: {len(reassigned)}")
    for r in reassigned:
        print("  REASSIGN:", r)
    print(f"REMAINING_DUP_THUMBS: {len(dup_thumbs)}")
    if dup_thumbs:
        print(" ", dup_thumbs)


if __name__ == "__main__":
    main()
