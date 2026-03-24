import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
DB_PATH = os.getenv("DB_PATH", "scheduling.db")
LLM_TIMEOUT = 30  # 秒
SOLVER_TIMEOUT = 30  # 秒

# 班別索引定義（全系統一致）
SHIFT_NAMES = ["O", "M", "A", "N"]  # O=0, M=1, A=2, N=3
SHIFT_OFF = 0
SHIFT_MORNING = 1
SHIFT_AFTERNOON = 2
SHIFT_NIGHT = 3

# MVP 固定人力需求（每班最低人數）
# 注意：合計需小於 EMPLOYEES 總數（5），預留休假彈性
# M=2, A=1, N=1 → 合計 4，每天至少 1 人可休假
MIN_STAFF = {
    SHIFT_MORNING: 2,
    SHIFT_AFTERNOON: 1,
    SHIFT_NIGHT: 1,
}

# MVP 固定測試員工
EMPLOYEES = ["nurse_01", "nurse_02", "nurse_03", "nurse_04", "nurse_05"]
