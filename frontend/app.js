// 班別顯示設定
const SHIFT_LABELS = { O: '休', M: '早', A: '午', N: '夜' };
const WEEKDAY_LABELS = ['一', '二', '三', '四', '五', '六', '日'];

let parsedResult = null;

// ---- 工具函式 ----
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

function getPeriod() {
  const s = document.getElementById('start-date').value;
  const e = document.getElementById('end-date').value;
  if (!s || !e) { alert('請選擇開始與結束日期'); return null; }
  if (s > e) { alert('開始日期不可晚於結束日期'); return null; }
  return `${s}_${e}`;
}

// ---- 工具：取得當前日期範圍的天數與起始日 ----
function getNumDaysAndStart() {
  const s = document.getElementById('start-date')?.value;
  const e = document.getElementById('end-date')?.value;
  if (!s || !e) return { numDays: 7, startDate: null };
  const start = new Date(s + 'T00:00:00');
  const end = new Date(e + 'T00:00:00');
  return { numDays: Math.round((end - start) / 86400000) + 1, startDate: s };
}

// ---- 初始化 ----
async function init() {
  // 偏好輸入頁：載入員工列表
  const sel = document.getElementById('employee-select');
  if (sel) {
    try {
      const res = await fetch('/employees');
      if (res.ok) {
        const { employees } = await res.json();
        employees.forEach(e => {
          const opt = document.createElement('option');
          opt.value = e;
          opt.textContent = e;
          sel.appendChild(opt);
        });
      }
    } catch (err) {
      console.error('無法載入員工列表：', err);
    }

    // 初始渲染：依目前表單填寫的日期範圍決定天數
    const { numDays, startDate } = getNumDaysAndStart();
    renderCalendar([], numDays, startDate);

    // 切換員工時完整清空 UI，避免看到上一人的資料
    sel.addEventListener('change', () => {
      parsedResult = null;
      document.getElementById('text-input').value = '';
      document.getElementById('parse-status').textContent = '';
      document.getElementById('confirm-btn').style.display = 'none';
      document.getElementById('constraints-list').innerHTML = '<p style="color:#999;font-size:0.85rem">解析後顯示於此</p>';
      document.getElementById('uncertain-list').innerHTML = '';
      const { numDays, startDate } = getNumDaysAndStart();
      renderCalendar([], numDays, startDate);
    });

    // 修改日期時重新渲染日曆格數
    document.getElementById('start-date')?.addEventListener('change', () => {
      const { numDays, startDate } = getNumDaysAndStart();
      renderCalendar([], numDays, startDate);
    });
    document.getElementById('end-date')?.addEventListener('change', () => {
      const { numDays, startDate } = getNumDaysAndStart();
      renderCalendar([], numDays, startDate);
    });
  }

  // 班表頁：自動載入規則約束、偏好格子與班表
  if (document.getElementById('schedule-table')) {
    loadConstraints();
    loadPreferences();
    loadSchedule();
  }
}

// ---- 日曆渲染（偏好輸入頁，依排班天數 N 格）----
// numDays: 排班天數；startDate: ISO 日期字串（如 "2026-03-01"）
function renderCalendar(hardDays, numDays, startDate) {
  const cal = document.getElementById('calendar');
  if (!cal) return;
  cal.querySelectorAll('.day-cell').forEach(c => c.remove());

  const total = numDays || 7;
  const start = startDate ? new Date(startDate + 'T00:00:00') : null;

  for (let d = 0; d < total; d++) {
    const cell = document.createElement('div');
    cell.className = 'day-cell shift-O';
    cell.id = `cell-${d}`;

    if (start) {
      // 計算該格對應的實際日期
      const dateObj = new Date(start.getTime() + d * 86400000);
      const month = dateObj.getMonth() + 1;
      const day = dateObj.getDate();
      // getDay() 回傳 0=日，1=一…6=六；轉換為陣列索引（0=一…6=日）
      const weekday = WEEKDAY_LABELS[dateObj.getDay() === 0 ? 6 : dateObj.getDay() - 1];
      cell.innerHTML = `<div class="cell-date">${month}/${day}</div><div class="cell-weekday">${weekday}</div><div class="cell-shift">休</div>`;
    } else {
      cell.textContent = '休';
    }

    if (hardDays.includes(d)) {
      cell.style.opacity = '0.5';
      cell.title = '硬約束：不可上班';
    }
    cal.appendChild(cell);
  }
}

