// 班別顯示設定
const SHIFT_LABELS = { O: '休', M: '早', A: '午', N: '夜' };
const DAY_HEADERS = ['一', '二', '三', '四', '五', '六', '日'];

let parsedResult = null;

// ---- 工具函式 ----
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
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
    renderCalendar([]);

    // 切換員工時完整清空 UI，避免看到上一人的資料
    sel.addEventListener('change', () => {
      parsedResult = null;
      document.getElementById('text-input').value = '';
      document.getElementById('parse-status').textContent = '';
      document.getElementById('confirm-btn').style.display = 'none';
      document.getElementById('constraints-list').innerHTML = '<p style="color:#999;font-size:0.85rem">解析後顯示於此</p>';
      document.getElementById('uncertain-list').innerHTML = '';
      renderCalendar([]);
    });
  }

  // 班表頁：自動載入班表
  if (document.getElementById('schedule-table')) {
    loadSchedule();
  }
}

// ---- 日曆渲染 ----
function renderCalendar(hardDays) {
  const cal = document.getElementById('calendar');
  if (!cal) return;
  // 清除舊格子（保留 header）
  const cells = cal.querySelectorAll('.day-cell');
  cells.forEach(c => c.remove());
  for (let d = 0; d < 7; d++) {
    const cell = document.createElement('div');
    cell.className = 'day-cell shift-O';
    cell.id = `cell-${d}`;
    cell.textContent = '休';
    if (hardDays.includes(d)) {
      cell.style.opacity = '0.5';
      cell.title = '硬約束：不可上班';
    }
    cal.appendChild(cell);
  }
}

function applyConstraintsToCalendar(result) {
  const hardDays = result.hard
    .filter(h => h.day !== null)
    .map(h => h.day);
  renderCalendar(hardDays);

  result.soft.forEach(s => {
    if (s.shift && s.day !== null) {
      const cell = document.getElementById(`cell-${s.day}`);
      if (cell) {
        cell.className = `day-cell shift-${s.shift}`;
        cell.textContent = SHIFT_LABELS[s.shift];
      }
    } else if (s.shift && s.day === null) {
      for (let d = 0; d < 7; d++) {
        const cell = document.getElementById(`cell-${d}`);
        if (cell && !hardDays.includes(d)) {
          cell.className = `day-cell shift-${s.shift}`;
          cell.textContent = SHIFT_LABELS[s.shift];
        }
      }
    }
  });
}

// ---- 解析 ----
async function handleParse() {
  const text = document.getElementById('text-input').value.trim();
  const employeeId = document.getElementById('employee-select').value;
  const week = document.getElementById('week-input').value;
  if (!text) return;

  const statusEl = document.getElementById('parse-status');
  statusEl.textContent = '解析中…';

  try {
    const res = await fetch('/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: employeeId, week, text }),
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
  // 使用解析時的員工 ID，確保資料一致性
  const employeeId = parsedResult.employee_id;
  const text = document.getElementById('text-input').value.trim();

  try {
    const res = await fetch('/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        employee_id: employeeId,
        week: parsedResult.week,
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
    // 重置頁面狀態
    document.getElementById('confirm-btn').style.display = 'none';
    document.getElementById('parse-status').textContent = '已送出';
  } catch (err) {
    alert('送出失敗，請稍後再試');
    console.error('confirm error:', err);
  }
}

// ---- 班表頁 ----
async function loadSchedule() {
  const weekEl = document.getElementById('week-input');
  if (!weekEl) return;
  const week = weekEl.value;

  try {
    const res = await fetch(`/schedule?week=${week}`);
    if (!res.ok) {
      document.getElementById('schedule-table').innerHTML = '<p>尚未排班</p>';
      return;
    }
    const data = await res.json();
    renderSchedule(data);
  } catch (err) {
    document.getElementById('schedule-table').innerHTML = '<p>無法載入班表，請確認伺服器狀態</p>';
    console.error('loadSchedule error:', err);
  }
}

async function triggerSolve() {
  const week = document.getElementById('week-input').value;
  const statusBadge = document.getElementById('status-badge');
  statusBadge.textContent = '排班中…';

  try {
    const res = await fetch(`/solve?week=${week}`, { method: 'POST' });
    if (!res.ok) {
      statusBadge.textContent = `排班失敗（HTTP ${res.status}）`;
      return;
    }
    const data = await res.json();
    statusBadge.textContent = `狀態：${data.status}`;

    if (data.status === 'infeasible') {
      const table = document.getElementById('schedule-table');
      const conflicts = data.conflicts && data.conflicts.length > 0
        ? data.conflicts.join('；')
        : '請護理長放寬硬性限制後重試';
      table.innerHTML = `<p style="color:#991b1b">無法排班：${escapeHtml(conflicts)}</p>`;
      return;
    }

    if (data.schedule && data.schedule.length > 0) {
      renderSchedule(data);
    } else {
      document.getElementById('schedule-table').innerHTML = '<p>排班結果為空</p>';
    }
  } catch (err) {
    statusBadge.textContent = '排班失敗';
    console.error('triggerSolve error:', err);
  }
}

function renderSchedule(data) {
  const table = document.getElementById('schedule-table');
  if (!table) return;

  // 使用 DOM API 避免 XSS，不使用 innerHTML 拼接伺服器資料
  const tbl = document.createElement('table');
  tbl.setAttribute('border', '1');
  tbl.style.cssText = 'border-collapse:collapse;width:100%';

  // 表頭
  const thead = tbl.createTHead();
  const headerRow = thead.insertRow();
  const thName = document.createElement('th');
  thName.textContent = '護理師';
  headerRow.appendChild(thName);
  DAY_HEADERS.forEach(d => {
    const th = document.createElement('th');
    th.textContent = d;
    headerRow.appendChild(th);
  });

  // 資料列
  const tbody = tbl.createTBody();
  (data.schedule || []).forEach(entry => {
    const row = tbody.insertRow();
    const tdName = row.insertCell();
    tdName.style.padding = '6px';
    tdName.textContent = entry.employee_id;  // textContent 自動 escape

    (entry.days || []).forEach(shift => {
      const td = row.insertCell();
      td.className = `day-cell shift-${shift}`;
      td.style.cssText = 'text-align:center;padding:6px';
      td.textContent = SHIFT_LABELS[shift] || shift;  // textContent 自動 escape
    });
  });

  table.innerHTML = '';
  table.appendChild(tbl);
}

init();
