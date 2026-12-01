import os
import json
import random
import pandas as pd
import streamlit as st
from collections import Counter

st.set_page_config(page_title="로또 & 연금복권 자동 분석 대시보드", layout="wide")
st.title("🎱 로또 6/45 & 💰 연금복권 720+ 자동 분석 대시보드")

tab1, tab2 = st.tabs(["🎱 로또 6/45", "💰 연금복권 720+"])

# ==========================================
# 탭 1: 로또 6/45
# ==========================================
with tab1:
    df = pd.read_csv("lotto_history.csv")
    with open("weekly_picks.json", "r", encoding="utf-8") as f:
        picks = json.load(f)

    num_cols = ["n1", "n2", "n3", "n4", "n5", "n6"]
    latest = df.iloc[-1]
    st.subheader(f"🏆 최신 당첨 번호 ({int(latest['drwNo'])}회 | {latest['drwNoDate']})")
    cols = st.columns(7)
    for i, col_name in enumerate(num_cols):
        cols[i].metric(label=f"번호 {i+1}", value=int(latest[col_name]))
    cols[6].metric(label="보너스", value=int(latest["bonus"]))

    st.divider()

    st.subheader(f"🎯 {picks['target_drwNo']}회차 자동 추천 번호 5세트 (주간 고정)")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🔥 1~3세트: 역대 최다 출현 번호 기반")
        for idx, key in enumerate(["set_1_hot", "set_2_hot", "set_3_hot"], start=1):
            nums_str = "  ·  ".join(f"**{n}**" for n in picks["sets"][key])
            st.info(f"**세트 {idx}** : {nums_str}")
    with c2:
        st.markdown("#### ❄️ 4~5세트: 최근 20회차 미출현 번호 기반")
        for idx, key in enumerate(["set_4_cold", "set_5_cold"], start=4):
            nums_str = "  ·  ".join(f"**{n}**" for n in picks["sets"][key])
            st.success(f"**세트 {idx}** : {nums_str}")
        st.caption(f"최근 20회차 미출현 번호 목록: {picks['cold_pool_20']}")

    st.divider()

    st.subheader("🎰 로또 추가 번호 즉시 추출하기")
    opt_col1, opt_col2 = st.columns([2, 1])
    with opt_col1:
        mode = st.radio(
            "추출 기준 선택",
            ["🔥 역대 최다 출현 기반", "❄️ 최근 20회차 미출현 기반", "⚡ 혼합형 (최다출현 3 + 미출현 3)"],
            horizontal=True,
            key="lotto_mode",
        )
    with opt_col2:
        num_sets = st.slider("추가 추출할 세트 수", min_value=1, max_value=20, value=5, key="lotto_sets")

    if st.button("🎲 로또 번호 추가 생성하기", type="primary"):
        total_counts = Counter(df[num_cols].values.flatten())
        top_15 = total_counts.most_common(15)
        top_nums = [num for num, _ in top_15]
        top_weights = [cnt for _, cnt in top_15]

        recent_counts = Counter(df.tail(20)[num_cols].values.flatten())
        cold_nums = [n for n in range(1, 46) if recent_counts[n] == 0]
        pool_cold = list(cold_nums)
        if len(pool_cold) < 10:
            least_recent = sorted([n for n in range(1, 46) if n not in pool_cold], key=lambda x: recent_counts[x])
            pool_cold.extend(least_recent[: 10 - len(pool_cold)])

        extra_sets = []
        attempts = 0
        while len(extra_sets) < num_sets and attempts < 1000:
            attempts += 1
            if "최다 출현" in mode:
                pick = set()
                while len(pick) < 6:
                    pick.add(random.choices(top_nums, weights=top_weights, k=1)[0])
            elif "미출현" in mode:
                pick = set(random.sample(pool_cold, 6))
            else:
                pick = set()
                while len(pick) < 3:
                    pick.add(random.choices(top_nums, weights=top_weights, k=1)[0])
                remain_cold = [n for n in pool_cold if n not in pick]
                pick.update(random.sample(remain_cold, 3))

            sorted_pick = sorted(int(x) for x in pick)
            if sorted_pick not in extra_sets:
                extra_sets.append(sorted_pick)

        st.session_state["extra_sets"] = extra_sets
        st.session_state["extra_mode"] = mode

    if "extra_sets" in st.session_state:
        st.markdown(f"**✨ 생성 결과 ({st.session_state['extra_mode']} · {len(st.session_state['extra_sets'])}세트)**")
        copy_lines = []
        for idx, s in enumerate(st.session_state["extra_sets"], start=1):
            nums_str = "  ·  ".join(f"**{n}**" for n in s)
            st.write(f"추가 {idx:02d})  {nums_str}")
            copy_lines.append(f"{idx}) {', '.join(map(str, s))}")
        with st.expander("📋 카톡·메모장에 복사하기 편한 텍스트 보기"):
            st.code("\n".join(copy_lines), language="text")

    st.divider()
    st.subheader("📊 1회차 ~ 현재 번호별 누적 출현 빈도")
    counts = Counter(df[num_cols].values.flatten())
    freq_df = pd.DataFrame({"번호": range(1, 46), "출현 횟수": [counts[n] for n in range(1, 46)]}).set_index("번호")
    st.bar_chart(freq_df)

    st.subheader("📋 최근 10회차 당첨 이력")
    st.dataframe(df.tail(10).sort_values("drwNo", ascending=False), use_container_width=True, hide_index=True)

