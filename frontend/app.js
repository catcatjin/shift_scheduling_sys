// 班別顯示設定
const SHIFT_LABELS = { O: '休', M: '早', A: '午', N: '夜' };
const DAY_HEADERS = ['一', '二', '三', '四', '五', '六', '日'];

let parsedResult = null;

// ---- 初始化 ----
async function init() {
  const res = await fetch('/employees');
  const { employees } = await res.json();
  const sel = document.getElementById('employee-select');
  if (sel) {
    employees.forEach(e => {
      const opt = document.createElement('option');
      opt.value = e;
      opt.textContent = e;
      sel.appendChild(opt);
    });
  }
  renderCalendar([]);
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

  document.getElementById('parse-status').textContent = '解析中…';

  const res = await fetch('/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ employee_id: employeeId, week, text }),
  });
  parsedResult = await res.json();
  document.getElementById('parse-status').textContent = '解析完成';

  renderConstraints(parsedResult);
  applyConstraintsToCalendar(parsedResult);
  document.getElementById('confirm-btn').style.display = 'inline-block';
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
  const text = document.getElementById('text-input').value.trim();
  await fetch('/confirm', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      employee_id: parsedResult.employee_id,
      week: parsedResult.week,
      hard: parsedResult.hard,
      soft: parsedResult.soft,
      original_text: text,
    }),
  });
  alert('偏好已送出！');
}

// ---- 班表頁 ----
async function loadSchedule() {
  const week = document.getElementById('week-input').value;
  const res = await fetch(`/schedule?week=${week}`);
  if (!res.ok) {
    document.getElementById('schedule-table').innerHTML = '<p>尚未排班</p>';
    return;
  }
  const data = await res.json();
  renderSchedule(data);
}

async function triggerSolve() {
  const week = document.getElementById('week-input').value;
  document.getElementById('status-badge').textContent = '排班中…';
  const res = await fetch(`/solve?week=${week}`, { method: 'POST' });
  const data = await res.json();
  document.getElementById('status-badge').textContent = `狀態：${data.status}`;
  renderSchedule(data);
}

function renderSchedule(data) {
  const table = document.getElementById('schedule-table');
  if (!table) return;
  let html = '<table border="1" style="border-collapse:collapse;width:100%">';
  html += '<tr><th>護理師</th>' + DAY_HEADERS.map(d => `<th>${d}</th>`).join('') + '</tr>';
  data.schedule.forEach(entry => {
    html += `<tr><td style="padding:6px">${entry.employee_id}</td>`;
    entry.days.forEach(shift => {
      const label = SHIFT_LABELS[shift] || shift;
      html += `<td class="day-cell shift-${shift}" style="text-align:center;padding:6px">${label}</td>`;
    });
    html += '</tr>';
  });
  html += '</table>';
  table.innerHTML = html;
}

init();
