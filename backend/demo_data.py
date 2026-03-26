# backend/demo_data.py
# 12 名護理師示範偏好資料
# hard/soft 格式與 /confirm ConfirmRequest 相同：
#   hard: [{"day": 0-6|null, "shift": "M/A/N"|null, "type": "unavailable", "note": "..."}]
#   soft: [{"day": 0-6|null, "shift": "M/A/N/O"|null, "weight": 1-5, "note": "..."}]
# day: 0=週一 ... 6=週日，null=整週每天

DEMO_PREFERENCES = [
    {
        "employee_id": "nurse_01",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 3, "note": "偏好早班"}],
        "original_text": "我比較喜歡早班",
    },
    {
        "employee_id": "nurse_02",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 2, "note": "偏好早班"}],
        "original_text": "盡量排早班",
    },
    {
        "employee_id": "nurse_03",
        "hard": [{"day": 4, "shift": "N", "type": "unavailable", "note": "週五不排夜班"}],
        "soft": [],
        "original_text": "週五不能上夜班",
    },
    {
        "employee_id": "nurse_04",
        "hard": [],
        "soft": [{"day": 5, "shift": "O", "weight": 2, "note": "希望週六休"}],
        "original_text": "週六希望休息",
    },
    {
        "employee_id": "nurse_05",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "偏好午班"}],
        "original_text": "我偏好午班",
    },
    {
        "employee_id": "nurse_06",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 3, "note": "偏好夜班"}],
        "original_text": "我習慣上夜班",
    },
    {
        "employee_id": "nurse_07",
        "hard": [
            {"day": 5, "shift": None, "type": "unavailable", "note": "週六不上班"},
            {"day": 6, "shift": None, "type": "unavailable", "note": "週日不上班"},
        ],
        "soft": [],
        "original_text": "週末不能上班",
    },
    {
        "employee_id": "nurse_08",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 2, "note": "偏好夜班"}],
        "original_text": "我喜歡上夜班",
    },
    {
        "employee_id": "nurse_09",
        "hard": [{"day": 2, "shift": None, "type": "unavailable", "note": "週三不上班"}],
        "soft": [],
        "original_text": "週三不能上班",
    },
    {
        "employee_id": "nurse_10",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "偏好午班"}],
        "original_text": "我偏好午班",
    },
    {
        "employee_id": "nurse_11",
        "hard": [
            {"day": 0, "shift": "N", "type": "unavailable", "note": "週一不排夜班"},
            {"day": 1, "shift": "N", "type": "unavailable", "note": "週二不排夜班"},
        ],
        "soft": [],
        "original_text": "週一週二不要排夜班",
    },
    {
        "employee_id": "nurse_12",
        "hard": [],
        "soft": [],
        "original_text": "我都可以",
    },
]
