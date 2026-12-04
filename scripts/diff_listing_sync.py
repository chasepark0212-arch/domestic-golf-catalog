#!/usr/bin/env python3
"""
국내 1박 2일 골프상품 증분 수집용 목록 비교(Diff) 스크립트.

사용법:
  python scripts/diff_listing_sync.py --listing <신규_목록_스캔.json> [--current data/products.json] [--out sync_plan.json]
  python scripts/diff_listing_sync.py --self-test

입력 목록 JSON 형식 (배열):
[
  {
    "source_site": "tourlinks" | "giantgolf",
    "product_id": "90",
    "region": "경기",
    "title": "여주 스카이밸리CC1박 2일 패키지",
    "price_min": 230000,
    "price_raw": "230,000원 ~",
    "thumbnail_url": "https://...",
    "detail_url": "https://..."
  }
]

출력(sync_plan.json):
- summary: 전체/신규/종료/변동/미변동/금지제외/리샷필요 건수 요약
- excluded_by_rules: 수집 금지 규칙(20만원 미만, 2인 단독, 버스모객, 3+1/특가, 노캐디, 단체 등)에 걸린 신규 항목
- need_detail_fetch: 상세페이지 진입이 필요한 항목 (new + price_or_title_changed)
- need_official_photo: 골프장·호텔 공식 홈페이지 사진 확보가 필요한 항목 (D-2026-12-02-02 준수, APPROVED_LOCKED 보호)
- removed: 기존 카탈로그에 있었으나 신규 목록에서 사라진 상품 목록
- unchanged_uids: 상세 재방문·사진 재수집 없이 기존 데이터/공식사진/소개문구를 100% 재사용할 UID 목록
"""

import argparse
import json
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CURRENT = os.path.join(BASE_DIR, "data", "products.json")
DEFAULT_IMAGE_MASTER = os.path.join(BASE_DIR, "data", "image_master.json")

FORBIDDEN_TITLE_PATTERNS = [
    ("BUS_GROUP", re.compile(r"버스\s*모객|\[버스모객\]|단체\s*모객|모객\s*출발", re.I)),
    ("TWO_PLAYER", re.compile(r"\[2인\s*단독\]|2인\s*단독|2인\s*전용|2인\s*출발", re.I)),
    ("PROMO_EVENT", re.compile(r"3\s*\+\s*1|2\s*\+\s*1|4\s*\+\s*1|1\s*\+\s*1|이벤트|프로모션|\[[^\]]*특가[^\]]*\]|그린피\s*면제|무료\s*증정", re.I)),
    ("NO_CADDIE", re.compile(r"노캐디|셀프\s*라운드|셀프\s*골프", re.I)),
    ("NON_1N2D", re.compile(r"2박\s*3일|3박\s*4일|당일|54홀|72홀|파크골프", re.I)),
    ("GROUP_ONLY", re.compile(r"8인\s*이상|12인\s*이상|2팀\s*이상|3팀\s*이상|30명\s*출발", re.I)),
    ("EXTERNAL_HOTEL", re.compile(r"외부\s*숙소|외부\s*호텔|시내\s*호텔|비즈니스\s*호텔|관광\s*호텔|어반스테이|켄싱턴|라한|신안비치|에어시티|에이본|로제니아|카세로지|마티에|용암온천|빨강치마|홈포레스트|이던스테이|가조아이|중흥골드스파|중흥스파골드|호텔더베이스", re.I)),
]


def norm_url(url):
    if not url:
        return ""
    return re.sub(r"(?<!:)//+", "/", str(url).strip())


def check_forbidden(item):
    reasons = []
    title = str(item.get("title") or "")
    hotel = str(item.get("hotel") or "")
    combined = f"{title} {hotel}".strip()
    price_min = item.get("price_min")
    if isinstance(price_min, (int, float)) and price_min < 200000:
        reasons.append(f"UNDER_200K({int(price_min)})")
    for code, pat in FORBIDDEN_TITLE_PATTERNS:
        if pat.search(combined):
            reasons.append(code)
    return reasons