function applyConstraintsToCalendar(result) {
  // 從 result.period 計算排班天數與起始日期
  let numDays = 7;
  let startDate = null;
  if (result.period) {
    const [startStr, endStr] = result.period.split('_');
    startDate = startStr;
    const start = new Date(startStr + 'T00:00:00');
    const end = new Date(endStr + 'T00:00:00');
    numDays = Math.round((end - start) / 86400000) + 1;
  }

  const hardDays = result.hard
    .filter(h => h.day !== null)
    .map(h => h.day);
  renderCalendar(hardDays, numDays, startDate);

  result.soft.forEach(s => {
    if (s.shift && s.day !== null) {
      const cell = document.getElementById(`cell-${s.day}`);
      if (cell) {
        // 支援含子元素（cell-shift）與純文字兩種格式
        const shiftDiv = cell.querySelector('.cell-shift') || cell;
        cell.className = `day-cell shift-${s.shift}`;
        shiftDiv.textContent = SHIFT_LABELS[s.shift];
      }
    } else if (s.shift && s.day === null) {
      // 套用到整個排班期間的每一天
      for (let d = 0; d < numDays; d++) {
        const cell = document.getElementById(`cell-${d}`);
        if (cell && !hardDays.includes(d)) {
          cell.className = `day-cell shift-${s.shift}`;
          const shiftDiv = cell.querySelector('.cell-shift') || cell;
          shiftDiv.textContent = SHIFT_LABELS[s.shift];
        }
      }
    }
  });
}

// ---- 解析 ----
async function handleParse() {
  const text = document.getElementById('text-input').value.trim();
  const employeeId = document.getElementById('employee-select').value;
  const period = getPeriod();
  if (!text) return;

  const statusEl = document.getElementById('parse-status');
  statusEl.textContent = '解析中…';

  try {
    const res = await fetch('/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: employeeId, period, text }),
    });
    if (!res.ok) {
      statusEl.textContent = `解析失敗（HTTP ${res.status}）`;
      return;
    }
    parsedResult = await res.json();
    statusEl.textContent = '解析完成';
    renderConstraints(parsedResult);
    applyConstraintsToCalendar(parsedResult);
    document.getElementById('confirm-btn').style.display = 'inline-block';
  } catch (err) {
    statusEl.textContent = '解析服務暫時無法使用，請稍後再試';
    console.error('parse error:', err);
  }
}

function renderConstraints(result) {
  const list = document.getElementById('constraints-list');
  list.innerHTML = '';

  result.hard.forEach(h => {
    const div = document.createElement('div');
    div.className = 'constraint-item hard';
    div.textContent = `[硬約束] ${h.note}`;
    list.appendChild(div);
  });

  result.soft.forEach(s => {
    const div = document.createElement('div');
    div.className = 'constraint-item soft';
    div.textContent = `[偏好] ${s.note}（強度 ${s.weight}）`;
    list.appendChild(div);
  });

  const uncertainList = document.getElementById('uncertain-list');
  uncertainList.innerHTML = '';
  result.uncertain.forEach(u => {
    const div = document.createElement('div');
    div.className = 'constraint-item uncertain';
    div.textContent = `[待確認] ${u.raw}（${u.reason}）`;
    uncertainList.appendChild(div);
  });
}

// ---- 送出確認 ----
async function handleConfirm() {
  if (!parsedResult) return;
  const employeeId = parsedResult.employee_id;
  const text = document.getElementById('text-input').value.trim();

  try {
    const res = await fetch('/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        employee_id: employeeId,
        period: parsedResult.period,
        hard: parsedResult.hard,
        soft: parsedResult.soft,
        original_text: text,
      }),
    });
    if (!res.ok) {
      alert(`送出失敗（HTTP ${res.status}）`);
      return;
    }
    alert('偏好已送出！');
    document.getElementById('confirm-btn').style.display = 'none';
    document.getElementById('parse-status').textContent = '已送出';
  } catch (err) {
    alert('送出失敗，請稍後再試');
    console.error('confirm error:', err);
  }
}

// ---- 班表頁 ----
async function loadSchedule() {
  const period = getPeriod();
  const tableEl = document.getElementById('schedule-table');
  if (!tableEl) return;

  // 先清空舊資料，避免切換 period 時顯示殘留內容
  tableEl.innerHTML = '<p style="color:#999">載入中…</p>';
  const gridEl = document.getElementById('preference-grid');
  if (gridEl) gridEl.innerHTML = '<p style="color:#999">載入中…</p>';

  try {
    const res = await fetch(`/schedule?period=${period}`);
    if (!res.ok) {
      tableEl.innerHTML = '<p>尚未排班，請先載入示範資料並按「開始排班」</p>';
    } else {
      const data = await res.json();
      renderSchedule(data);
    }
  } catch (err) {
    tableEl.innerHTML = '<p>無法載入班表，請確認伺服器狀態</p>';
    console.error('loadSchedule error:', err);
  }
  // 同步刷新偏好格子
  loadPreferences();
}

async function seedDemo() {
  const period = getPeriod();
  if (!period) return;
  try {
    const res = await fetch(`/seed-demo?period=${period}`, { method: 'POST' });
    if (!res.ok) {
      alert(`載入失敗（HTTP ${res.status}）`);
      return;
    }
    alert('示範資料已載入，可按「開始排班」');
    loadPreferences(); // 刷新偏好格子
  } catch (err) {
    alert('載入失敗，請確認伺服器狀態');
    console.error('seedDemo error:', err);
  }
}

