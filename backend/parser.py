import json
from google import genai
from google.genai import types
from backend.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_TIMEOUT

SYSTEM_PROMPT = """你是護理排班助理，負責解析護理師的排班偏好。

班別代碼：M=早班、A=午班、N=夜班、O=休假
weight 範圍：1（輕微偏好）到 5（強烈偏好）

請將輸入解析為以下 JSON 格式（只回傳 JSON，不要其他文字）：
{
  "hard": [{"day": 整數或null, "shift": 班別代碼或null, "type": "unavailable", "note": "說明"}],
  "soft": [{"day": 整數或null, "shift": 班別代碼或null, "weight": 整數, "note": "說明"}],
  "uncertain": [{"raw": "原文", "reason": "不確定原因"}]
}

欄位說明：
- day: calendar day index（排班期間第幾天，0-based，參考 period_context 中的索引對照表），null 表示整個排班期間都套用

規則：
- 「不能上班」、「請假」、「有事」→ hard
- 「盡量」、「希望」、「偏好」→ soft（weight 預設 2）
- 「其他」、「其餘時間」、「剩下的」→ 搭配班別代碼，使用 day=null 的 soft（weight 預設 2）
- 直接說「排某班」（例：「其他晚班」、「其他早班」）→ soft，day=null
- 語意不明確 → uncertain（不要猜測）
- 護理師若說「週三」、「週五」等星期敘述，無法確定是排班期間第幾天 → 列為 uncertain，請改說具體日期（如「3月5日」）
- 計算 day 值時，請參考 period_context 中的 day 索引對照表，找出對應日期的 day 編號

範例 1
輸入：「3月5日不能上班，其他時間盡量排早班」（假設 3月5日 = day 4）
輸出：{"hard": [{"day": 4, "shift": null, "type": "unavailable", "note": "3月5日不能上班"}], "soft": [{"day": null, "shift": "M", "weight": 2, "note": "盡量排早班"}], "uncertain": []}

範例 1b
輸入：「day 1到5休假，其他晚班」
輸出：{"hard": [{"day": 1, "shift": null, "type": "unavailable", "note": "day1休假"}, {"day": 2, "shift": null, "type": "unavailable", "note": "day2休假"}, {"day": 3, "shift": null, "type": "unavailable", "note": "day3休假"}, {"day": 4, "shift": null, "type": "unavailable", "note": "day4休假"}, {"day": 5, "shift": null, "type": "unavailable", "note": "day5休假"}], "soft": [{"day": null, "shift": "N", "weight": 2, "note": "其他時間排晚班"}], "uncertain": []}

範例 2
輸入：「週六週日不要排夜班」
輸出：{"hard": [], "soft": [], "uncertain": [{"raw": "週六週日不要排夜班", "reason": "星期敘述無法確定是排班期間第幾天，請提供具體日期（如3月8日、3月9日）"}]}

範例 3
輸入：「我這個排班期間請假」
輸出：{"hard": [{"day": null, "shift": null, "type": "unavailable", "note": "整個排班期間請假"}], "soft": [], "uncertain": []}

範例 4
輸入：「3月10日之後不上班」（假設 3月10日 = day 9，排班期間共14天）
輸出：{"hard": [{"day": 10, "shift": null, "type": "unavailable", "note": "3月11日不上班"}, {"day": 11, "shift": null, "type": "unavailable", "note": "3月12日不上班"}, {"day": 12, "shift": null, "type": "unavailable", "note": "3月13日不上班"}, {"day": 13, "shift": null, "type": "unavailable", "note": "3月14日不上班"}], "soft": [], "uncertain": []}

範例 5
輸入：「週三不能上班」
輸出：{"hard": [], "soft": [], "uncertain": [{"raw": "週三不能上班", "reason": "星期敘述無法確定是排班期間第幾天，請提供具體日期"}]}"""


def _period_to_date_context(period: str) -> str:
    """將 period 字串展開為完整 calendar day 索引對照表，供 LLM 參考"""
    from datetime import datetime, timedelta
    # 星期標籤：Python weekday() 0=Monday...6=Sunday
    weekday_labels = ['週一', '週二', '週三', '週四', '週五', '週六', '週日']
    start_str, end_str = period.split("_")
    start = datetime.strptime(start_str, "%Y-%m-%d")
    end = datetime.strptime(end_str, "%Y-%m-%d")
    total_days = (end - start).days + 1

    # 建立逐日對照表
    lines = [f"排班期間：{period}（共 {total_days} 天）", "day 索引對照（完整列表）："]
    for i in range(total_days):
        date = start + timedelta(days=i)
        label = weekday_labels[date.weekday()]
        lines.append(f"  day {i} = {date.strftime('%Y-%m-%d')}（{label}）")

    return "\n".join(lines)


def _call_llm(text: str, period_context: str) -> dict:
    """呼叫 Gemini API，回傳解析結果 dict"""
    client = genai.Client(api_key=GEMINI_API_KEY)
    user_message = f"{period_context}\n\n護理師輸入：{text}"
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=user_message,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=512,
            http_options=types.HttpOptions(timeout=LLM_TIMEOUT * 1000),
        ),
    )
    raw = response.text.strip()
    # 移除 Gemini 有時回傳的 markdown code block
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


def parse_preference(employee_id: str, period: str, text: str) -> dict:
    """
    解析護理師自然語言輸入。
    失敗時回傳 uncertain，不拋出例外。
    """
    base = {
        "employee_id": employee_id,
        "period": period,
        "hard": [],
        "soft": [],
        "uncertain": [],
    }
    try:
        period_context = _period_to_date_context(period)
        result = _call_llm(text, period_context)
        base["hard"] = result.get("hard", [])
        base["soft"] = result.get("soft", [])
        base["uncertain"] = result.get("uncertain", [])
    except Exception as e:
        base["uncertain"] = [{"raw": text, "reason": f"解析失敗：{str(e)}"}]
    return base