def load_locked_keys(image_master_path):
    if not image_master_path or not os.path.exists(image_master_path):
        return set(), set()
    try:
        with open(image_master_path, "r", encoding="utf-8") as f:
            master = json.load(f)
    except Exception:
        return set(), set()
    entries = master.get("images", master) if isinstance(master, dict) else {}
    locked_paths = set()
    locked_uids = set()
    for k, v in (entries.items() if isinstance(entries, dict) else []):
        if isinstance(v, dict) and v.get("status") in ("APPROVED_LOCKED", "OFFICIAL_REPLACED"):
            if v.get("local_url"):
                locked_paths.add(v["local_url"])
            for uid in v.get("uids", []) or []:
                locked_uids.add(uid)
            locked_paths.add(k)
    return locked_paths, locked_uids


def compute_diff(current_items, scanned_items, image_master_path=None):
    curr_by_uid = {x["uid"]: x for x in current_items}
    locked_paths, locked_uids = load_locked_keys(image_master_path)
    seen_scanned = {}
    excluded_by_rules = []

    for raw in scanned_items:
        site = raw.get("source_site")
        pid = str(raw.get("product_id") or "").strip()
        uid = raw.get("uid") or f"{site}_{pid}"
        if not site or not pid:
            continue
        item = dict(raw)
        item["uid"] = uid

        # Check collection exclusion rules before accepting into sync queue
        reasons = check_forbidden(item)
        if reasons:
            excluded_by_rules.append({
                "uid": uid,
                "title": item.get("title"),
                "price_min": item.get("price_min"),
                "reasons": reasons,
            })
            continue

        seen_scanned[uid] = item

    new_items = []
    changed_items = []
    unchanged_uids = []
    need_official_photo = []
    locked_protected_count = 0

    for uid, sc in seen_scanned.items():
        if uid not in curr_by_uid:
            new_items.append(sc)
            need_official_photo.append({
                "uid": uid,
                "reason": "NEW_PRODUCT",
                "title": sc.get("title"),
                "region": sc.get("region"),
                "target_spec": "1200x750 WebP official golf course/hotel photo + semantic filename + descriptive alt",
            })
            continue

        cur = curr_by_uid[uid]
        changes = []

        if (sc.get("title") or "").strip() != (cur.get("title") or "").strip():
            changes.append(f"title: {cur.get('title')!r} -> {sc.get('title')!r}")

        cur_price = cur.get("price_min")
        sc_price = sc.get("price_min")
        if sc_price != cur_price:
            changes.append(f"price_min: {cur_price} -> {sc_price}")

        cur_local = str(cur.get("thumbnail_url") or "")
        is_locked = (uid in locked_uids) or (cur_local in locked_paths)
        is_seo_webp = cur_local.startswith("./assets/images/") and cur_local.endswith(".webp")

        if is_locked:
            locked_protected_count += 1
        elif not is_seo_webp:
            need_official_photo.append({
                "uid": uid,
                "reason": "UPGRADE_TO_OFFICIAL_WEBP_1200x750",
                "title": cur.get("title"),
                "region": cur.get("region"),
                "current_thumbnail": cur_local,
                "target_spec": "1200x750 WebP official golf course/hotel photo + semantic filename + descriptive alt",
            })

        if changes:
            changed_items.append({
                "uid": uid,
                "title": sc.get("title"),
                "detail_url": sc.get("detail_url") or cur.get("detail_url"),
                "changes": changes,
                "scanned": sc,
            })
        else:
            unchanged_uids.append(uid)

    removed_items = []
    for uid, cur in curr_by_uid.items():
        if uid not in seen_scanned:
            removed_items.append({
                "uid": uid,
                "source_name": cur.get("source_name"),
                "region": cur.get("region"),
                "title": cur.get("title"),
                "detail_url": cur.get("detail_url"),
            })

    need_detail_fetch = [
        {"uid": x["uid"], "action": "NEW", "title": x.get("title"), "detail_url": x.get("detail_url")}
        for x in new_items
    ] + [
        {"uid": x["uid"], "action": "UPDATE", "title": x.get("title"), "detail_url": x.get("detail_url"), "changes": x["changes"]}
        for x in changed_items
    ]

    return {
        "summary": {
            "current_count": len(current_items),
            "scanned_raw_count": len(scanned_items),
            "excluded_by_rules_count": len(excluded_by_rules),
            "new_count": len(new_items),
            "changed_count": len(changed_items),
            "removed_count": len(removed_items),
            "unchanged_reused_count": len(unchanged_uids),
            "need_detail_fetch_count": len(need_detail_fetch),
            "need_official_photo_count": len(need_official_photo),
            "locked_protected_count": locked_protected_count,
        },
        "excluded_by_rules": excluded_by_rules,
        "need_detail_fetch": need_detail_fetch,
        "need_official_photo": need_official_photo,
        "removed": removed_items,
        "unchanged_uids": unchanged_uids,
    }