async function triggerSolve() {
  const period = getPeriod();
  if (!period) return;
  const statusBadge = document.getElementById('status-badge');
  statusBadge.textContent = '排班中…';

  try {
    const res = await fetch(`/solve?period=${period}`, { method: 'POST' });
    if (!res.ok) {
      statusBadge.textContent = `排班失敗（HTTP ${res.status}）`;
      return;
    }
    const data = await res.json();
    statusBadge.textContent = `狀態：${data.status}`;

    if (data.status === 'infeasible') {
      const tableEl = document.getElementById('schedule-table');
      const conflicts = data.conflicts && data.conflicts.length > 0
        ? data.conflicts.join('；')
        : '請護理長放寬硬性限制後重試';
      tableEl.innerHTML = `<p style="color:#991b1b">無法排班：${escapeHtml(conflicts)}</p>`;
      return;
    }

    if (data.schedule && data.schedule.length > 0) {
      renderSchedule(data);
    } else {
      document.getElementById('schedule-table').innerHTML = '<p>排班結果為空</p>';
    }
    loadPreferences(); // 排班完成後刷新偏好格子
  } catch (err) {
    statusBadge.textContent = '排班失敗';
    console.error('triggerSolve error:', err);
  }
}

// ---- 班表渲染（護理師縱軸 × 日期橫軸）----
function renderSchedule(data) {
  const tableEl = document.getElementById('schedule-table');
  if (!tableEl) return;

  // 解析 period 產生日期標題列
  const period = data.period || getPeriod();
  const [startStr, endStr] = period.split('_');
  const start = new Date(startStr + 'T00:00:00');
  const end = new Date(endStr + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;

  // 建立日期標題陣列：["3/1 一", "3/2 二", ...]
  const dateHeaders = [];
  for (let i = 0; i < numDays; i++) {
    const d = new Date(start.getTime() + i * 86400000);
    const month = d.getMonth() + 1;
    const day = d.getDate();
    const weekday = WEEKDAY_LABELS[d.getDay() === 0 ? 6 : d.getDay() - 1];
    dateHeaders.push(`${month}/${day} ${weekday}`);
  }

  // 外層捲動容器
  const wrapper = document.createElement('div');
  wrapper.id = 'schedule-table-wrapper';
  wrapper.style.overflowX = 'auto';
  wrapper.style.maxWidth = '100%';

  const tbl = document.createElement('table');
  tbl.style.cssText = 'border-collapse:collapse;white-space:nowrap';

  // 表頭
  const thead = tbl.createTHead();
  const headerRow = thead.insertRow();

  const thName = document.createElement('th');
  thName.textContent = '護理師';
  thName.style.cssText = 'padding:6px 10px;background:#f0f0f0;border:1px solid #ccc;position:sticky;left:0;z-index:2';
  headerRow.appendChild(thName);

  dateHeaders.forEach(label => {
    const th = document.createElement('th');
    th.textContent = label;
    th.style.cssText = 'padding:4px 6px;background:#f0f0f0;border:1px solid #ccc;font-size:0.8rem;min-width:48px';
    headerRow.appendChild(th);
  });

  // 資料列
  const tbody = tbl.createTBody();
  (data.schedule || []).forEach(entry => {
    const row = tbody.insertRow();

    const tdName = row.insertCell();
    tdName.textContent = entry.employee_id;  // textContent 自動 escape
    tdName.style.cssText = 'padding:4px 10px;border:1px solid #ccc;font-weight:bold;background:#fff;position:sticky;left:0;z-index:1';

    (entry.days || []).forEach(shift => {
      const td = row.insertCell();
      td.textContent = SHIFT_LABELS[shift] || shift;  // textContent 自動 escape
      td.className = `day-cell shift-${shift}`;
      td.style.cssText = 'text-align:center;padding:4px 6px;border:1px solid #ccc';
    });
  });

  wrapper.appendChild(tbl);
  tableEl.innerHTML = '';
  tableEl.appendChild(wrapper);
}

// ---- 偏好格子 ----

// 從後端取得本期所有護理師偏好並渲染格子
async function loadPreferences() {
  const period = getPeriod();
  if (!period) return;
  try {
    const res = await fetch(`/preferences?period=${period}`);
    if (!res.ok) return;
    const allPrefs = await res.json();
    renderPreferenceGrid(allPrefs, period);
  } catch (err) {
    console.error('loadPreferences error:', err);
  }
}

// 將所有護理師偏好渲染成日期 × 護理師格子表格
function renderPreferenceGrid(allPrefs, period) {
  const gridEl = document.getElementById('preference-grid');
  if (!gridEl) return;

  const [startStr, endStr] = period.split('_');
  const start = new Date(startStr + 'T00:00:00');
  const end = new Date(endStr + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;

  // 建立日期標題（M/D 格式）
  const dateHeaders = [];
  for (let i = 0; i < numDays; i++) {
    const d = new Date(start.getTime() + i * 86400000);
    dateHeaders.push(`${d.getMonth()+1}/${d.getDate()}`);
  }

  // 外層橫向捲動容器
  const wrapper = document.createElement('div');
  wrapper.style.cssText = 'overflow-x:auto;max-width:100%';

  const tbl = document.createElement('table');
  tbl.style.cssText = 'border-collapse:collapse;white-space:nowrap';

  // 表頭列
  const thead = tbl.createTHead();
  const headerRow = thead.insertRow();
  const thName = document.createElement('th');
  thName.textContent = '護理師';
  thName.style.cssText = 'padding:4px 8px;background:#f0f0f0;border:1px solid #ccc;position:sticky;left:0;z-index:2';
  headerRow.appendChild(thName);
  dateHeaders.forEach(label => {
    const th = document.createElement('th');
    th.textContent = label;
    th.style.cssText = 'padding:2px 4px;background:#f0f0f0;border:1px solid #ccc;font-size:0.75rem;min-width:36px;text-align:center';
    headerRow.appendChild(th);
  });

  // 資料列：每位護理師一列
  const tbody = tbl.createTBody();
  // 強度數字對應圓圈符號
  const CIRCLES = ['①','②','③','④','⑤'];

  allPrefs.forEach(pref => {
    const row = tbody.insertRow();

    // 護理師名稱欄（固定在左側）
    const tdName = row.insertCell();
    tdName.textContent = pref.employee_id;
    tdName.style.cssText = 'padding:2px 8px;border:1px solid #ccc;font-size:0.8rem;font-weight:bold;background:#fff;position:sticky;left:0;z-index:1';

    // 每天一格
    for (let d = 0; d < numDays; d++) {
      const td = row.insertCell();
      td.style.cssText = 'text-align:center;padding:2px 4px;border:1px solid #ccc;font-size:0.8rem;cursor:pointer';

      // 硬約束優先顯示 ✕
      const hard = pref.hard.find(h => h.day === d || h.day === null);
      if (hard) {
        td.textContent = '✕';
        td.style.color = '#991b1b';
        td.style.background = '#fef2f2';
      } else {
        // 軟偏好：取同一天中強度最高者
        const softs = pref.soft.filter(s => s.day === d || s.day === null);
        if (softs.length > 0) {
          const best = softs.reduce((a, b) => (b.weight > a.weight ? b : a));
          const circle = CIRCLES[Math.min(best.weight - 1, 4)];
          td.textContent = `${SHIFT_LABELS[best.shift] || best.shift}${circle}`;
          td.style.color = '#1d4ed8';
          td.style.background = '#eff6ff';
        } else {
          td.textContent = '-';
          td.style.color = '#999';
        }
      }

      // 點擊開啟單格編輯器
      td.addEventListener('click', () => openCellEditor(pref.employee_id, d, pref, period));
    }

    tbody.appendChild(row);
  });

  wrapper.appendChild(tbl);
  gridEl.innerHTML = '';
  gridEl.appendChild(wrapper);
}

// 開啟浮動彈窗讓護理長編輯單格偏好
function openCellEditor(employeeId, dayIndex, pref, period) {
  // 移除已存在的彈窗
  document.getElementById('cell-editor-popup')?.remove();

  const popup = document.createElement('div');
  popup.id = 'cell-editor-popup';
  popup.style.cssText = 'position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);background:#fff;border:1px solid #ccc;border-radius:8px;padding:16px;z-index:100;box-shadow:0 4px 12px rgba(0,0,0,0.2);min-width:220px';

  // 計算日期標籤（M/D）
  const start = new Date(period.split('_')[0] + 'T00:00:00');
  const dateObj = new Date(start.getTime() + dayIndex * 86400000);
  const dateLabel = `${dateObj.getMonth()+1}/${dateObj.getDate()}`;

  popup.innerHTML = `
    <div style="font-weight:bold;margin-bottom:8px">${dateLabel} ${escapeHtml(employeeId)}</div>
    <label style="display:block;margin:4px 0"><input type="radio" name="pref-type" value="none" checked> 無偏好</label>
    <label style="display:block;margin:4px 0"><input type="radio" name="pref-type" value="M"> 偏好早班 強度 <select class="weight-sel"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option></select></label>
    <label style="display:block;margin:4px 0"><input type="radio" name="pref-type" value="A"> 偏好午班 強度 <select class="weight-sel"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option></select></label>
    <label style="display:block;margin:4px 0"><input type="radio" name="pref-type" value="N"> 偏好夜班 強度 <select class="weight-sel"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option></select></label>
    <label style="display:block;margin:4px 0"><input type="radio" name="pref-type" value="hard"> 整天不可上班</label>
    <div style="margin-top:12px;display:flex;gap:8px">
      <button id="cell-save-btn" style="flex:1;padding:6px;background:#2563eb;color:#fff;border:none;border-radius:4px;cursor:pointer">儲存</button>
      <button id="cell-cancel-btn" style="flex:1;padding:6px;background:#e5e7eb;border:none;border-radius:4px;cursor:pointer">取消</button>
    </div>
  `;
  document.body.appendChild(popup);

  document.getElementById('cell-cancel-btn').addEventListener('click', () => popup.remove());

  document.getElementById('cell-save-btn').addEventListener('click', async () => {
    const selected = popup.querySelector('input[name="pref-type"]:checked');
    if (!selected) return;
    const type = selected.value;
    const weightEl = selected.parentElement.querySelector('.weight-sel');
    const weight = weightEl ? parseInt(weightEl.value) : 3;

    await saveCellPref(employeeId, dayIndex, type, weight, period);
    popup.remove();
    await loadPreferences(); // 儲存後重新整理格子
  });
}

// 儲存單格偏好：取得現有資料 → 修改同天條目 → POST 回後端
async function saveCellPref(employeeId, dayIndex, type, weight, period) {
  // 步驟一：取得本期所有偏好
  const res = await fetch(`/preferences?period=${period}`);
  if (!res.ok) { alert('無法取得偏好資料'); return; }
  const allPrefs = await res.json();
  const current = allPrefs.find(p => p.employee_id === employeeId) || { hard: [], soft: [] };

  // 步驟二：移除同天條目
  let hard = current.hard.filter(h => h.day !== dayIndex);
  let soft = current.soft.filter(s => s.day !== dayIndex);

  // 步驟三：若設定軟偏好，檢查是否存在全域硬約束（day===null）衝突
  if (type !== 'none' && type !== 'hard') {
    const hasGlobalHard = hard.some(h => h.day === null);
    if (hasGlobalHard) {
      alert(`${employeeId} 有整週不可上班的全域約束，如需設定個別偏好，請先透過護理師輸入頁重新提交偏好。`);
      return;
    }
  }

  // 步驟四：加入新條目（無偏好則不加）
  if (type === 'hard') {
    hard.push({ day: dayIndex, shift: null, type: 'unavailable', note: `${dayIndex}日不可上班` });
  } else if (type !== 'none') {
    soft.push({ day: dayIndex, shift: type, weight, note: `${dayIndex}日偏好${SHIFT_LABELS[type]}班` });
  }

  // 步驟五：POST /confirm 寫回後端
  const confirmRes = await fetch('/confirm', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      employee_id: employeeId,
      period,
      hard,
      soft,
      original_text: current.original_text || '',
    }),
  });
  if (!confirmRes.ok) {
    alert(`儲存失敗（HTTP ${confirmRes.status}）`);
    return;
  }
}

