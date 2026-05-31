const state = {
  classes: [],
  subjects: [],
  rawAssignedSubjects: [],
  metric: "score",
  scoreType: "assigned",
};

const chart = echarts.init(document.getElementById("chart"));
const els = {
  classSelect: document.getElementById("class-select"),
  studentSelect: document.getElementById("student-select"),
  subjectSelect: document.getElementById("subject-select"),
  dataNote: document.getElementById("data-note"),
  title: document.getElementById("chart-title"),
  subtitle: document.getElementById("chart-subtitle"),
  latest: document.getElementById("latest-value"),
  best: document.getElementById("best-value"),
  latestSubjects: document.getElementById("latest-subjects"),
  missing: document.getElementById("missing-value"),
  live: document.getElementById("live-value"),
  scoreTypeGroup: document.getElementById("score-type-group"),
};

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function setOptions(select, items, getLabel = (x) => x, getValue = (x) => x) {
  select.innerHTML = "";
  items.forEach((item) => {
    const option = document.createElement("option");
    option.value = getValue(item);
    option.textContent = getLabel(item);
    select.appendChild(option);
  });
}


const ELECTIVE_MAP = {
  "A3": ["地理"],
  "A6": ["地理"],
  "甲7": ["地理"],
  "甲10": ["政治"],
  "A9": ["政治"],
  "A10": ["政治", "历史", "地理"],
};

function subjectsForClass(className) {
  const electives = ELECTIVE_MAP[className];
  if (!electives) return ["总分", "物理", "化学", "生物", "语文", "数学", "英语"];
  if (electives.length === 1) return ["总分", "物理", "化学", ...electives, "语文", "数学", "英语"];
  return ["总分", ...electives, "语文", "数学", "英语"];
}

async function init() {
  const meta = await getJson("/api/meta/");
  state.classes = meta.classes;
  state.subjects = meta.subjects;
  state.rawAssignedSubjects = meta.rawAssignedSubjects;
  els.dataNote.textContent = `最新名单来自 ${meta.latestExam || "-"}，排名百分比分母已按直播班规则修正`;
  setOptions(els.classSelect, state.classes);
  updateSubjectOptions();
  await loadStudents();
}

async function loadStudents() {
  const className = els.classSelect.value;
  const data = await getJson(`/api/students/?class_name=${encodeURIComponent(className)}`);
  setOptions(
    els.studentSelect,
    data.students,
    (student) => `${student.name}${student.examNo ? ` · ${student.examNo}` : ""}`,
    (student) => student.id,
  );
  updateSubjectOptions();
  await refresh();
}

function updateScoreTypeAvailability() {
  const subject = els.subjectSelect.value;
  const enabled = state.rawAssignedSubjects.includes(subject);
  els.scoreTypeGroup.querySelectorAll("button").forEach((button) => {
    button.disabled = !enabled;
  });
  if (!enabled) {
    state.scoreType = "assigned";
    setActive("[data-score-type]", "scoreType", "assigned");
  }
}

async function refresh() {
  updateScoreTypeAvailability();
  const params = new URLSearchParams({
    class_name: els.classSelect.value,
    student_id: els.studentSelect.value,
    subject: els.subjectSelect.value,
    metric: state.metric,
    score_type: state.scoreType,
  });
  const data = await getJson(`/api/series/?${params.toString()}`);
  renderChart(data);
  renderStats(data);
}

