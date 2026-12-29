"use strict";

(() => {
  const { t } = window.BridgeLanguage;
  const el = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.hash.slice(1));
  const token = params.get("token") || "";
  const compactOnLoad = new URLSearchParams(location.search).get("compact") === "1";
  const isDemo = document.documentElement.hasAttribute("data-demo") || location.protocol === "file:" || new URLSearchParams(location.search).get("demo") === "1";
  let currentView = null;
  let receivedAt = 0;
  let lastError = false;
  let floatingWindow = null;
  let toastTimer;
  let pollTimer;
  let connectionError = null;

  const statusNames = () => ({
    disabled: t("Turned off", "已停用"), empty: t("Waiting for a task", "等待任务"), needs_clarification: t("Needs clarification", "待澄清"),
    estimating: t("Estimating", "估算中"), running: t("In progress", "进行中"), stale: t("Estimate needs updating", "预测待更新"),
    interrupted: t("Interrupted", "已中断"), completed: t("Completed", "已完成"), loading: t("Connecting", "连接中"), turn_stopped: t("Turn ended", "本轮已结束"), recorded: t("Plan recorded", "计划已登记"),
    ready: t("Before work", "开工前告知"), waiting: t("Waiting for you", "等待你回复"), paused: t("Paused", "已暂停"), unknown: t("Activity unconfirmed", "活动状态待确认"),
    cancelled: t("Cancelled", "已取消"), failed: t("Stopped with an issue", "因故终止"), disconnected: t("Disconnected", "连接中断")
  });
  const stepNames = () => ({ completed: t("Completed", "已完成"), in_progress: t("In progress", "进行中"), pending: t("Pending", "待开始") });
  const text = (id, value) => { el(id).textContent = value == null ? "" : String(value); };
  const array = (value) => Array.isArray(value) ? value : [];
  const valueText = (value) => typeof value === "string" ? value : value && (value.text || value.label || value.description) || "";
  const numeric = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0;

  function duration(seconds, exact = false) {
    if (!numeric(seconds)) return "—";
    const n = Math.floor(seconds);
    if (exact) {
      if (n < 60) return t(`${n}s`, `${n} 秒`);
      if (n < 3600) return t(`${Math.floor(n / 60)}m ${String(n % 60).padStart(2, "0")}s`, `${Math.floor(n / 60)} 分 ${String(n % 60).padStart(2, "0")} 秒`);
      return t(`${Math.floor(n / 3600)}h ${Math.floor(n % 3600 / 60)}m`, `${Math.floor(n / 3600)} 小时 ${Math.floor(n % 3600 / 60)} 分`);
    }
    if (n === 0) return t("0 min", "0 分钟");
    if (n < 60) return t("Under 1 min", "不到 1 分钟");
    if (n < 3600) return t(`${Math.ceil(n / 60)} min`, `${Math.ceil(n / 60)} 分钟`);
    const roundedMinutes = Math.ceil(n / 60);
    const hours = Math.floor(roundedMinutes / 60);
    const minutes = roundedMinutes % 60;
    return minutes ? t(`${hours}h ${minutes}m`, `${hours} 小时 ${minutes} 分`) : t(`${hours}h`, `${hours} 小时`);
  }

  function rangeText(range) {
    if (!range || !numeric(range.min_seconds) || !numeric(range.max_seconds)) return "—";
    // A timer tick must not widen a newly announced range by a minute.
    const rounded = value => Math.max(0, Math.round(value));
    const lower = rounded(range.min_seconds);
    const upper = Math.max(lower, rounded(range.max_seconds));
    if (upper < 60) return t("Under 1 min", "不到 1 分钟");
    if (lower < 60) return t(`Up to ${duration(upper)}`, `预计 ${duration(upper)} 内`);
    if (upper < 3600) {
      const lowMinutes = Math.max(1, Math.round(lower / 60));
      const highMinutes = Math.ceil(upper / 60);
      return lowMinutes === highMinutes ? t(`About ${highMinutes} min`, `约 ${highMinutes} 分钟`) : t(`${lowMinutes}–${highMinutes} min`, `${lowMinutes}–${highMinutes} 分钟`);
    }
    return lower === upper ? duration(upper) : `${duration(lower)} – ${duration(upper)}`;
  }

  function clockText(value) {
    if (!value) return "";
    const date = new Date(value);
    return Number.isNaN(date.valueOf()) ? "" : date.toLocaleString(window.BridgeLanguage.locale, { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function elapsedNow() {
    if (!currentView || !currentView.task || !numeric(currentView.elapsed_seconds)) return null;
    const frozen = !currentView.enabled || currentView.clock_running === false || Boolean(currentView.task.finished_at) || lastError;
    return currentView.elapsed_seconds + (frozen ? 0 : Math.max(0, (Date.now() - receivedAt) / 1000));
  }

  function displayStatus(view, elapsed) {
    if (lastError) return "disconnected";
    if (!view.enabled) return "disabled";
    const task = view.task;
    if (!task) return "empty";
    if (["needs_clarification", "interrupted", "completed", "cancelled", "failed"].includes(task.status)) return task.status;
    if (view.before_work) return "ready";
    if (["waiting", "paused", "unknown"].includes(view.clock_mode)) return view.clock_mode;
    if (view.activity_state === "turn_stopped") return "turn_stopped";
    if (view.forecast_stale || (task.forecast && numeric(elapsed) && elapsed >= task.forecast.max_seconds)) return "stale";
    if (!task.forecast) return "estimating";
    if (view.needs_refresh) return "stale";
    if (!isDemo && view.activity_state === "unknown" && !task.clock) return "recorded";
    return "running";
  }

  function updateClock() {
    if (!currentView) return;
    const task = currentView.task;
    const elapsed = elapsedNow();
    const status = displayStatus(currentView, elapsed);
    el("status-badge").dataset.status = status;
    const badge = status === "disabled" && !task ? t("Not enabled", "未启用") : statusNames()[status];
    if (el("status-text").textContent !== badge) text("status-text", badge);
    text("elapsed-time", duration(elapsed, true));
    renderTimeline(task, elapsed, status);
    if (!task) {
      text("remaining-time", "—");
      text("time-note", "");
      text("paused-time", "");
      syncFloating();
      return;
    }
    let remaining = t("Awaiting estimate", "等待估算");
    let note = "";
    if (!currentView.enabled) {
      remaining = t("Turned off", "已停用");
      note = t("Updates are off for this chat. Showing the last record.", "已停止本对话的后续同步；展示最近记录。");
    } else if (status === "ready") {
      remaining = task.forecast ? rangeText(task.forecast) : t("Time uncertain", "时间待确认");
      note = "";
    } else if (status === "completed") {
      remaining = t("Completed", "已完成");
      note = t("Delivery verified. See the evidence below.", "交付已验证，详见下方完成依据。");
    } else if (["cancelled", "failed"].includes(status)) {
      remaining = statusNames()[status];
      note = t("This task ended without confirmed completion. Its time is excluded from calibration.", "本任务结束但未确认完成，其耗时不用于正常完成预算校准。");
    } else if (["waiting", "paused"].includes(status)) {
      remaining = t("After resuming", "恢复后更新");
      note = task.clock && task.clock.reason || t("Execution time is paused; waiting is shown separately.", "执行预算计时暂停，等待时间单独记录。");
    } else if (["unknown", "disconnected"].includes(status)) {
      remaining = t("Awaiting update", "等待确认");
      note = t("Showing the last observed execution time. A fresh record is needed before another estimate.", "显示最后确认的执行时间，收到新记录后再更新估计。");
    } else if (status === "needs_clarification") {
      remaining = t("Awaiting reply", "待确认");
      note = task.clock ? t("Clarify the deliverable before dependent work. Waiting does not consume the execution budget.", "先确认交付选择，再执行相关工作；等待不消耗执行预算。") : t("Waiting for expectations to be confirmed. Elapsed time includes waiting.", "正在等待预期确认；经过时间包含等待。");
    } else if (status === "interrupted") {
      remaining = t("After resuming", "恢复后更新");
      note = task.clock ? t("Execution time paused. Refresh the remaining estimate after resuming.", "执行时间已暂停，恢复后更新剩余估计。") : t("Task interrupted. Elapsed time includes the interruption.", "任务已中断；经过时间包含中断期间。");
    } else if (status === "turn_stopped") {
      remaining = t("Awaiting update", "待后续记录");
      note = currentView.forecast_stale ? t("This turn ended. Awaiting a new record and a revised estimate.", "本轮已结束，等待后续记录；预测也需要更新。") : t("This turn ended. The task has not been confirmed complete.", "本轮已结束，等待后续记录；任务尚未确认完成。");
    } else if (status === "stale") {
      remaining = t("Awaiting revision", "等待重估");
      note = t("The last estimate is out of date. A new range is needed.", "原时间区间已失效，等待新的剩余时间估计。");
    } else if (status === "recorded") {
      remaining = t("Execution unconfirmed", "执行状态未确认");
      note = currentView.needs_refresh ? t("Execution resumed; the previous estimate needs a fresh basis.", "执行已恢复，旧预测需要新的估计依据。") : t("The plan is saved. No matching live turn signal is available; elapsed time is not proof of execution.", "计划已保存，尚无匹配的实时回合信号；经过时间不代表正在执行。");
    } else if (task.forecast && numeric(elapsed)) {
      remaining = rangeText({ min_seconds: Math.max(0, task.forecast.min_seconds - elapsed), max_seconds: Math.max(0, task.forecast.max_seconds - elapsed) });
    }
    text("remaining-time", remaining);
    text("time-note", note);
    if (task.clock && !currentView.before_work && (currentView.paused_seconds || currentView.timing_complete === false || ["paused", "waiting"].includes(status))) {
      const delta = !lastError && currentView.enabled && ["waiting", "paused"].includes(currentView.clock_mode) ? Math.max(0, (Date.now() - receivedAt) / 1000) : 0;
      text("paused-time", t(`Known waiting: ${duration((currentView.paused_seconds || 0) + delta, true)}${currentView.timing_complete === false ? " · incomplete timing" : ""}`, `已知等待：${duration((currentView.paused_seconds || 0) + delta, true)}${currentView.timing_complete === false ? " · 时间记录不完整" : ""}`));
    } else text("paused-time", "");
    syncFloating();
  }

  function renderTimeline(task, elapsed, status) {
    const forecast = task && task.forecast;
    const visible = forecast && numeric(elapsed) && !["disabled", "disconnected", "unknown", "turn_stopped"].includes(status);
    text("forecast-tag", !forecast ? t("Checking", "调查中")
      : ["stale", "unknown", "disconnected", "turn_stopped", "waiting", "paused", "interrupted", "completed", "cancelled", "failed"].includes(status) ? t("Previous", "历史区间")
      : task.budget?.learning?.mode === "applied" && !task.budget.remaining ? t("Calibrated", "已校准") : t("From plan", "来自计划"));
    el("budget-timeline").hidden = !visible;
    if (!visible) return;
    const end = Math.max(forecast.max_seconds * 1.15, elapsed * 1.1, 60);
    const percent = (value) => `${Math.min(100, value / end * 100)}%`;
    el("timeline-band").style.left = percent(forecast.min_seconds);
    el("timeline-band").style.width = percent(forecast.max_seconds - forecast.min_seconds);
    el("timeline-marker").style.left = percent(elapsed);
    el("timeline-spent").style.width = percent(elapsed);
    el("budget-timeline").dataset.status = status;
    text("timeline-range", t("Finish window", "预计完成区间") + "  " + rangeText(forecast));
    text("timeline-end", duration(end));
    el("budget-timeline").setAttribute("aria-label", t(`Elapsed ${duration(elapsed)}; estimated finish ${rangeText(forecast)}. Not a completion percentage.`, `已进行 ${duration(elapsed)}，预计完成区间 ${rangeText(forecast)}；不是完成百分比。`));
  }

  function renderLearning(view) {
    const learning = view.task && view.task.budget && view.task.budget.learning || {};
    const settings = view.learning_settings || {};
    const summary = view.learning_summary || {};
    const mode = !settings.enabled || !view.enabled ? "off" : summary.mode === "unavailable" || learning.mode === "unavailable" ? "unavailable" : settings.applies_to_current_task === false ? "next_task" : learning.mode || "collecting";
    const modes = { off: t("Off", "已关闭"), ineligible: t("Not eligible", "本次不用于学习"), collecting: t("Collecting", "积累记录"), observing: t("Observing", "观察效果"), applied: t("Applied", "已用于校准"), next_task: t("Next task", "下个任务生效"), unavailable: t("Unavailable", "暂不可用") };
    const scopes = { thread: t("This conversation", "当前对话"), project: t("This local project", "当前本地项目"), machine: t("This machine", "本机") };
    text("learning-status", modes[mode] || modes.collecting);
    const scope = scopes[settings.scope || "thread"];
    text("learning-description", mode === "off" ? t("Optional local statistics. Enable a learning scope in the original conversation.", "可选的本地统计。在原对话中选择学习范围并开启。") : mode === "ineligible" ? t("This task cannot train future budgets. See the reason below; continue the original work.", "本次记录不用于校准后续预算，原因见下方；继续完成原任务。") : mode === "next_task" ? t(`${scope} is selected for future tasks. The current budget keeps its original basis.`, `后续任务使用${scope}的统计，当前预算保留原始依据。`) : mode === "unavailable" ? t("Local statistics are unavailable. The original estimate remains usable.", "本地统计暂不可用，继续使用原始预算。") : t(`${scope} · ${learning.sample_count || 0} comparable past tasks. No extra model calls.`, `${scope} · 参考 ${learning.sample_count || 0} 个可比历史任务，不增加模型调用。`));
    const counts = summary.counts || {};
    text("learning-counts", settings.enabled && view.enabled ? t(`Usable ${counts.eligible || 0} · excluded ${counts.excluded || 0} · pending ${counts.pending || 0}`, `可用 ${counts.eligible || 0} · 排除 ${counts.excluded || 0} · 未完成 ${counts.pending || 0}`) : "");
    const raw = view.task && view.task.budget && view.task.budget.initial_raw;
    const originalScope = scopes[learning.scope] || t("No learning scope", "未使用历史作用域");
    text("learning-detail", raw ? t(`Original budget: ${rangeText(raw)}. Candidate factor: ${learning.factor || 1}×. ${learning.comparisons || 0} prior comparisons. Original scope: ${originalScope}.`, `原始预算：${rangeText(raw)}。候选校准倍率：${learning.factor || 1}×；已有 ${learning.comparisons || 0} 次事前对照。原估计作用域：${originalScope}。`) : t("History helps calibrate a justified estimate; it does not manufacture one.", "历史用于校准有依据的预算，不会凭空生成估时。"));
    const base = learning.baseline_metrics, candidate = learning.candidate_metrics;
    const reasons = { learning_stopped: t("learning was stopped", "已中途关闭学习"), estimate_after_start: t("estimate made after work began", "开始工作后补的估计"), estimate_timing_unknown: t("estimate timing unconfirmed", "估计是否在开工前未确认"), timing_unconfirmed: t("timing unconfirmed", "计时未确认"), unobserved_interval: t("unobserved interval", "存在未观察时段"), scope_changed: t("scope changed", "交付范围变化"), model_unknown: t("model identity unavailable", "模型标识未知"), model_changed: t("model changed", "运行模型变化"), no_initial_budget: t("no initial estimate", "无事前预算"), invalid_duration: t("invalid duration", "时间记录无效"), clock_reversed: t("clock changed", "系统时钟变化"), cancelled: t("cancelled", "已取消"), failed: t("failed", "未成功交付") };
    const currentReason = learning.reason && (reasons[learning.reason] || learning.reason);
    const exclusions = Object.entries(summary.exclusions || {}).map(([codes, count]) => `${codes.split(",").map(code => reasons[code] || code).join(" / ")}: ${count}`);
    text("learning-exclusions", exclusions.length ? t(`Excluded: ${exclusions.join("; ")}`, `未纳入校准：${exclusions.join("；")}`) : currentReason || "");
    text("learning-metrics", base && candidate ? t(`Interval coverage: ${Math.round(base.coverage * 100)}% → ${Math.round(candidate.coverage * 100)}%. Relative width: ${base.relative_width} → ${candidate.relative_width}. Error score: ${base.interval_score} → ${candidate.interval_score} (lower is better). These are past results, not a guarantee.`, `历史区间覆盖：${Math.round(base.coverage * 100)}% → ${Math.round(candidate.coverage * 100)}%。相对宽度：${base.relative_width} → ${candidate.relative_width}。误差分数：${base.interval_score} → ${candidate.interval_score}（越低越好）。历史结果不保证下次准确。`) : t("Estimates remain uncalibrated until enough prospective comparisons show an improvement.", "积累足够的事前对照并观察到改善后，才采用校准预算。"));
  }

  function renderList(node, items, mapper = valueText) {
    node.replaceChildren(...items.map((item) => {
      const li = document.createElement("li");
      li.textContent = mapper(item);
      return li;
    }));
  }

  function renderPlan(task) {
    const plan = array(task && task.plan);
    const completed = plan.filter((step) => step.status === "completed").length;
    text("plan-count", plan.length ? t(`${completed} / ${plan.length} stages complete`, `${completed} / ${plan.length} 个阶段完成`) : task ? t("No stages recorded", "未拆分阶段") : t("Waiting for a plan", "等待计划"));
    el("plan-empty").hidden = plan.length > 0;
    text("plan-empty", task ? t("No stages are recorded. Completion depends on submitted evidence.", "此任务未拆分阶段；完成以提交的验收依据为准。") : t("Stages appear when the agent records its plan.", "登记原任务计划后，这里会显示当前阶段。"));
    el("plan-list").replaceChildren(...plan.map((step, index) => {
      const row = document.createElement("li");
      row.className = "plan-step";
      const paused = step.status === "in_progress" && (!currentView.enabled || ["waiting", "paused", "unknown"].includes(currentView.clock_mode) || task.status === "interrupted" || currentView.activity_state === "turn_stopped");
      row.dataset.status = paused ? "paused" : step.status;
      const icon = document.createElement("span");
      icon.className = "step-icon";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = step.status === "completed" ? "✓" : String(index + 1).padStart(2, "0");
      const label = document.createElement("span");
      label.className = "step-label";
      label.textContent = step.label;
      const state = document.createElement("span");
      state.className = "step-state";
      state.textContent = paused ? (!currentView.enabled ? t("Turned off", "已停用") : task.status === "interrupted" ? t("Interrupted", "已中断") : t("Paused", "待续")) : stepNames()[step.status] || t("Awaiting update", "待更新");
      row.append(icon, label, state);
      return row;
    }));
  }

  function renderRevisions(task) {
    const revisions = array(task && task.revisions);
    const latest = revisions[revisions.length - 1];
    text("revision-number", task && task.revision ? t(`Revision ${task.revision}`, `版本 ${task.revision}`) : t("No revisions yet", "尚无修订"));
    text("revision-reason", latest && latest.reason || task && task.reason || t("When something changes, explain why and update expectations.", "有实质变化时，说明原因并更新预期。"));
    const initial = task && task.initial_forecast;
    el("initial-forecast").hidden = !initial;
    text("initial-forecast", initial ? t(`First estimate: ${rangeText(initial)} · original preserved`, `首次预计 ${rangeText(initial)} · 保留初始记录`) : "");
    el("revision-history-details").hidden = revisions.length < 2;
    const recent = revisions.slice(-6).reverse();
    el("revision-history").replaceChildren(...recent.map((revision) => {
      const li = document.createElement("li");
      li.textContent = revision.reason || t("Record updated", "记录更新");
      const time = document.createElement("time");
      const forecast = revision.forecast ? rangeText(revision.forecast) : t("No estimate recorded", "未提供估计");
      time.textContent = [clockText(revision.updated_at || revision.recorded_at || revision.at || revision.created_at), forecast].filter(Boolean).join(" · ");
      li.append(time);
      return li;
    }));
  }

  function render(view) {
    currentView = view;
    receivedAt = Date.now();
    lastError = false;
    connectionError = null;
    const task = view.task;
    const expectation = task && task.expectation || {};
    text("task-title", task?.clarification?.question === task?.title && task ? t("Confirm the scope", "确认任务范围") : task && task.title || (view.enabled ? t("Waiting for a task record", "等待任务登记") : t("Not enabled for this chat", "这个对话尚未启用")));
    text("task-outcome", expectation.outcome || (view.enabled ? t("Progress appears when the agent records expectations and its plan.", "原 agent 登记任务预期与计划后，进展会出现在这里。") : t("Explicitly enable Expectation Bridge in your Codex chat to follow its task.", "在需要的 Codex 对话中显式启用预期桥，即可同步这次任务。")));
    el("task-outcome").hidden = !!task && (task.title === expectation.outcome || !expectation.outcome);
    text("task-scope", expectation.scope || t("Not recorded yet", "尚未记录"));
    text("task-depth", expectation.depth || t("Not recorded yet", "尚未记录"));
    const evidence = array(expectation.evidence);
    renderList(el("expectation-evidence"), evidence);
    text("evidence-count", evidence.length ? t(`· ${evidence.length}`, `· ${evidence.length} 条`) : t("· none yet", "· 尚未记录"));
    const clarification = task && task.clarification;
    const unresolved = array(expectation.unresolved);
    const needsClarification = task && task.status === "needs_clarification";
    el("clarification-panel").hidden = !needsClarification;
    el("time-panel").hidden = !task || needsClarification;
    document.querySelector(".content-grid").hidden = !task || needsClarification;
    document.querySelector(".plan-panel").hidden = !task || needsClarification;
    text("clarification-question", clarification && clarification.question || unresolved.map(valueText).join("；") || t("Confirm the scope and depth in your original chat.", "请在原对话中确认任务的范围与完成深度。"));
    renderList(el("clarification-options"), array(clarification && clarification.options));
    renderPlan(task);
    const stage = task && array(task.plan).find((step) => step.status === "in_progress");
    text("current-stage", stage ? t(`Current stage · ${stage.label}`, `当前阶段 · ${stage.label}`) : "");
    renderLearning(view);
    text("timing-basis", !task ? "" : task.clock ? t("Timing begins at the plan record and excludes known pauses.", "从登记计划起算，已知等待时间单独记录。") : t("Legacy record: includes waiting; excludes time before the first record.", "旧版记录：包含等待，首次登记前的耗时未计入。"));
    const completion = array(task && task.completion_evidence);
    el("completion-panel").hidden = !task || task.status !== "completed" || completion.length === 0;
    renderList(el("completion-evidence"), completion);
    const forecast = task && task.forecast;
    const inactive = !view.enabled || task && ["completed", "interrupted", "failed", "cancelled"].includes(task.status);
    const forecastText = forecast ? rangeText(forecast) : inactive ? t("No estimate recorded", "未提供估计") : t("Uncertain", "时间待定");
    text("total-time", task ? forecastText : "—");
    el("total-time").classList.toggle("small-value", forecastText.length > 12);
    text("forecast-basis", forecast && forecast.basis || (inactive && task ? t("No time estimate was recorded for this task.", "本任务尚未记录时间预测。") : task ? task.expectation?.evidence?.[0] || t("An estimate needs more evidence.", "需要更多依据才能估时。") : t("An estimate needs a basis.", "有依据后才给出估计。")));
    renderRevisions(task);
    el("export-button").disabled = !task;
    document.querySelector(".revision-panel").hidden = !task || task.revisions.length < 2;
    text("connection-text", isDemo ? t("Sample data · only in this page", "演示数据 · 仅保存在本页") : view.enabled ? t("Connected to local records", "本地记录已连接") : t("Connected · not enabled for this chat", "本地记录已连接 · 本对话未启用"));
    el("connection-dot").classList.remove("offline");
    const hookText = !isDemo ? view.last_hook ? t(` · Last hook ${clockText(view.last_hook)}`, ` · 最近事件 ${clockText(view.last_hook)}`) : t(" · No automatic event observed", " · 尚无自动事件记录") : "";
    text("updated-text", (task && task.updated_at ? t(`Updated ${clockText(task.updated_at)}`, `记录更新于 ${clockText(task.updated_at)}`) : t("Progress follows task records", "进度由任务记录同步")) + hookText);
    el("connection-notice").hidden = true;
    document.title = `${task && task.title || t("Task progress", "任务进度")} · ${t("Expectation Bridge", "预期桥")}`;
    updateClock();
  }

  function showError(...messages) {
    connectionError = messages;
    const elapsed = elapsedNow();
    if (currentView && numeric(elapsed)) currentView.elapsed_seconds = elapsed;
    receivedAt = Date.now();
    lastError = true;
    text("connection-notice", t(...messages));
    el("connection-notice").hidden = false;
    text("connection-text", currentView ? t("Connection lost · showing the last record", "连接中断 · 展示最后记录") : t("Not connected", "尚未连接"));
    el("connection-dot").classList.add("offline");
    if (!currentView) {
      text("task-title", t("Waiting to connect", "等待连接任务"));
      text("task-outcome", t("Use the full link returned when you start the local panel.", "请使用本地面板启动时返回的完整链接。"));
      text("status-text", t("Disconnected", "未连接"));
    }
    updateClock();
  }

  async function poll() {
    if (!token) {
      showError("The access token is missing. Reopen the full panel link containing #token= from the launch output.", "链接缺少访问凭据。请从启动结果重新打开带有 #token= 的完整面板链接。");
      return;
    }
    let delay = 3000;
    let retry = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 7000);
    try {
      const response = await fetch("/api/state", { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: controller.signal });
      if (!response.ok) {
        if (response.status === 401 || response.status === 403) {
          retry = false;
          showError("The access token is invalid or has changed. Open the full link returned by the current server.", "访问凭据无效或已更换。请重新打开当前服务返回的完整面板链接。");
          return;
        }
        throw new Error("state unavailable");
      }
      const view = await response.json();
      if (!view || typeof view.enabled !== "boolean") throw new Error("invalid state");
      render(view);
      if (!view.enabled || view.task?.finished_at) delay = 8000;
    } catch (_error) {
      showError("Cannot read local records right now. Check that the panel server is running. Updates resume when it reconnects.", "暂时无法读取本地任务记录。请确认面板服务仍在运行；连接恢复后会自动同步。");
      delay = 5000;
    } finally {
      clearTimeout(timeout);
      if (retry) pollTimer = setTimeout(poll, document.hidden ? Math.max(delay, 8000) : delay);
    }
  }

  function showToast(message) {
    text("toast", message);
    el("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el("toast").hidden = true; }, 4500);
  }

  function setCompact(enabled) {
    document.body.classList.toggle("compact", enabled);
    el("compact-button").setAttribute("aria-pressed", String(enabled));
    text("compact-button", enabled ? t("Expand", "展开") : t("Compact", "紧凑"));
  }

  function syncFloating() {
    if (!floatingWindow || floatingWindow.closed) return;
    floatingWindow.document.documentElement.lang = document.documentElement.lang;
    floatingWindow.document.title = t("Expectation Bridge · Floating view", "预期桥 · 浮窗");
    const container = floatingWindow.document.getElementById("floating-content");
    if (!container) return;
    // Clone DOM nodes already rendered with textContent; no markup is evaluated.
    const heading = document.querySelector(".task-heading").cloneNode(true);
    const notice = el("connection-notice").cloneNode(true);
    const timePanel = document.querySelector(".time-panel").cloneNode(true);
    const planPanel = document.querySelector(".plan-panel").cloneNode(true);
    const clarificationPanel = el("clarification-panel").cloneNode(true);
    const choices = el("clarification-panel").querySelectorAll("button");
    clarificationPanel.querySelectorAll("button").forEach((button, index) => { button.onclick = () => choices[index].click(); });
    const main = document.createElement("main");
    main.append(notice, heading, clarificationPanel, timePanel, planPanel);
    container.replaceChildren(main);
  }

  async function openFloating() {
    if (floatingWindow && !floatingWindow.closed) { floatingWindow.focus(); return; }
    let popup;
    let pictureInPicture = false;
    if ("documentPictureInPicture" in window) {
      try {
        popup = await window.documentPictureInPicture.requestWindow({ width: 430, height: 630 });
        pictureInPicture = true;
      } catch (_error) {
        // Browser support or permissions can prevent PiP. The popup remains useful.
      }
    }
    popup ||= window.open("", "", "popup=yes,width=450,height=760,resizable=yes,scrollbars=yes");
    if (!popup) {
      showToast(t("Your browser blocked the floating window. Allow popups for this site and try again.", "浏览器拦截了浮窗。允许此站点弹出窗口后再试。"));
      return;
    }
    floatingWindow = popup;
    popup.document.title = t("Expectation Bridge · Floating view", "预期桥 · 浮窗");
    const css = document.querySelector("style")?.cloneNode(true) || document.querySelector('link[rel="stylesheet"]').cloneNode(true);
    if (css.tagName === "LINK") css.href = new URL(css.getAttribute("href"), location.href).href;
    popup.document.head.append(css);
    popup.document.body.className = "compact floating";
    const container = popup.document.createElement("div");
    container.id = "floating-content";
    container.className = "shell";
    popup.document.body.append(container);
    if (!pictureInPicture) popup.opener = null;
    popup.addEventListener("pagehide", () => { if (floatingWindow === popup) floatingWindow = null; }, { once: true });
    syncFloating();
    if (!pictureInPicture) showToast(t("Progress opened in a separate window. Move it wherever you like.", "已打开独立进度窗口，可拖到合适的位置。"));
  }

  function exportReceipt() {
    if (!currentView || !currentView.task) return;
    const task = currentView.task;
    const expectation = task.expectation || {};
    const status = statusNames()[displayStatus(currentView, elapsedNow())];
    const lines = [
      `# ${t("Task record", "任务记录")}: ${task.title}`, "", ...(isDemo ? [t("This is sample data from an interactive demo. No real task was executed.", "这是交互演示的示例数据，未执行真实任务。"), ""] : []), `${t("Exported", "导出时间")}: ${new Date().toLocaleString(window.BridgeLanguage.locale)}`, "",
      `${t("Status", "状态")}: ${status}`, "", `## ${t("Expectations", "预期")}`, "",
      `- ${t("Outcome", "交付目标")}: ${expectation.outcome || t("Not recorded yet", "尚未记录")}`,
      `- ${t("Scope", "工作范围")}: ${expectation.scope || t("Not recorded yet", "尚未记录")}`,
      `- ${t("Depth of work", "完成深度")}: ${expectation.depth || t("Not recorded yet", "尚未记录")}`, "",
      `## ${t("Time record", "时间记录")}`, "",
      `- ${t("First total estimate", "首次预计总时长")}: ${task.initial_forecast ? rangeText(task.initial_forecast) : t("No estimate yet", "尚无预测")}`,
      `- ${t("Latest total estimate", "最新预计总时长")}: ${task.forecast ? rangeText(task.forecast) : t("No estimate yet", "尚无预测")}`,
      `- ${t("Elapsed", "已记录时间")}: ${duration(elapsedNow(), true)} (${task.clock ? t("since plan record, known pauses excluded", "从计划登记起，已知等待另计") : t("since first record, including waiting; earlier time excluded", "从首次登记起，包含等待；此前耗时未计入")})`,
      `- ${t("Learning", "学习状态")}: ${el("learning-status").textContent} · ${el("learning-detail").textContent}`,
      `- ${t("Estimate basis", "估算依据")}: ${task.forecast && task.forecast.basis || t("Not recorded yet", "尚未记录")}`, "",
      `## ${t("Original plan", "原计划阶段")}`, "", ...array(task.plan).map((step) => `- [${step.status === "completed" ? "x" : " "}] ${step.label} (${stepNames()[step.status] || t("Awaiting update", "待更新")})`), "",
      `## ${t("Expectation evidence", "预期依据")}`, "", ...array(expectation.evidence).map((item) => `- ${valueText(item)}`), "",
      `## ${t("Revision history", "修订记录")}`, "", ...array(task.revisions).map((revision) => `- ${clockText(revision.updated_at || revision.recorded_at || revision.at || revision.created_at)} ${revision.reason || t("Record updated", "记录更新")}${revision.forecast ? `; ${t("estimated total", "预计总时长")} ${rangeText(revision.forecast)}` : ""}`), ""
    ];
    if (task.clarification || array(expectation.unresolved).length) {
      lines.push(`## ${t("Needs clarification", "待澄清")}`, "", task.clarification && task.clarification.question || array(expectation.unresolved).map(valueText).join("; "), "");
    }
    if (array(task.completion_evidence).length) {
      lines.push(`## ${t("Evidence of completion", "完成依据")}`, "", ...task.completion_evidence.map((item) => `- ${valueText(item)}`), "");
    }
    lines.push("---", isDemo ? t("This record is a browser example for evaluating the experience.", "本记录来自浏览器示例，供验收反馈方式。") : t("This receipt reflects task records supplied by the original agent.", "本记录是原 agent 登记的任务状态。"), t("Time estimates can be revised. Stage counts do not represent a percentage of the work.", "时间为可修订的估计，阶段数量不代表工作量百分比。"), "");
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${t("expectation-bridge", "预期桥")}-${String(task.title).replace(/[\\/:*?"<>|\u0000-\u001f]/g, "-").slice(0, 70)}-${t("receipt", "回执")}.md`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast(t("Task record exported.", "已导出当前任务记录。"));
  }

  el("compact-button").addEventListener("click", () => setCompact(!document.body.classList.contains("compact")));
  el("float-button").addEventListener("click", openFloating);
  el("export-button").addEventListener("click", exportReceipt);
  document.querySelector(".brand").addEventListener("click", (event) => { event.preventDefault(); setCompact(false); window.scrollTo({ top: 0, behavior: "smooth" }); });
  window.addEventListener("beforeunload", () => { clearTimeout(pollTimer); if (floatingWindow && !floatingWindow.closed) floatingWindow.close(); });
  window.addEventListener("bridge-view-rendered", syncFloating);
  window.addEventListener("bridge-demo-disconnect", () => showError("Demo connection lost. Showing the last record.", "演示连接中断，显示最后记录。"));
  window.addEventListener("bridge-languagechange", () => {
    el("toast").hidden = true;
    setCompact(document.body.classList.contains("compact"));
    const error = connectionError;
    if (!isDemo && currentView) {
      currentView.elapsed_seconds = elapsedNow();
      render(currentView);
    }
    if (error) showError(...error);
  });
  setCompact(compactOnLoad);
  setInterval(updateClock, 1000);
  if (isDemo) window.ExpectationDemo.mount(render);
  else poll();
})();