# ==========================================
# 탭 2: 연금복권 720+
# ==========================================
with tab2:
    if not os.path.exists("pension_history.csv") or not os.path.exists("pension_picks.json"):
        st.warning("아직 연금복권 데이터가 생성되지 않았습니다. GitHub Actions에서 'Weekly Pension 720+ Auto Update'를 1회 실행해 주세요.")
    else:
        p_df = pd.read_csv("pension_history.csv", dtype={"num_str": str})
        with open("pension_picks.json", "r", encoding="utf-8") as f:
            p_picks = json.load(f)

        d_cols = ["d1", "d2", "d3", "d4", "d5", "d6"]
        p_latest = p_df.iloc[-1]
        st.subheader(f"🏆 최신 1등 당첨 번호 ({int(p_latest['drwNo'])}회 | {p_latest['drwNoDate']})")
        p_cols = st.columns(7)
        p_cols[0].metric(label="조", value=f"{int(p_latest['jo'])}조")
        for i, col_name in enumerate(d_cols):
            p_cols[i + 1].metric(label=f"{i+1}번째 자리", value=int(p_latest[col_name]))

        st.divider()

        st.subheader(f"🎯 {p_picks['target_drwNo']}회차 자동 추천 번호 5세트 (주간 고정)")
        pc1, pc2 = st.columns(2)
        with pc1:
            st.markdown("#### 🔥 1~3세트: 역대 자리별 최다 출현 기반")
            for idx, key in enumerate(["set_1_hot", "set_2_hot", "set_3_hot"], start=1):
                st.info(f"**세트 {idx}** : **{p_picks['sets'][key]}**")
        with pc2:
            st.markdown("#### ❄️ 4~5세트: 최근 20회차 자리별 저출현 기반")
            for idx, key in enumerate(["set_4_cold", "set_5_cold"], start=4):
                st.success(f"**세트 {idx}** : **{p_picks['sets'][key]}**")

        st.divider()

        st.subheader("🎰 연금복권 추가 번호 즉시 추출하기")
        p_opt1, p_opt2 = st.columns([2, 1])
        with p_opt1:
            p_mode = st.radio(
                "추출 기준 선택",
                ["🔥 역대 자리별 최다 출현", "❄️ 최근 20회차 저출현", "⚡ 혼합형 (최다+저출현)"],
                horizontal=True,
                key="pension_mode",
            )
        with p_opt2:
            p_num_sets = st.slider("추가 추출할 세트 수", min_value=1, max_value=20, value=5, key="pension_sets")

        if st.button("🎲 연금복권 번호 추가 생성하기", type="primary"):
            jo_top = Counter(p_df["jo"]).most_common(3)
            jo_n, jo_w = [x[0] for x in jo_top], [x[1] for x in jo_top]
            pos_top = [([x[0] for x in Counter(p_df[c]).most_common(4)], [x[1] for x in Counter(p_df[c]).most_common(4)]) for c in d_cols]

            recent = p_df.tail(20)
            cold_jos = sorted(range(1, 6), key=lambda x: Counter(recent["jo"])[x])[:3]
            pos_cold = [sorted(range(0, 10), key=lambda x: Counter(recent[c])[x])[:4] for c in d_cols]

            p_extra = []
            attempts = 0
            while len(p_extra) < p_num_sets and attempts < 1000:
                attempts += 1
                if "최다 출현" in p_mode:
                    jo = random.choices(jo_n, weights=jo_w, k=1)[0]
                    digits = "".join(str(random.choices(n, weights=w, k=1)[0]) for n, w in pos_top)
                elif "저출현" in p_mode:
                    jo = random.choice(cold_jos)
                    digits = "".join(str(random.choice(c)) for c in pos_cold)
                else:
                    jo = random.choice(range(1, 6))
                    digits = "".join(
                        str(random.choices(pos_top[i][0], weights=pos_top[i][1], k=1)[0]) if i % 2 == 0
                        else str(random.choice(pos_cold[i]))
                        for i in range(6)
                    )
                pick_str = f"{jo}조 {digits}"
                if pick_str not in p_extra:
                    p_extra.append(pick_str)

            st.session_state["p_extra"] = p_extra
            st.session_state["p_extra_mode"] = p_mode

        if "p_extra" in st.session_state:
            st.markdown(f"**✨ 생성 결과 ({st.session_state['p_extra_mode']} · {len(st.session_state['p_extra'])}세트)**")
            p_copy = []
            for idx, s in enumerate(st.session_state["p_extra"], start=1):
                st.write(f"추가 {idx:02d})  **{s}**")
                p_copy.append(f"{idx}) {s}")
            with st.expander("📋 카톡·메모장에 복사하기 편한 텍스트 보기"):
                st.code("\n".join(p_copy), language="text")

        st.divider()
        st.subheader("📊 조(1~5조)별 1등 누적 출현 빈도")
        jo_cnt = Counter(p_df["jo"])
        jo_freq = pd.DataFrame({"조": [f"{i}조" for i in range(1, 6)], "출현 횟수": [jo_cnt[i] for i in range(1, 6)]}).set_index("조")
        st.bar_chart(jo_freq)

        st.subheader("📋 최근 10회차 1등 당첨 이력")
        show_df = p_df[["drwNo", "drwNoDate", "jo", "num_str"]].tail(10).sort_values("drwNo", ascending=False)
        show_df.columns = ["회차", "추첨일", "조", "당첨번호"]
        st.dataframe(show_df, use_container_width=True, hide_index=True)