// ---- 清除所有資料 ----

// 清除本期所有偏好與班表資料
async function clearAll() {
  const period = getPeriod();
  if (!period) return;
  if (!confirm('確定要清除所有資料（偏好與班表）嗎？')) return;
  try {
    const res = await fetch(`/clear?period=${period}`, { method: 'POST' });
    if (!res.ok) { alert('清除失敗'); return; }
    const data = await res.json();
    alert(`已清除：偏好 ${data.cleared_preferences} 筆，班表 ${data.cleared_schedules} 筆`);
    await loadPreferences(); // 格子重新整理（此時應為空）
    document.getElementById('schedule-table').innerHTML = '<p>尚未排班，請先載入示範資料並按「開始排班」</p>';
    document.getElementById('status-badge').textContent = '';
  } catch (err) {
    alert('清除失敗，請確認伺服器狀態');
    console.error('clearAll error:', err);
  }
}

init();

// ========== 規則約束面板 ==========

let _constraintsCache = [];  // 快取，供修改比對用

// 可調整規則中屬於勞基法規定者，key → 法條標籤
const LABOR_LAW_REFS = {
  max_consecutive_work:  '勞基法§36',
  max_consecutive_night: '勞基法§34',
  min_weekly_off:        '勞基法§36',
  max_weekly_night:      '勞基法§34',
};