function renderChart(data) {
  const metricName = state.metric === "rank" ? "排名百分比" : "成绩";
  const typeName = state.scoreType === "raw" ? "原始分" : "赋分";
  const subjectName = data.subject;
  const studentName = data.student ? `${data.student.name}（${data.student.className}）` : "";

  els.title.textContent = `${studentName} · ${subjectName}${state.rawAssignedSubjects.includes(subjectName) ? ` · ${typeName}` : ""}`;
  els.subtitle.textContent = state.metric === "rank" ? "数值越低代表排名越靠前；缺考/无记录点显示为 100%" : "缺考/无记录按 0 分显示，并用红色空心点标记";

  const studentData = data.studentPoints.map((point) => ({
    value: point.value,
    itemStyle: point.absent ? { color: "#fff", borderColor: "#d84a4a", borderWidth: 3 } : undefined,
    symbolSize: point.absent ? 12 : 8,
    point,
  }));
  const classData = data.classPoints.map((point) => point.value);
  const liveAreas = data.studentPoints
    .map((point, index) => (point.liveClassAbsent ? index : -1))
    .filter((index) => index >= 0)
    .map((index) => [{ xAxis: data.exams[index] }, { xAxis: data.exams[index] }]);

  chart.setOption(
    {
      color: ["#2457d6", "#0f9f8f"],
      tooltip: {
        trigger: "axis",
        formatter(params) {
          const point = params[0]?.data?.point;
          const lines = [`<strong>${params[0].axisValue}</strong>`];
          params.forEach((item) => {
            lines.push(`${item.marker}${item.seriesName}: ${formatValue(item.value, state.metric)}`);
          });
          if (point) {
            lines.push(point.absent ? "状态：缺考/无记录" : `校名：${point.schoolRank ?? "-"}`);
            lines.push(`人数/分母：${point.participantCount}/${point.rankDenominator}`);
            if (point.liveClassAbsent) lines.push("直播班未参加：分母 +80");
          }
          return lines.join("<br>");
        },
      },
      grid: { left: 56, right: 28, top: 46, bottom: 70 },
      xAxis: {
        type: "category",
        data: data.exams,
        axisLabel: { rotate: 35 },
      },
      yAxis: {
        type: "value",
        name: metricName,
        inverse: state.metric === "rank",
        min: 0,
        max: state.metric === "rank" ? 100 : undefined,
        axisLabel: {
          formatter(value) {
            return state.metric === "rank" ? `${value}%` : value;
          },
        },
      },
      series: [
        {
          name: "学生",
          type: "line",
          smooth: false,
          connectNulls: true,
          symbol: "circle",
          data: studentData,
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(183, 121, 31, 0.08)" },
            data: liveAreas,
          },
        },
        {
          name: "班级平均",
          type: "line",
          smooth: false,
          symbol: "emptyCircle",
          lineStyle: { type: "dashed", width: 2 },
          data: classData,
        },
      ],
    },
    true,
  );
}

function renderStats(data) {
  const points = data.studentPoints;
  const valid = points.filter((point) => !point.absent);
  const latest = points.at(-1);
  const missing = points.filter((point) => point.absent).length;
  const liveFixed = points.filter((point) => point.liveClassAbsent).length;
  const best = valid.length
    ? valid.reduce((winner, point) =>
        state.metric === "rank"
          ? point.value < winner.value ? point : winner
          : point.value > winner.value ? point : winner,
      )
    : null;

  els.latest.textContent = latest ? formatValue(latest.value, state.metric) : "-";
  renderLatestSubjects(data);
  els.best.innerHTML = best
    ? `<span class="best-exam">${best.exam || ""}</span><span class="best-score">${formatValue(best.value, state.metric)}</span>`
    : "-";
  els.missing.textContent = `${missing} 次`;
  els.live.textContent = liveFixed ? `${liveFixed} 次分母 +80` : "无";
}

function renderLatestSubjects(data) {
  const table = data.subjectTable || { subjects: [], rows: [] };
  const typeName = state.scoreType === "raw" ? "原始分" : "赋分";
  const latestRow = table.rows.at(-1);
  if (!latestRow) {
    els.latestSubjects.innerHTML = "";
    return;
  }
  els.latestSubjects.title = `按当前选择显示${typeName}；其它科目显示原始分。`;
  els.latestSubjects.innerHTML = latestRow.cells
    .map((cell) => {
      const className = cell.absent ? "subject-chip absent-cell" : "subject-chip";
      return `
        <div class="${className}" title="${cell.absent ? "缺考/无记录/未选考" : `排名百分比 ${formatValue(cell.rankPercent, "rank")}`}">
          <span>${cell.subject}</span>
          <strong>${formatValue(cell.value, "score")}</strong>
        </div>
      `;
    })
    .join("");
}

function formatValue(value, metric) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return metric === "rank" ? `${Number(value).toFixed(2)}%` : Number(value).toFixed(1);
}

function updateSubjectOptions() {
  const className = els.classSelect.value;
  const subjects = subjectsForClass(className);
  setOptions(els.subjectSelect, subjects);
  if (!subjects.includes(els.subjectSelect.value)) {
    els.subjectSelect.value = "总分";
  }
}
function setActive(selector, key, value) {
  document.querySelectorAll(selector).forEach((button) => {
    const buttonValue = button.dataset.metric || button.dataset.scoreType;
    button.classList.toggle("active", buttonValue === value);
  });
  state[key] = value;
}

document.querySelectorAll("[data-metric]").forEach((button) => {
  button.addEventListener("click", () => {
    setActive("[data-metric]", "metric", button.dataset.metric);
    refresh();
  });
});

document.querySelectorAll("[data-score-type]").forEach((button) => {
  button.addEventListener("click", () => {
    if (button.disabled) return;
    setActive("[data-score-type]", "scoreType", button.dataset.scoreType);
    refresh();
  });
});

els.classSelect.addEventListener("change", loadStudents);
els.studentSelect.addEventListener("change", refresh);
els.subjectSelect.addEventListener("change", refresh);
window.addEventListener("resize", () => chart.resize());

init().catch((error) => {
  els.dataNote.textContent = `加载失败：${error.message}`;
});
