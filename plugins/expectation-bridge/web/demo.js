"use strict";

// Shared UI language, selected explicitly in the URL. Task records are never translated.
window.BridgeLanguage = (() => {
  let language = new URLSearchParams(location.search).get("lang") === "zh" ? "zh" : "en";
  const t = (en, zh) => language === "zh" ? zh : en;
  function apply() {
    document.documentElement.lang = language === "zh" ? "zh-CN" : "en";
    document.querySelectorAll("[data-zh]").forEach((node) => {
      node.dataset.en ??= node.textContent;
      node.textContent = t(node.dataset.en, node.dataset.zh);
    });
    document.querySelectorAll("[data-title-zh]").forEach((node) => {
      node.dataset.titleEn ??= node.title;
      node.title = t(node.dataset.titleEn, node.dataset.titleZh);
    });
    const button = document.getElementById("language-button");
    button.textContent = t("中文", "EN");
    button.setAttribute("aria-label", t("Switch to Chinese", "切换到英文"));
  }
  document.getElementById("language-button").onclick = () => {
    language = language === "en" ? "zh" : "en";
    const url = new URL(location.href);
    url.searchParams.set("lang", language);
    history.replaceState(null, "", url);
    apply();
    window.dispatchEvent(new Event("bridge-languagechange"));
  };
  apply();
  return { t, get locale() { return language === "zh" ? "zh-CN" : "en-US"; } };
})();