/** 頁面載入時呼叫：取得規則並渲染面板 */
async function loadConstraints() {
  const res = await fetch('/constraints');
  _constraintsCache = await res.json();
  renderConstraintPanel(_constraintsCache);
}

/** 摺疊/展開面板 */
function toggleConstraintPanel() {
  const body = document.getElementById('constraint-body');
  const arrow = document.getElementById('constraint-summary');
  if (body.style.display === 'none') {
    body.style.display = '';
    arrow.textContent = arrow.textContent.replace('▶', '▼');
  } else {
    body.style.display = 'none';
    arrow.textContent = arrow.textContent.replace('▼', '▶');
  }
}

/** 渲染整個規則面板 */
function renderConstraintPanel(constraints) {
  const body = document.getElementById('constraint-body');
  const summary = document.getElementById('constraint-summary');
  if (!body || !summary) return;

  const builtin = constraints.filter(c => c.is_builtin);
  const custom  = constraints.filter(c => !c.is_builtin);
  summary.textContent = `共 ${constraints.length} 條（${builtin.length} 內建 / ${custom.length} 自訂） ▼`;

  const groups = [
    { type: 'mandatory', icon: '🔒', title: '強制規則（不可停用）' },
    { type: 'adjustable', icon: '⚙️', title: '可調整規則（含預設值）' },
    { type: 'soft',       icon: '💡', title: '鼓勵性規則（軟約束）' },
    { type: 'custom',     icon: '✏️', title: '自訂規則' },
  ];

  let html = '';
  for (const g of groups) {
    const items = constraints.filter(c => c.group_type === g.type);
    if (g.type !== 'custom' && items.length === 0) continue;

    html += `<div style="font-size:0.78rem;font-weight:700;color:#495057;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:10px;border-left:3px solid #495057;padding-left:8px">${g.icon} ${g.title}</div>`;
    html += `<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">`;

    if (g.type === 'custom' && items.length === 0) {
      html += `<div style="color:#868e96;font-size:0.85rem;padding:8px 12px;background:#f8f9fa;border-radius:6px;border:1px dashed #ced4da">尚無自訂規則</div>`;
    } else {
      for (const c of items) {
        html += renderConstraintRow(c);
      }
    }
    html += `</div>`;
  }

  // 新增按鈕列
  html += `
    <div style="display:flex;gap:10px;margin-top:4px">
      <button onclick="showAddConstraintForm()" style="font-size:0.85rem;padding:7px 16px;border:2px solid #495057;border-radius:6px;background:white;cursor:pointer;color:#212529;font-weight:600">＋ 結構化新增</button>
      <button onclick="showAiParseForm()" style="font-size:0.85rem;padding:7px 16px;border:2px solid #1971c2;border-radius:6px;background:white;cursor:pointer;color:#1971c2;font-weight:600">✨ AI 解析新增</button>
    </div>
    <div id="add-constraint-form" style="display:none;margin-top:12px"></div>
  `;

  body.innerHTML = html;
}

