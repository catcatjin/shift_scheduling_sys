# backend/demo_data.py
# 12 名護理師示範偏好資料
# hard/soft 格式與 /confirm ConfirmRequest 相同：
#   hard: [{"day": 0-30|null, "shift": "M/A/N"|null, "type": "unavailable", "note": "..."}]
#   soft: [{"day": 0-30|null, "shift": "M/A/N/O"|null, "weight": 1-5, "note": "..."}]
# day: 以 period 起始日（2026-03-01）為 day 0 的 calendar day index，null=每天
# 對應關係（2026-03-01 = day 0, 週日）：
#   週五 (Fri): day 5, 12, 19, 26  (3/6, 3/13, 3/20, 3/27)
#   週六 (Sat): day 6, 13, 20, 27  (3/7, 3/14, 3/21, 3/28)
#   週日 (Sun): day 0, 7, 14, 21, 28 (3/1, 3/8, 3/15, 3/22, 3/29)
#   週三 (Wed): day 3, 10, 17, 24  (3/4, 3/11, 3/18, 3/25)
#   週一 (Mon): day 1, 8, 15, 22, 29 (3/2, 3/9, 3/16, 3/23, 3/30)
#   週二 (Tue): day 2, 9, 16, 23, 30 (3/3, 3/10, 3/17, 3/24, 3/31)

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
        # 週五夜班不可排：3/6, 3/13, 3/20, 3/27 = day 5, 12, 19, 26
        "hard": [
            {"day": 5,  "shift": "N", "type": "unavailable", "note": "3/6 週五不排夜班"},
            {"day": 12, "shift": "N", "type": "unavailable", "note": "3/13 週五不排夜班"},
            {"day": 19, "shift": "N", "type": "unavailable", "note": "3/20 週五不排夜班"},
            {"day": 26, "shift": "N", "type": "unavailable", "note": "3/27 週五不排夜班"},
        ],
        "soft": [],
        "original_text": "週五不能上夜班",
    },
    {
        "employee_id": "nurse_04",
        "hard": [],
        # 週六偏好休假：3/7, 3/14, 3/21, 3/28 = day 6, 13, 20, 27
        "soft": [
            {"day": 6,  "shift": "O", "weight": 2, "note": "3/7 希望週六休"},
            {"day": 13, "shift": "O", "weight": 2, "note": "3/14 希望週六休"},
            {"day": 20, "shift": "O", "weight": 2, "note": "3/21 希望週六休"},
            {"day": 27, "shift": "O", "weight": 2, "note": "3/28 希望週六休"},
        ],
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
        # 週末不可上班：
        #   週六 3/7, 3/14, 3/21, 3/28  = day 6, 13, 20, 27
        #   週日 3/1, 3/8, 3/15, 3/22, 3/29 = day 0, 7, 14, 21, 28
        "hard": [
            {"day": 6,  "shift": None, "type": "unavailable", "note": "3/7 週六不上班"},
            {"day": 13, "shift": None, "type": "unavailable", "note": "3/14 週六不上班"},
            {"day": 20, "shift": None, "type": "unavailable", "note": "3/21 週六不上班"},
            {"day": 27, "shift": None, "type": "unavailable", "note": "3/28 週六不上班"},
            {"day": 0,  "shift": None, "type": "unavailable", "note": "3/1 週日不上班"},
            {"day": 7,  "shift": None, "type": "unavailable", "note": "3/8 週日不上班"},
            {"day": 14, "shift": None, "type": "unavailable", "note": "3/15 週日不上班"},
            {"day": 21, "shift": None, "type": "unavailable", "note": "3/22 週日不上班"},
            {"day": 28, "shift": None, "type": "unavailable", "note": "3/29 週日不上班"},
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
        # 週三不可上班：3/4, 3/11, 3/18, 3/25 = day 3, 10, 17, 24
        "hard": [
            {"day": 3,  "shift": None, "type": "unavailable", "note": "3/4 週三不上班"},
            {"day": 10, "shift": None, "type": "unavailable", "note": "3/11 週三不上班"},
            {"day": 17, "shift": None, "type": "unavailable", "note": "3/18 週三不上班"},
            {"day": 24, "shift": None, "type": "unavailable", "note": "3/25 週三不上班"},
        ],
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
        # 週一週二夜班不可排：
        #   週一 3/2, 3/9, 3/16, 3/23, 3/30 = day 1, 8, 15, 22, 29
        #   週二 3/3, 3/10, 3/17, 3/24, 3/31 = day 2, 9, 16, 23, 30
        "hard": [
            {"day": 1,  "shift": "N", "type": "unavailable", "note": "3/2 週一不排夜班"},
            {"day": 8,  "shift": "N", "type": "unavailable", "note": "3/9 週一不排夜班"},
            {"day": 15, "shift": "N", "type": "unavailable", "note": "3/16 週一不排夜班"},
            {"day": 22, "shift": "N", "type": "unavailable", "note": "3/23 週一不排夜班"},
            {"day": 29, "shift": "N", "type": "unavailable", "note": "3/30 週一不排夜班"},
            {"day": 2,  "shift": "N", "type": "unavailable", "note": "3/3 週二不排夜班"},
            {"day": 9,  "shift": "N", "type": "unavailable", "note": "3/10 週二不排夜班"},
            {"day": 16, "shift": "N", "type": "unavailable", "note": "3/17 週二不排夜班"},
            {"day": 23, "shift": "N", "type": "unavailable", "note": "3/24 週二不排夜班"},
            {"day": 30, "shift": "N", "type": "unavailable", "note": "3/31 週二不排夜班"},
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