// Preset examples, not a classifier. Bilingual sample fields become plain strings
// before the shared renderer sees them; live records keep the agent's original text.
window.ExpectationDemo = {
  mount(paint) {
    const el = (id) => document.getElementById(id);
    const { t } = window.BridgeLanguage;
    const pair = (en, zh) => ({ en, zh });
    const localize = (value) => {
      if (Array.isArray(value)) return value.map(localize);
      if (!value || typeof value !== "object") return value;
      if ("en" in value && "zh" in value) return t(value.en, value.zh);
      return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, localize(item)]));
    };
    const now = () => new Date().toISOString();
    const plan = (labels) => labels.map((label, i) => ({ id: String(i), label, status: i ? "pending" : "in_progress" }));
    let view, scenario, explanation;
    let elapsed = 0;
    let tick = Date.now();
    const explanations = {
      clear: pair("Scope and completion criteria are clear. Proceed with a revisable estimate; no need to ask about depth again.", "范围和完成标准都明确，直接执行；时间是可修订的估计，无需再问一次做多深。"),
      unclear: pair("“Good shape” has several possible finish lines. Ask one question that changes the work, then use the same plan.", "“弄好”有多种完成标准。先问一个影响工作量的问题，再沿用同一份计划。"),
      unknown: pair("The user's intent is clear, but timing is not. Investigate and show stages without asking the user to estimate the work.", "用户要什么已经明确，耗时还不可靠。继续调查并显示阶段，不把估时问题交给用户。"),
      preview: pair("Deliver a preview first while preserving the agreed scope. A preview does not mean the whole task is complete.", "先交可预览的结果，保留原交付范围。展示预览不等于整个任务完成。")
    };

    function syncTime() {
      if (view.enabled && view.task.status !== "completed") elapsed += (Date.now() - tick) / 1000;
      if (view.enabled) tick = Date.now();
      view.elapsed_seconds = elapsed;
    }

    function show() {
      syncTime();
      const translated = localize(view);
      paint(translated);
      const task = translated.task;
      const active = view.enabled && !["needs_clarification", "interrupted", "completed"].includes(task.status);
      ["advance", "overrun", "revise"].forEach((name) => { el(`demo-${name}`).disabled = !active; });
      el("demo-overrun").disabled = !active || !task.forecast;
      el("demo-interrupt").disabled = !view.enabled || ["completed", "needs_clarification"].includes(task.status);
      el("demo-interrupt").textContent = task.status === "interrupted" ? t("Resume task", "恢复任务") : t("Interrupt task", "中断任务");
      el("demo-toggle").textContent = view.enabled ? t("Turn off for this chat", "停用本对话") : t("Turn on for this chat", "启用本对话");
      const finalStep = task.plan.filter((step) => step.status !== "completed").length === 1;
      el("demo-advance").textContent = finalStep ? t("Verify and deliver", "完成验证并交付") : t("Advance a stage", "推进阶段");
      el("demo-explanation").textContent = localize(explanation);
      el("mode-label").textContent = t("Browser demo", "浏览器演示");
      document.querySelector("#clarification-panel .muted").textContent = t("Try a choice above. For real tasks, reply in the original Codex chat.", "点击上方选项体验；真实任务在原 Codex 对话中确认。");
      if (task.clarification) {
        el("clarification-options").replaceChildren(...task.clarification.options.map((label, index) => {
          const item = document.createElement("li");
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = label;
          button.disabled = !view.enabled;
          button.onclick = () => choose(index);
          item.append(button);
          return item;
        }));
      }
      window.dispatchEvent(new Event("bridge-view-rendered"));
    }

    function revise(reason) {
      const task = view.task;
      task.updated_at = now();
      task.revision += 1;
      if (!task.initial_forecast && task.forecast) task.initial_forecast = { ...task.forecast };
      task.revisions.push({ revision: task.revision, at: task.updated_at, reason, forecast: task.forecast && { ...task.forecast } });
      view.activity_state = task.status === "completed" ? "completed" : task.status === "interrupted" ? "interrupted" : "active";
      show();
    }

    function reset() {
      scenario = el("demo-scenario").value;
      elapsed = 0;
      tick = Date.now();
      const option = el("demo-scenario").selectedOptions[0];
      const prompt = pair(option.dataset.en, option.dataset.zh);
      const task = {
        task_id: "browser-demo", title: pair("Demo · Fix the login bug", "演示 · 修复登录故障"), status: "running",
        started_at: now(), updated_at: now(), finished_at: null, timing_basis: "first_record",
        expectation: { outcome: pair("Restore login and verify valid and invalid inputs", "恢复登录，并验证正常与错误输入的处理"), scope: pair("The current login flow", "当前登录流程"), depth: pair("A targeted fix with relevant regression checks", "局部修复和相关回归验证"), evidence: [prompt], unresolved: [] },
        clarification: null, plan: plan([pair("Locate the login failure", "定位登录故障"), pair("Apply a targeted fix", "完成局部修复"), pair("Verify login and error messages", "验证登录与错误提示")]),
        forecast: { min_seconds: 480, max_seconds: 900, basis: pair("Sample estimate: three stages, allowing one round of verification and rework.", "演示估计：按当前三个阶段，预留一次验证与返修。") },
        initial_forecast: null, revision: 0, revisions: [], completion_evidence: []
      };
      if (scenario === "unclear") {
        Object.assign(task, { title: pair("Demo · Define “good shape”", "演示 · 明确“弄好”的范围"), status: "needs_clarification", forecast: null, plan: [] });
        Object.assign(task.expectation, { outcome: pair("Improve the project", "改善项目"), scope: "", depth: "", unresolved: [pair("A working first version or a broader review and repair?", "可运行的初版还是整体排查与修复")] });
        task.clarification = { question: pair("How far should this task go?", "这次你希望做到哪一步？"), options: [pair("Get the main flow working first", "先让主要流程能运行"), pair("Review, repair, and add verification", "整体排查、修复并补充验证")] };
      } else if (scenario === "unknown") {
        Object.assign(task, { title: pair("Demo · Investigate payments", "演示 · 调查支付流程"), status: "estimating", forecast: null, plan: plan([pair("Inspect payment paths and existing tests", "调查支付链路与测试现状"), pair("Develop an actionable repair plan", "形成可执行修复方案"), pair("Check the plan and test coverage", "核对方案与测试覆盖")]) });
        Object.assign(task.expectation, { outcome: pair("An evidence-based plan to repair the payment flow", "有依据的支付流程修复方案"), scope: pair("The payment flow", "支付流程"), depth: pair("Investigate thoroughly, then deliver a repair plan", "先全面调查，再交付修复方案") });
      } else if (scenario === "preview") {
        Object.assign(task, { title: pair("Demo · Show a preview first", "演示 · 先看页面效果"), plan: plan([pair("Show the current page preview", "展示已有页面预览"), pair("Complete interactions and content", "补齐交互与内容"), pair("Finish relevant verification", "完成相关验证")]) });
        Object.assign(task.expectation, { outcome: pair("Show a preview, then continue the agreed delivery", "先展示预览，再继续原定页面交付"), scope: pair("The originally agreed page scope", "原定页面范围保持不变"), depth: pair("Preview first; interactions and verification still required", "当前优先预览；最终仍需交互和验证"), evidence: [pair("Previously agreed: finish the page and verify its interactions.", "先前已确认：完成页面并验证相关交互。"), prompt] });
      }
      view = { schema_version: 1, enabled: true, thread_id: "browser-demo", elapsed_seconds: 0, activity_state: "active", task };
      explanation = explanations[scenario];
      revise(pair("Initial sample task recorded", "首次登记演示场景"));
    }

    function choose(index) {
      const task = view.task;
      const answer = task.clarification.options[index];
      Object.assign(task.expectation, { outcome: answer, scope: index ? pair("Main project flows and related issues", "项目主要流程与相关问题") : pair("The current main flow", "当前主要流程"), depth: answer, unresolved: [] });
      task.expectation.evidence.push(pair(`Sample user choice: ${answer.en}`, `演示用户选择：${answer.zh}`));
      task.clarification = null;
      task.plan = plan(index ? [pair("Review the current state and issues", "梳理现状与问题"), pair("Fix confirmed issues", "修复确认的问题"), pair("Add verification and deliver", "补充验证并交付")] : [pair("Locate startup or main flow issues", "定位启动或主流程问题"), pair("Fix and verify the main flow", "修复并验证主要流程")]);
      task.forecast = { min_seconds: index ? 1200 : 300, max_seconds: index ? 2400 : 600, basis: pair("Sample estimate: the scope choice changes the work in the original plan.", "演示估计：范围选择改变了原计划涉及的工作。") };
      task.status = "running";
      explanation = pair(`Scope confirmed: ${answer.en}. Further changes update this same plan.`, `范围已确认：${answer.zh}。之后有变化时更新同一份计划。`);
      revise(pair(`Scope updated from user choice: ${answer.en}`, `根据用户选择更新范围：${answer.zh}`));
    }

    el("demo-panel").hidden = false;
    document.body.classList.add("demo");
    el("demo-scenario").onchange = reset;
    el("demo-reset").onclick = reset;
    el("demo-advance").onclick = () => {
      const task = view.task;
      const step = task.plan.find((item) => item.status !== "completed");
      step.status = "completed";
      const next = task.plan.find((item) => item.status !== "completed");
      if (next) next.status = "in_progress";
      else {
        syncTime();
        task.status = "completed";
        task.finished_at = now();
        task.completion_evidence = [pair("Sample acceptance: all in-scope stages completed and verification results submitted.", "演示验收：当前范围内的步骤均已完成，并提交相应验证结果。")];
      }
      revise(next ? pair(`Sample milestone completed: ${step.label.en}`, `演示里程碑完成：${step.label.zh}`) : pair("Sample verification submitted; completion confirmed", "演示验收结果已提交，确认完成"));
    };
    el("demo-overrun").onclick = () => {
      elapsed = view.task.forecast.max_seconds + 60;
      tick = Date.now();
      explanation = pair("The demo clock has passed the estimate. A revision is needed; the task is still unfinished.", "演示时钟已跳到区间之外：提示需要重估，任务仍未完成。");
      show();
    };
    el("demo-revise").onclick = () => {
      syncTime();
      view.task.forecast = { min_seconds: Math.ceil(elapsed) + 300, max_seconds: Math.ceil(elapsed) + 600, basis: pair("Sample finding: one additional failure case needs verification.", "演示：调查发现还需补充一种异常情况的验证。") };
      view.task.status = "running";
      revise(pair("Extra verification found: allow 5–10 more minutes; preserve the first estimate", "发现额外验证工作，预计还需 5–10 分钟；保留首次估计"));
    };
    el("demo-interrupt").onclick = () => {
      view.task.status = view.task.status === "interrupted" ? view.task.forecast ? "running" : "estimating" : "interrupted";
      revise(view.task.status === "interrupted" ? pair("User interrupted the sample task; it is not complete", "用户中断了演示任务，尚未完成") : pair("Sample task resumed with the same scope", "恢复演示任务，沿用原范围"));
    };
    el("demo-toggle").onclick = () => {
      if (!view.enabled) {
        if (view.task.status !== "completed") elapsed += (Date.now() - tick) / 1000;
        tick = Date.now();
      }
      syncTime();
      view.enabled = !view.enabled;
      show();
    };
    window.addEventListener("bridge-languagechange", show);
    reset();
  }
};