/** 渲染單條規則列 */
function renderConstraintRow(c) {
  const isMandatory = c.group_type === 'mandatory';
  const isModified = !isMandatory && JSON.stringify(c.params) !== JSON.stringify(c.default_params);
  const isDisabled = !c.enabled;

  const borderStyle = isModified
    ? 'border:2px solid #e8590c;background:#fff4e6'
    : 'border:1px solid #ced4da;background:#f8f9fa';

  const rowStyle = isDisabled
    ? 'border:1px solid #ced4da;background:#f1f3f5'
    : borderStyle;

  let label = buildConstraintLabel(c);
  if (isDisabled) {
    label = `<span style="text-decoration:line-through;color:#495057;font-weight:500">${label}</span>`;
  } else {
    label = `<span style="color:#212529;font-weight:500">${label}</span>`;
  }

  let warningBadge = '';
  if (isModified) {
    const defaultStr = formatDefaultParams(c);
    warningBadge = `<span style="color:#c92a2a;font-size:0.82rem;font-weight:700;white-space:nowrap">⚠️ 已修改（預設：${defaultStr}）</span>
                    <button onclick="revertConstraint(${c.id})" style="font-size:0.78rem;color:#1971c2;border:1px solid #1971c2;border-radius:4px;cursor:pointer;padding:2px 8px;font-weight:600;background:white;white-space:nowrap">還原</button>`;
  }

  let statusBadge = '';
  if (!c.is_builtin) {
    statusBadge = c.enabled
      ? `<span style="font-size:0.78rem;color:#2b8a3e;background:#d3f9d8;padding:3px 9px;border-radius:4px;font-weight:700;border:1px solid #8ce99a">● 啟用</span>`
      : `<span style="font-size:0.78rem;color:#495057;background:#dee2e6;padding:3px 9px;border-radius:4px;font-weight:700;border:1px solid #adb5bd">停用・備忘</span>`;
  }

  let deleteBtn = '';
  if (!c.is_builtin) {
    deleteBtn = `<button onclick="deleteConstraint(${c.id})" style="font-size:0.82rem;color:#c92a2a;background:none;border:1px solid #c92a2a;border-radius:4px;cursor:pointer;padding:2px 8px">刪除</button>`;
  }

  let mandatoryBadge = '';
  if (isMandatory) {
    mandatoryBadge = `<span style="font-size:0.75rem;color:#1864ab;background:#d0ebff;padding:3px 9px;border-radius:4px;font-weight:600;border:1px solid #74c0fc">勞基法 §34</span>
                      <span style="font-size:0.78rem;color:#495057;font-weight:600">🔒 強制</span>`;
  } else if (LABOR_LAW_REFS[c.key]) {
    mandatoryBadge = `<span style="font-size:0.75rem;color:#1864ab;background:#d0ebff;padding:3px 9px;border-radius:4px;font-weight:600;border:1px solid #74c0fc">${LABOR_LAW_REFS[c.key]}</span>`;
  }

  const checkboxDisabled = isMandatory ? 'disabled' : '';
  const checkboxChecked  = c.enabled ? 'checked' : '';
  const onchange = isMandatory ? '' : `onchange="toggleConstraint(${c.id}, this.checked)"`;

  return `
    <div style="display:flex;align-items:center;gap:10px;padding:9px 12px;${rowStyle};border-radius:6px;font-size:0.88rem">
      <label style="display:flex;align-items:center;gap:6px;cursor:${isMandatory ? 'default' : 'pointer'}">
        <input type="checkbox" ${checkboxChecked} ${checkboxDisabled} ${onchange} style="width:16px;height:16px;accent-color:#1971c2">
      </label>
      <span style="flex:1">${label}</span>
      ${mandatoryBadge}
      ${warningBadge}
      ${statusBadge}
      ${deleteBtn}
    </div>`;
}

