import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
DB_PATH = os.getenv("DB_PATH", "scheduling.db")
LLM_TIMEOUT = 30  # 秒
SOLVER_TIMEOUT = 60  # 秒（v2 提升至 60 秒）

# 班別索引定義（全系統一致）
SHIFT_NAMES = ["O", "M", "A", "N"]  # O=0, M=1, A=2, N=3
SHIFT_OFF = 0
SHIFT_MORNING = 1
SHIFT_AFTERNOON = 2
SHIFT_NIGHT = 3

# v2: 12 名護理師
EMPLOYEES = [
    "nurse_01", "nurse_02", "nurse_03", "nurse_04",
    "nurse_05", "nurse_06", "nurse_07", "nurse_08",
    "nurse_09", "nurse_10", "nurse_11", "nurse_12",
]

# v2: 對應 12 人規模的最低人力需求（每班）
# M:4 + A:3 + N:2 = 9 人工作，3 人可休假
MIN_STAFF = {
    SHIFT_MORNING:   4,
    SHIFT_AFTERNOON: 3,
    SHIFT_NIGHT:     2,
}
