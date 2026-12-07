import os
import re
import glob
import json
import random
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone
from bs4 import BeautifulSoup
from collections import Counter

CSV_FILE = "pension_history.csv"
PICKS_FILE = "pension_picks.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}
KST = timezone(timedelta(hours=9))
FIRST_DRAW = datetime(2020, 5, 7)


def calc_pension_date(drw_no):
    """연금복권720+ 1회차(2020-05-07) 기준 추첨일 계산"""
    return (FIRST_DRAW + timedelta(days=(int(drw_no) - 1) * 7)).strftime("%Y-%m-%d")


def get_max_valid_drw_no():
    """오늘(한국 시간) 기준으로 이미 추첨이 완료된 최신 회차 계산"""
    now_kst = datetime.now(KST).replace(tzinfo=None)
    days_diff = (now_kst - FIRST_DRAW).days
    return (days_diff // 7) + 1


def init_from_excel():
    excel_files = [f for f in glob.glob("*연금*.xlsx") + glob.glob("*연금*.xls")]
    if not excel_files:
        print("연금복권 엑셀 파일을 찾을 수 없습니다.")
        return pd.DataFrame()

    target_file = excel_files[0]
    print(f"연금복권 엑셀 읽는 중: {target_file}")
    raw_df = pd.read_excel(target_file, header=None, dtype=str)

    rows = []
    for _, row in raw_df.iterrows():
        if len(row) < 4:
            continue
        try:
            drw_no = int(str(row.iloc[1]).strip())
            jo = int(str(row.iloc[2]).strip())
            num_str = str(row.iloc[3]).strip().split(".")[0].zfill(6)
            if 1 <= drw_no <= 5000 and 1 <= jo <= 5 and len(num_str) == 6 and num_str.isdigit():
                rows.append({
                    "drwNo": drw_no,
                    "drwNoDate": calc_pension_date(drw_no),
                    "jo": jo,
                    "d1": int(num_str[0]), "d2": int(num_str[1]), "d3": int(num_str[2]),
                    "d4": int(num_str[3]), "d5": int(num_str[4]), "d6": int(num_str[5]),
                    "num_str": num_str,
                })
        except Exception:
            continue

    df = pd.DataFrame(rows).drop_duplicates(subset=["drwNo"]).sort_values("drwNo").reset_index(drop=True)
    df.to_csv(CSV_FILE, index=False)
    print(f"엑셀에서 연금복권 총 {len(df)}개 회차 초기 적재 완료 (최신: {df['drwNo'].max()}회)")
    return df


def parse_pension_from_text(text, drw_no):
    """텍스트에서 특정 회차 이후의 'X조 XXXXXX' 패턴 추출"""
    idx = text.find(f"{drw_no}회")
    if idx == -1:
        return None
    snippet = text[idx : idx + 600]
    m = re.search(r"([1-5])\s*조\s*([0-9])\s*([0-9])\s*([0-9])\s*([0-9])\s*([0-9])\s*([0-9])", snippet)
    if m:
        jo = int(m.group(1))
        num_str = "".join(m.groups()[1:])
        return {
            "drwNo": drw_no,
            "drwNoDate": calc_pension_date(drw_no),
            "jo": jo,
            "d1": int(num_str[0]), "d2": int(num_str[1]), "d3": int(num_str[2]),
            "d4": int(num_str[3]), "d5": int(num_str[4]), "d6": int(num_str[5]),
            "num_str": num_str,
        }
    return None


def fetch_latest_pension(drw_no):
    """1순위: 다음 검색, 2순위: 네이버 모바일 검색, 3순위: 동행복권"""
    sources = [
        ("다음 검색", f"https://search.daum.net/search?w=tot&q=연금복권+{drw_no}회+당첨번호"),
        ("네이버 모바일", f"https://m.search.naver.com/search.naver?query=연금복권+{drw_no}회+당첨번호"),
        ("동행복권", f"https://www.dhlottery.co.kr/gameResult.do?method=win720&Round={drw_no}"),
    ]

    for name, url in sources:
        try:
            res = requests.get(url, headers=HEADERS, timeout=10)
            if res.status_code != 200:
                print(f"[{name}] HTTP {res.status_code} ({drw_no}회)")
                continue
            soup = BeautifulSoup(res.text, "html.parser")
            text = soup.get_text(" ", strip=True)
            parsed = parse_pension_from_text(text, drw_no)
            if parsed:
                print(f"[{name}] {drw_no}회 조회 성공: {parsed['jo']}조 {parsed['num_str']}")
                return parsed
            else:
                print(f"[{name}] {drw_no}회 번호 패턴 미발견")
        except Exception as e:
            print(f"[{name}] 조회 실패({drw_no}회): {e}")

    return None


def update_history():
    df = pd.read_csv(CSV_FILE, dtype={"num_str": str}) if os.path.exists(CSV_FILE) else init_from_excel()
    if df.empty:
        return df

    max_valid = get_max_valid_drw_no()
    updated = False

    # 잘못 들어간 미래 회차(오늘 날짜 이후) 자동 삭제
    if int(df["drwNo"].max()) > max_valid:
        df = df[df["drwNo"] <= max_valid].reset_index(drop=True)
        updated = True
        print(f"미래 회차 데이터 정리 완료 (유효 최신 회차: {max_valid}회)")

    latest_saved = int(df["drwNo"].max())

    while latest_saved < max_valid:
        next_drw = latest_saved + 1
        new_row = fetch_latest_pension(next_drw)
        if not new_row:
            break
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        df = df.drop_duplicates(subset=["drwNo"]).sort_values("drwNo").reset_index(drop=True)
        latest_saved = next_drw
        updated = True
        print(f"연금복권 {next_drw}회차 업데이트 완료! ({new_row['jo']}조 {new_row['num_str']})")

    if updated:
        df.to_csv(CSV_FILE, index=False)
    else:
        print(f"연금복권 현재 최신 회차 유지 중 ({latest_saved}회)")
    return df


def generate_pension_picks(df):
    d_cols = ["d1", "d2", "d3", "d4", "d5", "d6"]

    jo_counts = Counter(df["jo"])
    jo_top = jo_counts.most_common(3)
    jo_nums, jo_weights = [x[0] for x in jo_top], [x[1] for x in jo_top]

    pos_top = []
    for col in d_cols:
        top4 = Counter(df[col]).most_common(4)
        pos_top.append(([x[0] for x in top4], [x[1] for x in top4]))

    sets_hot = []
    while len(sets_hot) < 3:
        jo = random.choices(jo_nums, weights=jo_weights, k=1)[0]
        digits = "".join(str(random.choices(n, weights=w, k=1)[0]) for n, w in pos_top)
        pick_str = f"{jo}조 {digits}"
        if pick_str not in sets_hot:
            sets_hot.append(pick_str)

    recent = df.tail(20)
    recent_jo = Counter(recent["jo"])
    cold_jos = sorted(range(1, 6), key=lambda x: recent_jo[x])[:3]

    pos_cold = []
    for col in d_cols:
        rc = Counter(recent[col])
        cold_digits = sorted(range(0, 10), key=lambda x: rc[x])[:4]
        pos_cold.append(cold_digits)

    sets_cold = []
    while len(sets_cold) < 2:
        jo = random.choice(cold_jos)
        digits = "".join(str(random.choice(c)) for c in pos_cold)
        pick_str = f"{jo}조 {digits}"
        if pick_str not in sets_cold:
            sets_cold.append(pick_str)

    latest = df.iloc[-1]
    latest_drw = int(latest["drwNo"])
    result = {
        "base_drwNo": latest_drw,
        "target_drwNo": latest_drw + 1,
        "latest_jo": int(latest["jo"]),
        "latest_num": str(latest["num_str"]).zfill(6),
        "sets": {
            "set_1_hot": sets_hot[0],
            "set_2_hot": sets_hot[1],
            "set_3_hot": sets_hot[2],
            "set_4_cold": sets_cold[0],
            "set_5_cold": sets_cold[1],
        },
    }

    with open(PICKS_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def send_kakao_memo(picks):
    rest_api_key = os.environ.get("KAKAO_REST_API_KEY")
    refresh_token = os.environ.get("KAKAO_REFRESH_TOKEN")
    dashboard_url = os.environ.get("DASHBOARD_URL") or "http://localhost:3000"

    if not rest_api_key or not refresh_token:
        print("카카오 API 키가 설정되지 않아 알림을 건너뜁니다.")
        return

    token_res = requests.post(
        "https://kauth.kakao.com/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": rest_api_key,
            "refresh_token": refresh_token,
        },
    ).json()

    access_token = token_res.get("access_token")
    if not access_token:
        print("카카오 토큰 갱신 실패:", token_res)
        return

    s = picks["sets"]
    msg = (
        f"💰 {picks['target_drwNo']}회 연금복권 추천\n"
        f"(직전 {picks['base_drwNo']}회: {picks['latest_jo']}조 {picks['latest_num']})\n"
        f"[최다출현]\n"
        f"1) {s['set_1_hot']}\n"
        f"2) {s['set_2_hot']}\n"
        f"3) {s['set_3_hot']}\n"
        f"[20주저출현]\n"
        f"4) {s['set_4_cold']}\n"
        f"5) {s['set_5_cold']}"
    )

    headers = {"Authorization": f"Bearer {access_token}"}
    template = {
        "object_type": "text",
        "text": msg,
        "link": {"web_url": dashboard_url, "mobile_web_url": dashboard_url},
        "button_title": "대시보드 보기",
    }
    send_res = requests.post(
        "https://kapi.kakao.com/v2/api/talk/memo/default/send",
        headers=headers,
        data={"template_object": json.dumps(template)},
    )
    print("카카오톡 발송 결과:", send_res.status_code, send_res.text)


if __name__ == "__main__":
    df_history = update_history()
    if not df_history.empty:
        weekly_picks = generate_pension_picks(df_history)
        send_kakao_memo(weekly_picks)