def run_self_test(current_path):
    with open(current_path, "r", encoding="utf-8") as f:
        current = json.load(f)

    # Simulate a weekly listing scan:
    # - keep first N-1 items unchanged
    # - drop last item (simulate removed)
    # - change price on item[0]
    # - add 1 valid new item + 1 forbidden <200k item + 1 forbidden [버스모객] item
    simulated = []
    for idx, x in enumerate(current[:-1]):
        row = {
            "source_site": x["source_site"],
            "product_id": x["product_id"],
            "region": x["region"],
            "title": x["title"],
            "price_min": (x["price_min"] + 10000) if (idx == 0 and x["price_min"] is not None) else x["price_min"],
            "price_raw": x["price_raw"],
            "thumbnail_url": x.get("original_thumbnail_url") or x["thumbnail_url"],
            "detail_url": x["detail_url"],
        }
        simulated.append(row)

    simulated.extend([
        {
            "source_site": "giantgolf",
            "product_id": "999991",
            "region": "강원",
            "title": "테스트 신규명문CC 1박2일 골프패키지",
            "price_min": 320000,
            "price_raw": "320,000원~",
            "thumbnail_url": "https://example.com/new.jpg",
            "detail_url": "https://www.giantgolf.co.kr/goods/view/999991",
        },
        {
            "source_site": "giantgolf",
            "product_id": "999992",
            "region": "충청",
            "title": "[버스모객] 테스트 저가CC 1박2일",
            "price_min": 150000,
            "price_raw": "150,000원~",
            "thumbnail_url": "https://example.com/bus.jpg",
            "detail_url": "https://www.giantgolf.co.kr/goods/view/999992",
        },
    ])

    plan = compute_diff(current, simulated, image_master_path=DEFAULT_IMAGE_MASTER)
    s = plan["summary"]
    assert s["new_count"] == 1, s
    assert s["changed_count"] == 1, s
    assert s["removed_count"] == 1, s
    assert s["excluded_by_rules_count"] == 1, s
    assert s["unchanged_reused_count"] == len(current) - 2, s
    print("SELF_TEST_PASSED:", json.dumps(s, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="국내 1박 2일 골프상품 증분 수집 목록 비교(Diff) 스크립트")
    parser.add_argument("--listing", help="새로 스캔한 목록 JSON 파일 경로")
    parser.add_argument("--current", default=DEFAULT_CURRENT, help="기존 products.json 경로")
    parser.add_argument("--image-master", default=DEFAULT_IMAGE_MASTER, help="이미지 마스터(APPROVED_LOCKED) JSON 경로")
    parser.add_argument("--out", help="비교 결과 sync_plan.json 저장 경로")
    parser.add_argument("--self-test", action="store_true", help="현재 products.json 대상 자가 검증 실행")
    args = parser.parse_args()

    if args.self_test:
        run_self_test(args.current)
        return

    if not args.listing:
        parser.error("--listing 또는 --self-test 중 하나를 지정해 주세요.")

    with open(args.current, "r", encoding="utf-8") as f:
        current_items = json.load(f)
    with open(args.listing, "r", encoding="utf-8") as f:
        scanned_items = json.load(f)

    plan = compute_diff(current_items, scanned_items, image_master_path=args.image_master)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
    print(json.dumps(plan["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
