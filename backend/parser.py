import json
from google import genai
from google.genai import types
from backend.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_TIMEOUT

SYSTEM_PROMPT = """你是護理排班助理，負責解析護理師的排班偏好。

班別代碼：M=早班、A=午班、N=夜班、O=休假
星期對應：0=週一、1=週二、2=週三、3=週四、4=週五、5=週六、6=週日
weight 範圍：1（輕微偏好）到 5（強烈偏好）

請將輸入解析為以下 JSON 格式（只回傳 JSON，不要其他文字）：
{
  "hard": [{"day": 整數或null, "shift": 班別代碼或null, "type": "unavailable", "note": "說明"}],
  "soft": [{"day": 整數或null, "shift": 班別代碼或null, "weight": 整數, "note": "說明"}],
  "uncertain": [{"raw": "原文", "reason": "不確定原因"}]
}

規則：
- 「不能上班」、「請假」、「有事」→ hard
- 「盡量」、「希望」、「偏好」→ soft
- 語意不明確 → uncertain（不要猜測）
- 「X後」代表「X的隔天起到週日」：週一後=週二到週日(1~6)、週二後=週三到週日(2~6)、週三後=週四到週日(3~6)、週四後=週五到週日(4~6)、週五後=週六到週日(5~6)
- 「X前」代表「週一到X的前一天」：週三前=週一到週二(0~1)、週五前=週一到週四(0~3)

範例 1
輸入：「我週三不能上班，其他時間盡量排早班」
輸出：{"hard": [{"day": 2, "shift": null, "type": "unavailable", "note": "週三不能上班"}], "soft": [{"day": null, "shift": "M", "weight": 2, "note": "盡量排早班"}], "uncertain": []}

範例 2
輸入：「週六週日不要排夜班，如果可以週五休」
輸出：{"hard": [{"day": 5, "shift": "N", "type": "unavailable", "note": "週六不排夜班"}, {"day": 6, "shift": "N", "type": "unavailable", "note": "週日不排夜班"}], "soft": [], "uncertain": [{"raw": "如果可以週五休", "reason": "語意模糊，不確定是硬性還是偏好"}]}

範例 3
輸入：「我這週請假」
輸出：{"hard": [{"day": null, "shift": null, "type": "unavailable", "note": "整週請假"}], "soft": [], "uncertain": []}

範例 4
輸入：「週三後不上班」
輸出：{"hard": [{"day": 3, "shift": null, "type": "unavailable", "note": "週四不上班"}, {"day": 4, "shift": null, "type": "unavailable", "note": "週五不上班"}, {"day": 5, "shift": null, "type": "unavailable", "note": "週六不上班"}, {"day": 6, "shift": null, "type": "unavailable", "note": "週日不上班"}], "soft": [], "uncertain": []}

範例 5
輸入：「週五前都可以上班，週末不行」
輸出：{"hard": [{"day": 5, "shift": null, "type": "unavailable", "note": "週六不上班"}, {"day": 6, "shift": null, "type": "unavailable", "note": "週日不上班"}], "soft": [], "uncertain": []}"""


def _week_to_date_range(week: str) -> str:
    """將 ISO 週（如 2026-W14）展開為實際日期範圍字串"""
    from datetime import datetime, timedelta
    year, w = week.split("-W")
    monday = datetime.strptime(f"{year}-W{w}-1", "%Y-W%W-%w")
    sunday = monday + timedelta(days=6)
    today = datetime.now().strftime("%Y年%m月%d日")
    return (
        f"排班週次：{week}\n"
        f"本週日期範圍：{monday.strftime('%Y年%m月%d日')}（週一）"
        f"～ {sunday.strftime('%Y年%m月%d日')}（週日）\n"
        f"今天日期：{today}"
    )


def _call_llm(text: str, week_context: str) -> dict:
    """呼叫 Gemini API，回傳解析結果 dict"""
    client = genai.Client(api_key=GEMINI_API_KEY)
    user_message = f"{week_context}\n\n護理師輸入：{text}"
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


def parse_preference(employee_id: str, week: str, text: str) -> dict:
    """
    解析護理師自然語言輸入。
    失敗時回傳 uncertain，不拋出例外。
    """
    base = {
        "employee_id": employee_id,
        "week": week,
        "hard": [],
        "soft": [],
        "uncertain": [],
    }
    try:
        week_context = _week_to_date_range(week)
        result = _call_llm(text, week_context)
        base["hard"] = result.get("hard", [])
        base["soft"] = result.get("soft", [])
        base["uncertain"] = result.get("uncertain", [])
    except Exception as e:
        base["uncertain"] = [{"raw": text, "reason": f"解析失敗：{str(e)}"}]
    return base
