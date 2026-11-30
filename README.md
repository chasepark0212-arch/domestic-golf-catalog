# 국내 1박 2일 골프상품 카탈로그 (내부 참고용)

**투어링스(`tourlinks.co.kr`, PC 버전)**와 **자이언트골프(`giantgolf.co.kr`)**의 국내 6개 권역(경기·강원·충청·경상·전라·제주) **1박 2일 골프 패키지**를 전수 수집하여 날짜별 JSON/CSV 스냅샷과 정적 웹 카탈로그로 정리한 내부 참고용 저장소입니다. **(Private · 외부 배포 금지)**

---

## 1. 수집 개요
- **수집일:** `2026-11-30`
- **수집 대상 사이트:** `https://tourlinks.co.kr` (국내골프 `cate1=4261`), `https://www.giantgolf.co.kr` (국내골프 `/goods/lists/`)
- **총 수집 상품 수:** **`216개`** *(중복 `uid` 0건 · 수집 실패 0건 · 비-1박2일 제외 6건 별도 기록)*

| 권역 | 투어링스 (1박 2일) | 자이언트골프 (1박 2일) | 합계 | 비-1박2일 제외 건수 |
|---|---:|---:|---:|---|
| **경기** | 2 | 2 | 4 | 0 |
| **강원** | 12 | 29 | 41 | 0 |
| **충청** | 7 | 23 | 30 | 1건 *(자이언트골프 `26900` 2박3일)* |
| **경상** | 13 | 37 | 50 | 2건 *(자이언트골프 `18452`·`24774` 2박3일)* |
| **전라** | 23 | 43 | 66 | 0 |
| **제주** | 13 | 12 | 25 | 3건 *(투어링스 `706`·`850`·`862` 2박3일 3색)* |
| **합계** | **70** | **146** | **216** | **6건** *(목록 총 222건 − 비-1박2일 6건 = 216건)* |

---

## 2. D-053 스크리닝 요약 및 양사 중복 구장
1박 2일 상품은 삭제하지 않고 전량 보존한 상태에서, 화면에 확인된 객관적 사실 기준으로 `d053_status` 및 `d053_flags`를 자동 산출했습니다.

| 상태 (`d053_status`) | 투어링스 | 자이언트골프 | 합계 | 주요 사유 |
|---|---:|---:|---:|---|
| **D-053 통과 (`PASS`)** | 0 | 0 | **0** | 양사 모두 현장 필수비용(카트비·캐디피) 금액 미표기(`EXTRA_COST_AMOUNT_MISSING`) |
| **정보 보류 (`REVIEW_HOLD`)** | 30 | 22 | **52** | 핵심 조건(30만원 이상·동일구장 36홀·4인1팀·양일캐디) 충족하나 현장비용 금액/숙소명/객실배정 확인 필요 |
| **조건 미달 (`EXCLUDED`)** | 40 | 124 | **164** | 30만원 미만(133), 요금문의(18), 2색/상이구장(16), 2인 단독(12), 노캐디(5), 단체전용(3) 등 |
| **합계** | **70** | **146** | **216** | |

- **양사 중복 단일 골프장:** 총 **58개 구장**이 투어링스와 자이언트골프 양쪽에 모두 등록되어 있어 동일 구장 가격·숙소 조건 비교가 가능합니다.

---

## 3. 수집 방법 및 준수 사항
- Antigravity 내장 브라우저 **단일 탭**으로 PC 화면에 렌더링된 정보만 수집했습니다(투어링스 모바일 버전 미사용).
- `robots.txt` 확인 후 비허용 경로·회원/로그인 전용 페이지·PLK 회원가에는 일절 접근하지 않고 **비회원 1인 기본가**만 수집했습니다.
- 페이지 간 **3~6초 대기**, 권역 전환 시 **30초 휴식**, 사이트 전환 시 **60초 휴식** 규칙을 준수했습니다.
- 백엔드 API/XHR(`/overseas/AjaxDetailCalendar`, `/goods/get_lists`, `/api/` 등) 직접 호출 및 크롤러 스크립트를 일절 사용하지 않았습니다.
- 이미지는 다운로드·재업로드하지 않고 원본 URL만 기록했습니다(투어링스 썸네일 워터마크는 `image_notes`에 플래그 기록).

---

## 4. 저장소 구조 및 데이터 필드 설명
- `index.html` · `style.css` : 순수 HTML/CSS/Vanilla JS 정적 카탈로그 (권역 탭, 출처·가격대·D-053·캐디/인원 필터, 정렬, 실시간 검색, 스냅샷 날짜 선택, CSV 다운로드)
- `assets/fonts/` : 자체 호스팅 G마켓 산스(`Gmarket Sans`) WOFF2 웹폰트 (`Light` · `Medium` · `Bold`)
- `data/snapshots.json` : 날짜별 수집 스냅샷 목록 (최신순)
- `data/products.json` · `data/products.csv` : 최신 수집일 전체 데이터 (CSV는 Excel 호환 UTF-8 BOM)
- `data/history/YYYY-MM-DD/` : 날짜별 누적 스냅샷 JSON / CSV

| 필드명 | 타입 | 설명 |
|---|---|---|
| `uid` | `string` | 사이트+상품 복합 고유 ID (`tourlinks_378`, `giantgolf_641`) |
| `source_site` / `source_name` | `string` | 출처 코드(`tourlinks`/`giantgolf`) 및 한글명 |
| `product_id` | `string` | 상세 URL에서 추출한 사이트 내 고유 ID |
| `region` / `sub_region` | `string` / `string \| null` | 정규화 6개 권역명 및 세부 시/군명 |
| `title` | `string` | 사이트 표시 상품명 원문 |
| `golf_courses` / `same_course_both_days` | `string[]` / `boolean \| null` | 포함 골프장 목록 및 1·2일차 동일 구장 여부 |
| `rounds` / `duration` | `string \| null` / `string` | 홀/라운드 정보 및 기간(`1박 2일`) |
| `team_size` / `caddie_condition` | `string \| null` | 인원 조건 및 캐디 동반/노캐디 조건 |
| `hotel` / `room_assignment` | `string \| null` | 구체적 숙소명(일반 '숙소'만 표기 시 `null`) 및 객실 배정 |
| `price_min` / `price_raw` | `number \| null` / `string` | 비회원 1인 최저가(원화 정수) 및 원문 텍스트 |
| `departure_dates` | `string[] \| null` | 캘린더 연속 출발 가능 일자 (`YYYY-MM-DD`) |
| `includes` / `excludes` / `badges` | `string[]` | 포함사항, 불포함/현장추가비용, 상품 배지 |
| `d053_status` / `d053_flags` | `string` / `string[]` | D-053 스크리닝 상태(`PASS`/`REVIEW_HOLD`/`EXCLUDED`) 및 사유 코드 |
| `thumbnail_url` / `gallery_urls` / `detail_url` | `string` / `string[]` | 원본 썸네일·갤러리·상세 URL |
| `image_notes` / `collected_at` | `string \| null` / `string` | 이미지 비고(워터마크 등) 및 수집 시각(ISO 8601) |

---

## 5. 로컬 실행 방법
```bash
python -m http.server 4198
```
실행 후 브라우저에서 `http://127.0.0.1:4198/` 로 접속하면 카탈로그를 바로 열람할 수 있습니다.
