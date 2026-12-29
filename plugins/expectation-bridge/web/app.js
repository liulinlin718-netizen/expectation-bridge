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
  let lastPaint = 0;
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
  const text = (id, value) => {
    const node = el(id);
    const next = String(value ?? "");
    if (node.textContent !== next) node.textContent = next;
  };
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
    if (lower < 60) return t(`Up to ${duration(upper)}`, `${duration(upper)}内`);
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
    if (view.status === "recorded") return "recorded";
    if (["waiting", "paused", "unknown"].includes(view.clock_mode)) return view.clock_mode;
    if (view.activity_state === "turn_stopped") return "turn_stopped";
    if (view.forecast_stale || (task.forecast && numeric(elapsed) && elapsed >= task.forecast.max_seconds)) return "stale";
    if (!task.forecast) return "estimating";
    if (view.needs_refresh) return "stale";
    if (!isDemo && view.activity_state === "unknown" && !task.clock) return "recorded";
    return "running";
  }

  function finishWindow(remaining) {
    const now = new Date();
    const local = seconds => {
      const date = new Date(now.getTime() + seconds * 1000);
      if (Number.isNaN(date.valueOf())) return "";
      const time = date.toLocaleTimeString(window.BridgeLanguage.locale,
        { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
      if (date.toDateString() === now.toDateString()) return time;
      const tomorrow = new Date(now);
      tomorrow.setDate(now.getDate() + 1);
      return (date.toDateString() === tomorrow.toDateString()
        ? t("Tomorrow", "明天") : (date.getMonth() + 1) + "/" + date.getDate()) + " " + time;
    };
    const start = local(remaining.min_seconds);
    const end = local(remaining.max_seconds);
    if (!start || !end) return "";
    if (remaining.max_seconds < 60) return t("Within a minute", "一分钟内");
    if (remaining.min_seconds < 60) return t("By " + end, end + " 前");
    if (start === end) return t("Around ", "约 ") + end;
    const day = start.split(" ")[0] + " ";
    return start + "–" + (end.startsWith(day) ? end.slice(day.length) : end);
  }

  function updateClock() {
    if (!currentView) return;
    const view = currentView;
    const task = view.task;
    const elapsed = elapsedNow();
    const status = displayStatus(view, elapsed);
    const ready = status === "ready";
    const running = status === "running";
    const last = !lastError && view.enabled && view.last_estimate;
    const forecast = task?.forecast;
    const live = forecast && numeric(elapsed) && (ready || running);
    const estimate = live && {
      min_seconds: Math.max(0, forecast.min_seconds - elapsed),
      max_seconds: Math.max(0, forecast.max_seconds - elapsed)
    };
    el("status-badge").dataset.status = status;
    text("status-text", status === "disabled" && !task ? t("Not enabled", "未启用") : statusNames()[status]);
    const stage = array(task?.plan).find(step => step.status === "in_progress");
    const pending = view.pending_verification && !lastError;
    text("current-stage", pending ? t("Steps done · verification pending", "步骤已完成 · 待验收")
      : stage && (running || status === "estimating") ? t("Now · ", "正在做 · ") + stage.label : "");
    el("time-panel").hidden = !task || ["needs_clarification", "completed", "cancelled", "failed"].includes(task.status);
    if (!isDemo) renderAction(status);
    if (el("time-panel").hidden) {
      for (const id of ["forecast-basis", "time-note", "finish-time", "remaining-time", "budget-reference", "total-time", "paused-time", "elapsed-time", "change-note", "timeline-range"]) text(id, "");
      syncFloating();
      return;
    }
    const initial = initialEstimate(task);
    const changed = !!task.budget?.remaining || (forecast && (!initial ||
      ["min_seconds", "max_seconds"].some(k => initial[k] !== forecast[k])));
    const calibrated = task.budget?.learning?.mode === "applied" && !changed;
    const needsTime = !forecast && (ready || status === "estimating" || status === "recorded");
    const totalFirst = ready || needsTime;
    const finish = estimate ? finishWindow(estimate) : "";
    const panel = el("time-panel");
    panel.dataset.state = status;
    panel.setAttribute("aria-label", t("Time estimate", "时间预算"));
    panel.querySelector(".total-block").hidden = !totalFirst;
    panel.querySelector(".remaining-block").hidden = totalFirst;
    panel.querySelector(".finish-block").hidden = !finish;
    panel.querySelector(".elapsed-block").hidden = ready || status === "recorded";
    text("elapsed-time", duration(elapsed, true));
    text("total-time", totalFirst && live ? rangeText(forecast) : t("Uncertain", "时间待定"));
    text("remaining-label", last ? last.kind === "total" ? t("Recorded total", "登记时总预算") : t("Remaining at last update", "上次预计还需")
      : running ? t("Remaining", "预计还需") : t("Next update", "下一步"));
    text("finish-label", ready ? t("If started now · local time", "现在开始，预计完成于") : t("Estimated finish · local time", "预计完成 · 本地时间"));
    text("finish-time", finish);
    const labels = {
      waiting: t("Waiting for you", "等你回复"),
      paused: t("On pause", "已暂停"),
      interrupted: t("On hold", "等待恢复"),
      stale: t("Awaiting revision", "等待重估"),
      disconnected: t("Reconnecting", "等待重连"),
      turn_stopped: t("Turn ended", "本轮已结束")
    };
    text("remaining-time", last ? rangeText(last) : running && live ? rangeText(estimate) : labels[status] || t("Awaiting update", "等待确认"));
    const notes = {
      waiting: task.clock?.reason || t("Reply in the original chat to continue.", "请在原对话回复后继续。"),
      paused: task.clock?.reason || t("The timer is paused.", "已暂停执行计时。"),
      interrupted: t("Resume in the original chat for a fresh estimate.", "回到原对话继续后，重新估计剩余时间。"),
      stale: forecast && elapsed >= forecast.max_seconds
        ? t("The estimate has passed. Work is still open.", "已经超过预计时间，任务尚未完成。")
        : t("The scope or timing changed. A new estimate is needed.", "范围或计时发生了变化，原预算已失效。"),
      unknown: t("Activity is unconfirmed. The clock is paused.", "尚未确认任务是否继续，已暂停计时。"),
      disconnected: t("Time is frozen at the last update.", "已冻结在断开前的执行时间。"),
      turn_stopped: t("The task has no confirmed result yet.", "本轮结束，尚未确认交付。"),
      recorded: t("Live activity unconfirmed. This estimate stays fixed.", "执行状态待确认，按最近登记显示。")
    };
    text("time-note", [last && clockText(last.at), notes[status]].filter(Boolean).join(" · "));
    const tag = needsTime ? t("Checking", "等待估算") : !live ? "" : changed ? t("Revised", "已重估")
      : calibrated ? t("Locally adjusted", "已用本地历史校准") : t("From plan", "来自计划");
    text("forecast-tag", tag);
    text("budget-reference", !ready && initial && (changed || status === "stale")
      ? t("First estimate ", "最初预计 ") + rangeText(initial)
      : changed && forecast && !initial ? t("No initial estimate", "登记时未估时") : "");
    panel.querySelector(".budget-label").hidden = !tag && !el("budget-reference").textContent;
    const reason = task.revisions?.at(-1)?.reason;
    text("forecast-basis", live || (last && forecast) ? forecast.basis : needsTime ? reason && !isDemo ? reason :
        task.expectation?.evidence?.[0] || t("Checking the plan before estimating.", "先核对任务范围再估时。") : "");
    const raw = task.budget?.initial_raw;
    text("change-note", live && calibrated && raw
      ? t("Original plan ", "原计划 ") + rangeText(raw) + t(" · comparable tasks ", " · 参考同类任务 ") + task.budget.learning.sample_count
      : "");
    panel.querySelector(".time-info").hidden = !live && !needsTime && !last;
    const waiting = ["waiting", "paused"].includes(view.clock_mode);
    const delta = !lastError && waiting ? Math.max(0, (Date.now() - receivedAt) / 1000) : 0;
    const waitLabel = task.clock && !ready && (waiting || view.paused_seconds)
      ? t("Waiting excluded · ", "等待时间另计 · ") + duration((view.paused_seconds || 0) + delta, true) : "";
    text("paused-time", [waitLabel, view.timing_complete === false ? t("Timing incomplete", "时间记录不完整") : ""].filter(Boolean).join(" · "));
    renderTimeline(live ? forecast : null, elapsed);
    syncFloating();
  }

  function renderTimeline(forecast, elapsed) {
    el("budget-timeline").hidden = !forecast;
    if (!forecast) return;
    const end = forecast.max_seconds;
    const percent = value => Math.min(100, value / end * 100) + "%";
    el("timeline-band").style.left = percent(forecast.min_seconds);
    el("timeline-band").style.width = percent(forecast.max_seconds - forecast.min_seconds);
    el("timeline-marker").style.left = percent(elapsed);
    el("timeline-spent").style.width = percent(elapsed);
    text("timeline-range", currentView.before_work ? t("Finish window", "预计完成区间")
      : t("Estimated total ", "预计总用时 ") + rangeText(forecast));
    text("timeline-end", duration(end));
    el("budget-timeline").setAttribute("aria-label", t("Elapsed ", "已执行 ") + duration(elapsed, true) +
      t(", estimated total ", "，预计总用时 ") + rangeText(forecast));
  }

  function renderLearning(view) {
    const learning = view.task && view.task.budget && view.task.budget.learning || {};
    const settings = view.learning_settings || {};
    const summary = view.learning_summary || {};
    const current = summary.current;
    const finished = !!view.task?.finished_at;
    const mode = !settings.enabled || !view.enabled ? "off"
      : summary.mode === "unavailable" || learning.mode === "unavailable" ? "unavailable"
      : settings.applies_to_current_task === false ? "next_task"
      : current?.status === "excluded" ? "ineligible"
      : current?.status === "eligible" ? "included"
      : !isDemo && finished && learning.mode !== "off" ? "unconfirmed"
      : learning.mode || "collecting";
    const modes = { included: t("Included", "本次已计入"), unconfirmed: t("Unconfirmed", "未确认计入"), off: t("Off", "已关闭"), ineligible: t("Not eligible", "本次不用于学习"), collecting: t("Collecting", "积累记录"), observing: t("Observing", "观察效果"), applied: t("Applied", "已用于校准"), next_task: t("Next task", "下个任务生效"), unavailable: t("Unavailable", "暂不可用") };
    const scopes = { thread: t("This conversation", "当前对话"), project: t("This local project", "当前本地项目"), machine: t("This machine", "本机") };
    text("learning-status", modes[mode] || modes.collecting);
    const scope = scopes[settings.scope || "thread"];
    const comparable = current?.comparable ?? learning.sample_count ?? 0;
    const descriptions = {
      off: t("Optional local statistics. Choose a scope in your chat to enable learning.", "学习为可选项。在原对话里指定学习范围后开启。"),
      ineligible: t("This sample is excluded from future adjustments.", "这条记录不参与后续预算校准。"),
      unconfirmed: t("No saved result was confirmed for this task.", "没有查到这个任务可用的学习结果。"),
      next_task: t(`${scope} is selected for future tasks. The current estimate is unchanged.`, `下个任务起使用${scope}的统计。当前预算保持不变。`),
      unavailable: t("Local statistics are unavailable. Keep the plan estimate.", "暂时读不到本地统计，继续使用原计划预算。")
    };
    text("learning-description", descriptions[mode] || t(`${scope} · ${comparable} comparable results.`, `${scope} · 已有 ${comparable} 个同类结果。`));
    const counts = summary.counts || {};
    text("learning-counts", settings.enabled && view.enabled ? t(`Usable ${counts.eligible || 0} · excluded ${counts.excluded || 0} · pending ${counts.pending || 0}`, `可用 ${counts.eligible || 0} · 排除 ${counts.excluded || 0} · 未完成 ${counts.pending || 0}`) : "");
    const raw = view.task && view.task.budget && view.task.budget.initial_raw;
    const originalScope = scopes[learning.scope] || t("No learning scope", "未使用历史作用域");
    const minSamples = summary.min_samples;
    const minChecks = summary.min_comparisons;
    const left = minSamples - comparable;
    const checks = minChecks - (current?.comparisons ?? learning.comparisons ?? 0);
    text("learning-next", ["collecting", "included"].includes(mode) && left > 0
      ? t(`At least ${left} more comparable results before testing an adjustment.`, `还需至少 ${left} 个同类结果，才开始对照验证。`)
      : ["observing", "included"].includes(mode) && checks > 0
      ? t(`At least ${checks} more comparisons before an adjustment can be used.`, `还需至少 ${checks} 次对照，才可能采用校准。`)
      : mode === "included" ? t("The next similar task will check whether adjustments helped.", "下次同类任务会检查校准是否改善了估计。")
      : mode === "observing" ? t("No consistent improvement yet. Keeping the plan estimate.", "校准效果还不够稳定，继续使用原计划预算。")
      : mode === "applied" && raw ? t("Original estimate ", "校准前 ") + rangeText(raw) + " → " + rangeText(view.task.budget.initial_display || view.task.initial_forecast) : "");
    text("learning-detail", raw ? t(`Original budget: ${rangeText(raw)}. Candidate factor: ${learning.factor || 1}×. ${learning.comparisons || 0} prior comparisons. Original scope: ${originalScope}.`, `原始预算：${rangeText(raw)}。候选校准倍率：${learning.factor || 1}×；已有 ${learning.comparisons || 0} 次事前对照。原估计作用域：${originalScope}。`) : t("History helps calibrate a justified estimate; it does not manufacture one.", "历史用于校准有依据的预算，不会凭空生成估时。"));
    const base = learning.baseline_metrics, candidate = learning.candidate_metrics;
    const reasons = { learning_stopped: t("learning was stopped", "已中途关闭学习"), estimate_after_start: t("estimate made after work began", "开始工作后补的估计"), estimate_timing_unknown: t("estimate timing unconfirmed", "估计是否在开工前未确认"), timing_unconfirmed: t("timing unconfirmed", "计时未确认"), unobserved_interval: t("unobserved interval", "存在未观察时段"), scope_changed: t("scope changed", "交付范围变化"), model_unknown: t("model identity unavailable", "模型标识未知"), model_changed: t("model changed", "运行模型变化"), no_initial_budget: t("no initial estimate", "无事前预算"), invalid_duration: t("invalid duration", "时间记录无效"), clock_reversed: t("clock changed", "系统时钟变化"), cancelled: t("cancelled", "已取消"), failed: t("failed", "未成功交付") };
    const explain = codes => codes.split(",").map(code => reasons[code] || code).join(" / ");
    const currentReason = explain(current?.reason || learning.reason || "");
    if (mode === "ineligible" && currentReason) text("learning-next", t("Reason · ", "原因 · ") + currentReason);
    const exclusions = Object.entries(summary.exclusions || {}).map(([codes, count]) => `${explain(codes)} × ${count}`);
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
      const paused = step.status === "in_progress" && (lastError || currentView.status === "recorded" || ["cancelled", "failed"].includes(task.status) || !currentView.enabled || ["waiting", "paused", "unknown"].includes(currentView.clock_mode) || task.status === "interrupted" || currentView.activity_state === "turn_stopped");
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
      state.textContent = paused && ["cancelled", "failed"].includes(task.status) ? statusNames()[task.status]
        : paused && currentView.status === "recorded" ? t("Recorded", "已登记")
        : paused ? (!currentView.enabled ? t("Turned off", "已停用") : task.status === "interrupted" ? t("Interrupted", "已中断") : t("Paused", "待续")) : stepNames()[step.status] || t("Awaiting update", "待更新");
      row.append(icon, label, state);
      return row;
    }));
  }

  function initialEstimate(task) {
    return task?.budget && "initial_display" in task.budget ? task.budget.initial_display : task?.initial_forecast;
  }

  function renderRevisions(task) {
    const revisions = array(task && task.revisions);
    const latest = revisions[revisions.length - 1];
    text("revision-number", task && task.revision ? t(`Revision ${task.revision}`, `版本 ${task.revision}`) : t("No revisions yet", "尚无修订"));
    text("revision-reason", latest && latest.reason || task && task.reason || t("When something changes, explain why and update expectations.", "有实质变化时，说明原因并更新预期。"));
    const initial = initialEstimate(task);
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
    if (isDemo || lastError || !currentView || currentView.updated_at !== view.updated_at ||
        currentView.task?.revision !== view.task?.revision || currentView.enabled !== view.enabled) lastPaint++;
    currentView = view;
    receivedAt = Date.now();
    lastError = false;
    connectionError = null;
    const task = view.task;
    const expectation = task && task.expectation || {};
    text("task-title", task && task.clarification?.question === task.title ? t("Confirm the scope", "确认任务范围") : task && task.title || (view.enabled ? t("Waiting for a task record", "等待任务登记") : t("Not enabled for this chat", "这个对话尚未启用")));
    const stopped = ["failed", "cancelled"].includes(task?.status);
    const outcome = stopped ? task.revisions?.at(-1)?.reason : expectation.outcome;
    el("task-outcome").classList.toggle("stop-reason", stopped);
    text("task-outcome", outcome || (view.enabled ? t("The plan will appear here when recorded.", "登记计划后，进度会自动显示在这里。") : t("This panel only reads task records.", "这个面板只读取任务记录。")));
    el("task-outcome").hidden = !!task && (task.title === outcome || !outcome);
    text("task-scope", expectation.scope || t("Not recorded yet", "尚未记录"));
    text("task-depth", expectation.depth || t("Not recorded yet", "尚未记录"));
    const evidence = array(expectation.requirements || expectation.evidence);
    const pending = expectation.requirements && !stopped && task.status !== "completed";
    text("evidence-label", pending ? t("To verify", "待验收") : expectation.requirements
      ? t("Agreed requirements", "约定的交付要求") : t("Why these expectations?", "查看预期依据"));
    renderList(el("expectation-evidence"), evidence);
    text("evidence-count", evidence.length ? t(`· ${evidence.length}`, `· ${evidence.length} 条`) : t("· none yet", "· 尚未记录"));
    const clarification = task && task.clarification;
    const unresolved = array(expectation.unresolved);
    const needsClarification = task && task.status === "needs_clarification";
    el("clarification-panel").hidden = !needsClarification;
    document.querySelector(".content-grid").hidden = !task || needsClarification;
    document.querySelector(".plan-panel").hidden = !task || needsClarification;
    text("clarification-question", clarification && clarification.question || unresolved.map(valueText).join("；") || t("Confirm the scope and depth in your original chat.", "请在原对话中确认任务的范围与完成深度。"));
    renderChoices(clarification?.options);
    renderPlan(task);
    renderLearning(view);
    text("timing-basis", !task ? "" : task.clock ? t("Timing begins at the plan record and excludes known pauses.", "从登记计划起算，已知等待时间单独记录。") : t("Legacy record: includes waiting; excludes time before the first record.", "旧版记录：包含等待，首次登记前的耗时未计入。"));
    const completion = array(task && task.completion_evidence);
    el("completion-panel").hidden = !task || task.status !== "completed" || completion.length === 0;
    renderList(el("completion-evidence"), completion);
    renderRevisions(task);
    el("export-button").disabled = !task;
    document.querySelector(".revision-panel").hidden = !task || task.revisions.length < 2;
    el("live-mode").hidden = isDemo || !view.enabled;
    if (!view.enabled) text("live-mode", "");
    if (!isDemo && view.enabled) {
      text("live-mode", t("Tracking this chat", "本对话记录已开启") + " · " +
        (view.last_prompt_at ? t("Last prompt event ", "最近收到消息事件 ") + clockText(view.last_prompt_at)
          : t("No prompt events yet. Use the full skill name or check /hooks.", "尚未收到消息事件。可用完整技能名，或在 /hooks 中检查。")));
    }
    text("connection-text", isDemo ? t("Sample data · only in this page", "演示数据 · 仅保存在本页") : view.enabled ? t("Connected to local records", "本地记录已连接") : t("Connected · not enabled for this chat", "本地记录已连接 · 本对话未启用"));
    el("connection-dot").classList.remove("offline");
    const hookText = !isDemo && view.last_hook ? t(` · Last event ${clockText(view.last_hook)}`, ` · 最近事件 ${clockText(view.last_hook)}`) : "";
    text("updated-text", (task && task.updated_at ? t(`Updated ${clockText(task.updated_at)}`, `记录更新于 ${clockText(task.updated_at)}`) : t("Progress follows task records", "进度由任务记录同步")) + hookText);
    el("connection-notice").hidden = true;
    el("clarification-options").querySelectorAll("button").forEach(button => { button.disabled = false; });
    document.title = `${task && task.title || t("Task progress", "任务进度")} · ${t("Expectation Bridge", "预期桥")}`;
    updateClock();
  }

  function showError(...messages) {
    connectionError = messages;
    const elapsed = elapsedNow();
    if (currentView && numeric(elapsed)) currentView.elapsed_seconds = elapsed;
    receivedAt = Date.now();
    lastError = true;
    if (currentView) renderPlan(currentView.task);
    lastPaint++;
    text("connection-notice", t(...messages));
    el("connection-notice").hidden = false;
    text("connection-text", currentView ? t("Connection lost · showing the last record", "连接中断 · 展示最后记录") : t("Not connected", "尚未连接"));
    el("connection-dot").classList.add("offline");
    el("clarification-options").querySelectorAll("button").forEach(button => { button.disabled = true; });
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
    clearTimeout(pollTimer);
    pollTimer = null;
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

  const skill = "$expectation-bridge:expectation-bridge ";
  async function copyToChat(value, field, feedback = showToast) {
    try {
      await field.ownerDocument.defaultView.navigator.clipboard.writeText(value);
      field.hidden = true;
      feedback(t("Copied. Paste in Codex to send.", "已复制，回到 Codex 粘贴后发送。"));
    } catch {
      field.hidden = false;
      field.value = value;
      field.focus();
      field.select();
      feedback(t("Select the text and copy it manually.", "请手动复制选中的文字，再到 Codex 发送。"));
    }
  }

  function setupPrompt() {
    const input = el("sample-task");
    const dialog = el("try-dialog");
    const refresh = () => {
      const tracking = dialog.querySelector("input:checked").value === "track";
      const prefix = tracking ? t("Enable tracking in this chat. ", "开启本对话记录。") : "";
      text("mode-help", tracking
        ? t("Save this chat’s progress locally. Learning remains off in a new chat.", "只记录新对话的任务进度，学习另行开启。")
        : t("Ask or estimate before work, without tracking in a new chat.", "开工前追问或告知时间，在新对话里不保存任务记录。"));
      text("sample-prompt", skill + prefix + input.value.trim());
      el("copy-prompt").disabled = !input.value.trim();
      el("manual-prompt").hidden = true;
      text("copy-result", "");
    };
    dialog.addEventListener("input", refresh);
    dialog.addEventListener("close", () => {
      input.value = el("manual-prompt").value = "";
      text("sample-prompt", "");
    });
    window.addEventListener("bridge-languagechange", () => el("close-try").setAttribute("aria-label", t("Close", "关闭")));
    el("close-try").setAttribute("aria-label", t("Close", "关闭"));
    el("copy-prompt").onclick = () => copyToChat(el("sample-prompt").textContent, el("manual-prompt"),
      message => text("copy-result", message));
    return request => {
      input.value = request;
      dialog.querySelector("input[value=once]").checked = true;
      refresh();
      dialog.showModal();
    };
  }

  function renderAction(status) {
    const box = el("next-action");
    if (box.dataset.state === status && box.lang === document.documentElement.lang) return;
    const action = {
      disabled: [t("Start in this chat", "在当前对话开启"), t("Track only the conversation where you send this prompt.", "把开启指令发送到原对话，其他对话保持不变。"),
        t("Copy enable prompt", "复制开启指令"), t("Enable tracking in this chat.", "开启本对话记录。")],
      empty: [t("Ready for your next task", "可以开始下一项任务了"), t("Paste the prefix in the original chat and add your task.", "复制技能名，在原对话里粘贴并接着写下任务。"),
        t("Copy skill name", "复制技能名"), ""],
      stale: [t("Request a new estimate", "需要更新预计时间"), t("The panel cannot send a request or interrupt work.", "面板不会打断任务。需要时可在原对话询问。"),
        t("Copy question", "复制进度询问"), t("What changed, and how long is likely left? Keep the agreed scope.", "现在做到哪一步了？请说明变化并更新剩余时间，保持原范围。")],
      unknown: [t("Check the original chat", "回到原对话确认"), t("The panel has no new activity signal.", "面板尚未收到新的执行记录。"),
        t("Copy status request", "复制状态询问"), t("Check the current task and what remains.", "查看当前任务状态和剩余工作。")]
    };
    const row = action[status];
    box.hidden = !row;
    box.dataset.state = status;
    box.lang = document.documentElement.lang;
    el("manual-copy").hidden = true;
    el("manual-copy").value = "";
    if (!row) return;
    text("action-title", row[0]);
    text("action-help", row[1]);
    text("copy-action", row[2]);
    el("copy-action").onclick = () => copyToChat(skill + row[3], el("manual-copy"));
  }

  function renderChoices(choices) {
    const list = el("clarification-options");
    const items = array(choices);
    if (isDemo) {
      list.replaceChildren();
      return;
    }
    text("answer-help", items.length
      ? t("Select to copy an answer, then paste it in the original chat. Nothing is sent here.", "点选答案可复制，请回到原对话粘贴发送。面板不会自动提交。")
      : t("Reply in the original chat.", "请在原对话里回复。"));
    if (items.length === list.children.length && items.every((label, i) => list.children[i].textContent === label)) return;
    el("answer-copy").hidden = true;
    el("answer-copy").value = "";
    list.replaceChildren(...items.map(label => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.onclick = () => copyToChat(label, el("answer-copy"));
      item.append(button);
      return item;
    }));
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
    const same = container.dataset.render === String(lastPaint) && container.dataset.state === el("status-badge").dataset.status;
    if (same) {
      for (const id of ["remaining-time", "elapsed-time", "paused-time", "finish-time"]) {
        const value = floatingWindow.document.getElementById(id);
        if (value) value.textContent = el(id).textContent;
      }
      for (const id of ["timeline-spent", "timeline-marker"]) {
        const node = floatingWindow.document.getElementById(id);
        if (node) node.style.cssText = el(id).style.cssText;
      }
      return;
    }
    container.dataset.render = String(lastPaint);
    container.dataset.state = el("status-badge").dataset.status || "";
    // Clone DOM nodes already rendered with textContent; no markup is evaluated.
    const heading = document.querySelector(".task-heading").cloneNode(true);
    const notice = el("connection-notice").cloneNode(true);
    const timePanel = document.querySelector(".time-panel").cloneNode(true);
    const planPanel = document.querySelector(".plan-panel").cloneNode(true);
    if (currentView?.task?.status === "completed") {
      planPanel.replaceChildren(el("completion-evidence").cloneNode(true));
    }
    const clarificationPanel = el("clarification-panel").cloneNode(true);
    const choices = el("clarification-panel").querySelectorAll("button");
    clarificationPanel.querySelectorAll("button").forEach((button, index) => {
      button.onclick = isDemo ? () => choices[index].click() : () => copyToChat(
        button.textContent, clarificationPanel.querySelector("#answer-copy"),
        message => { clarificationPanel.querySelector("#answer-help").textContent = message; });
    });
    const main = document.createElement("main");
    main.append(notice, heading, clarificationPanel, timePanel, planPanel);
    container.replaceChildren(main);
  }

  async function openFloating() {
    if (floatingWindow && !floatingWindow.closed) { floatingWindow.focus(); return; }
    let popup;
    let pictureInPicture = false;
    if (window.documentPictureInPicture) {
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
    const initial = initialEstimate(task);
    const lines = [
      `# ${t("Task record", "任务记录")}: ${task.title}`, "", ...(isDemo ? [t("This is sample data from an interactive demo. No real task was executed.", "这是交互演示的示例数据，未执行真实任务。"), ""] : []), `${t("Exported", "导出时间")}: ${new Date().toLocaleString(window.BridgeLanguage.locale)}`, "",
      `${t("Status", "状态")}: ${status}`, "", `## ${t("Expectations", "预期")}`, "",
      `- ${t("Outcome", "交付目标")}: ${expectation.outcome || t("Not recorded yet", "尚未记录")}`,
      `- ${t("Scope", "工作范围")}: ${expectation.scope || t("Not recorded yet", "尚未记录")}`,
      `- ${t("Depth of work", "完成深度")}: ${expectation.depth || t("Not recorded yet", "尚未记录")}`, "",
      `## ${t("Time record", "时间记录")}`, "",
      `- ${t("First total estimate", "首次预计总时长")}: ${initial ? rangeText(initial) : t("No initial estimate", "登记时未估时")}`,
      `- ${t("Latest total estimate", "最新预计总时长")}: ${task.forecast ? rangeText(task.forecast) : t("No estimate yet", "尚无预测")}`,
      `- ${t("Elapsed", "已记录时间")}: ${duration(elapsedNow(), true)} (${task.clock ? t("since plan record, known pauses excluded", "从计划登记起，已知等待另计") : t("since first record, including waiting; earlier time excluded", "从首次登记起，包含等待；此前耗时未计入")})`,
      `- ${t("Learning", "学习状态")}: ${el("learning-status").textContent} · ${el("learning-detail").textContent}`,
      `- ${t("Estimate basis", "估算依据")}: ${task.forecast && task.forecast.basis || t("Not recorded yet", "尚未记录")}`, "",
      `## ${t("Current plan", "当前计划阶段")}`, "", ...array(task.plan).map((step) => `- [${step.status === "completed" ? "x" : " "}] ${step.label} (${stepNames()[step.status] || t("Awaiting update", "待更新")})`), "",
      `## ${el("evidence-label").textContent}`, "", ...array(expectation.requirements || expectation.evidence).map((item) => `- ${valueText(item)}`), "",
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
  window.addEventListener("bridge-view-rendered", () => { lastPaint++; syncFloating(); });
  window.addEventListener("bridge-demo-disconnect", () => showError("Demo connection lost. Showing the last record.", "演示连接中断，显示最后记录。"));
  window.addEventListener("bridge-languagechange", () => {
    lastPaint++;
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
  if (isDemo) {
    window.ExpectationDemo.mount(render, setupPrompt());
  } else {
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && pollTimer) poll();
    });
    poll();
  }
})();