/** 根據規則的 key 建立可讀的標籤文字（含 inline input） */
function buildConstraintLabel(c) {
  const p = c.params;
  const id = c.id;
  const disabled = c.group_type === 'mandatory' ? 'disabled' : '';

  const inputStyle = `width:46px;text-align:center;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;color:#212529;padding:2px`;
  const inp = (name, val) =>
    `<input type="number" value="${val}" min="0" max="99" ${disabled}
       style="${inputStyle}"
       onchange="updateConstraintParam(${id}, '${name}', this.value)">`;

  switch (c.key) {
    case 'shift_transition':
      return '換班間隔：夜班後不得接早班或午班；午班後不得接夜班';
    case 'max_consecutive_work':
      return `連續工作上限 ≤ ${inp('value', p.value)} 天（滑動視窗）`;
    case 'max_consecutive_night':
      return `連續夜班上限 ≤ ${inp('value', p.value)} 天（滑動視窗）`;
    case 'max_consecutive_off':
      return `連續休假上限 ≤ ${inp('value', p.value)} 天（任意3天內）`;
    case 'min_weekly_off':
      return `每7天區塊至少休假 ≥ ${inp('value', p.value)} 天`;
    case 'max_weekly_night':
      return `每7天區塊夜班上限 ≤ ${inp('value', p.value)} 天`;
    case 'min_staff': {
      const mBorder = p.morning !== c.default_params.morning ? '2px solid #e8590c' : '2px solid #868e96';
      const aBorder = p.afternoon !== c.default_params.afternoon ? '2px solid #e8590c' : '2px solid #868e96';
      const nBorder = p.night !== c.default_params.night ? '2px solid #e8590c' : '2px solid #868e96';
      return `每班最低人力：早班 ≥ <input type="number" value="${p.morning}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${mBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'morning', this.value)">
              &nbsp;午班 ≥ <input type="number" value="${p.afternoon}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${aBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'afternoon', this.value)">
              &nbsp;夜班 ≥ <input type="number" value="${p.night}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${nBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'night', this.value)"> 人`;
    }
    case 'soft_weekly_off':
      return `每7天區塊建議休假 ≥ ${inp('target', p.target)} 天（未達到加 ${inp('penalty', p.penalty)} 懲罰分）`;
    case 'soft_shift_continuity':
      return `班別連續性：非主力班別每天加 ${inp('penalty', p.penalty)} 懲罰分（值越大越集中）`;
    case 'max_monthly_night':
      return `整期每人夜班上限 ≤ ${inp('value', p.value)} 次`;
    default:
      return `${escapeHtml(c.label)}（${escapeHtml(JSON.stringify(p))}）`;
  }
}

/** 格式化預設值供 ⚠️ 警告顯示 */
function formatDefaultParams(c) {
  const d = c.default_params;
  switch (c.key) {
    case 'min_staff': return `早${d.morning}/午${d.afternoon}/夜${d.night}`;
    case 'soft_weekly_off': return `目標${d.target}天/懲罰${d.penalty}分`;
    default: return String(d.value);
  }
}

