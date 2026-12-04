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


def clean_display_hotel(group: list[dict], primary: dict) -> tuple[str, list[str]]:
    raw_hotels = []
    for it in group:
        h = (it.get("hotel") or "").strip()
        if h and h not in raw_hotels:
            raw_hotels.append(h)
    # Prefer cleaner concise hotel name (without verbose parenthetical notes)
    primary_h = (primary.get("hotel") or "").strip()
    primary_h = re.sub(r"\s*\(일정표상[^)]*\)", "", primary_h).strip()
    return primary_h or (raw_hotels[0] if raw_hotels else "구장 내 골프텔"), raw_hotels


def merge_group(group: list[dict]) -> dict:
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

    # Clean hotel & preserve source merge traceability
    clean_h, all_h = clean_display_hotel(group, base)
    base["hotel"] = clean_h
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

    merged = [merge_group(g) for g in groups.values()]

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