/** 修改單一 param 後立即存回 DB */
async function updateConstraintParam(constraintId, paramName, rawValue) {
  const value = Number(rawValue);
  const c = _constraintsCache.find(x => x.id === constraintId);
  if (!c) return;
  // 若為勞基法規定，先顯示明確警告
  if (LABOR_LAW_REFS[c.key]) {
    const lawRef = LABOR_LAW_REFS[c.key];
    const defaultStr = formatDefaultParams(c);
    const ok = confirm(`⚠️ 此規則屬於${lawRef}規定（預設值：${defaultStr}）。\n修改後可能不符合勞基法要求，確定要調整嗎？`);
    if (!ok) {
      // 取消：重繪以還原 input 顯示值
      renderConstraintPanel(_constraintsCache);
      return;
    }
  }
  const newParams = { ...c.params, [paramName]: value };
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ params: newParams }),
  });
  if (!res.ok) { alert('儲存失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 啟用/停用規則 */
async function toggleConstraint(constraintId, enabled) {
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) { alert('更新失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 還原為預設值 */
async function revertConstraint(constraintId) {
  const c = _constraintsCache.find(x => x.id === constraintId);
  if (!c) return;
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ params: c.default_params }),
  });
  if (!res.ok) { alert('還原失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 刪除自訂規則 */
async function deleteConstraint(constraintId) {
  if (!confirm('確定要刪除此規則？')) return;
  const res = await fetch(`/constraints/${constraintId}`, { method: 'DELETE' });
  if (res.status === 204) {
    _constraintsCache = _constraintsCache.filter(x => x.id !== constraintId);
    renderConstraintPanel(_constraintsCache);
  } else {
    alert('刪除失敗');
  }
}

/** 顯示結構化新增表單 */
function showAddConstraintForm() {
  const formDiv = document.getElementById('add-constraint-form');
  formDiv.style.display = 'block';
  formDiv.innerHTML = `
    <div style="border:2px solid #adb5bd;border-radius:8px;padding:12px 14px;background:#f8f9fa">
      <div style="font-weight:700;margin-bottom:10px;color:#212529">新增自訂規則</div>
      <label style="font-size:0.88rem;color:#212529">規則類型：
        <select id="new-constraint-key" style="margin-left:6px;border:2px solid #868e96;border-radius:4px;padding:3px 8px;font-size:0.88rem">
          <option value="max_monthly_night">整期每人夜班上限</option>
        </select>
      </label>
      <span style="font-size:0.88rem;color:#212529;margin-left:12px">數值：
        <input type="number" id="new-constraint-value" value="10" min="1" max="99"
          style="width:52px;text-align:center;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;padding:2px">
      </span>
      <span style="font-size:0.88rem;color:#868e96;margin-left:6px">次</span>
      <div style="margin-top:10px;display:flex;gap:8px">
        <button onclick="submitAddConstraint()" style="font-size:0.85rem;padding:6px 16px;border:2px solid #2b8a3e;border-radius:6px;background:#2b8a3e;cursor:pointer;color:white;font-weight:600">新增</button>
        <button onclick="document.getElementById('add-constraint-form').style.display='none'" style="font-size:0.85rem;padding:6px 16px;border:2px solid #adb5bd;border-radius:6px;background:white;cursor:pointer;color:#495057;font-weight:600">取消</button>
      </div>
    </div>`;
}

async function submitAddConstraint() {
  const key   = document.getElementById('new-constraint-key').value;
  const value = Number(document.getElementById('new-constraint-value').value);
  const labels = { max_monthly_night: '整期每人夜班上限' };
  const body = { key, label: labels[key] || key, params: { value } };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}

/** 顯示 AI 解析表單 */
function showAiParseForm() {
  const formDiv = document.getElementById('add-constraint-form');
  formDiv.style.display = 'block';
  formDiv.innerHTML = `
    <div style="border:2px solid #1971c2;border-radius:8px;padding:12px 14px;background:#f8f9fa">
      <div style="font-weight:700;margin-bottom:10px;color:#212529">✨ AI 解析新增規則</div>
      <label style="font-size:0.88rem;color:#212529;display:block">描述你的規則：
        <input type="text" id="ai-parse-input" placeholder="例：每人每月夜班不超過10次"
          style="width:100%;margin-top:6px;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;padding:6px;box-sizing:border-box">
      </label>
      <div id="ai-parse-result" style="margin-top:10px"></div>
      <div style="margin-top:10px;display:flex;gap:8px">
        <button onclick="submitAiParse()" style="font-size:0.85rem;padding:6px 16px;border:2px solid #1971c2;border-radius:6px;background:#1971c2;cursor:pointer;color:white;font-weight:600">解析</button>
        <button onclick="document.getElementById('add-constraint-form').style.display='none'" style="font-size:0.85rem;padding:6px 16px;border:2px solid #adb5bd;border-radius:6px;background:white;cursor:pointer;color:#495057;font-weight:600">取消</button>
      </div>
    </div>`;
}

async function submitAiParse() {
  const text = document.getElementById('ai-parse-input').value.trim();
  if (!text) return;
  const resultDiv = document.getElementById('ai-parse-result');
  resultDiv.innerHTML = '<span style="color:#868e96;font-size:0.88rem">解析中…</span>';

  const res = await fetch('/constraints/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  const parsed = await res.json();

  if (!parsed.recognized) {
    resultDiv._memoText = text;
    resultDiv.innerHTML = `
      <div style="padding:10px;background:#fff4e6;border:1px solid #ffd43b;border-radius:6px;font-size:0.88rem">
        ⚠️ 無法識別為已支援的規則類型，將儲存為<strong>僅備忘</strong>（不影響排班）。<br>
        <button onclick="confirmAddMemoConstraint()" style="margin-top:8px;font-size:0.82rem;padding:4px 12px;border:2px solid #868e96;border-radius:4px;cursor:pointer;background:white">儲存為備忘</button>
      </div>`;
  } else {
    resultDiv.innerHTML = `
      <div style="padding:10px;background:#d3f9d8;border:1px solid #8ce99a;border-radius:6px;font-size:0.88rem">
        ✅ 識別成功：<strong>${escapeHtml(parsed.label)}</strong>（${escapeHtml(JSON.stringify(parsed.params))}）<br>
        <button onclick="confirmAddParsedConstraint()" style="margin-top:8px;font-size:0.82rem;padding:4px 12px;border:2px solid #2b8a3e;border-radius:4px;cursor:pointer;background:#2b8a3e;color:white;font-weight:600">確認新增</button>
      </div>`;
    resultDiv._parsed = parsed;
  }
}

async function confirmAddParsedConstraint() {
  const resultDiv = document.getElementById('ai-parse-result');
  const parsed = resultDiv._parsed;
  if (!parsed) return;
  const body = { key: parsed.key, label: parsed.label, params: parsed.params, note: parsed.note };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}

async function confirmAddMemoConstraint() {
  const resultDiv = document.getElementById('ai-parse-result');
  const text = resultDiv._memoText;
  if (!text) return;
  const body = { key: `memo_${Date.now()}`, label: text.slice(0, 30), params: {}, note: text };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}
