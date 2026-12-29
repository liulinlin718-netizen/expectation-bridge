// Run with playwright-cli run-code --filename=tests/browser.js on the offline demo.
async page => {
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  page.setDefaultTimeout(4000);
  const get = id => page.locator("#" + id);
  const click = async name => {
    const button = get("demo-" + name);
    if (!await button.isVisible()) await page.locator("#demo-more summary").click();
    await button.click();
  };
  const choose = name => page.getByRole("combobox").selectOption(name);
  const check = (value, condition) => {
    if (!condition) throw new Error(value);
  };
  const expect = async (id, expected) => {
    const value = await get(id).innerText();
    check(`${id} expected ${expected}, received ${value}`, expected === value);
  };

  await page.reload();
  if (await page.locator("html").getAttribute("lang") !== "en") await get("language-button").click();
  await choose("clear");
  await click("reset");
  for (const width of [320, 390, 768, 1366]) {
    await page.setViewportSize({ width, height: 800 });
    check("page overflow at " + width, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    check("budget below fold at " + width, await get("total-time").evaluate(el => el.getBoundingClientRect().bottom < innerHeight));
  }
  await expect("status-text", "Before work");
  await expect("total-time", "8–15 min");
  await expect("timeline-end", "15 min");
  check("elapsed shown before work", await get("elapsed-time").isHidden());
  check("missing finish time", await get("finish-time").isVisible());
  await get("try-button").click();
  const skill = "$expectation-bridge:expectation-bridge ";
  check("one-off draft missing on first open", await get("sample-prompt").textContent() === skill + await page.locator("#demo-scenario option:checked").innerText());
  await page.keyboard.press("Escape");
  await get("language-button").click();
  await page.setViewportSize({ width: 390, height: 844 });
  await choose("trip");
  await page.reload();
  check("scenario or language lost on refresh", await get("demo-scenario").inputValue() === "trip" && await page.locator("html").getAttribute("lang") === "zh-CN");
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {
    configurable: true, value: { writeText: async value => { window.testCopy = value; } }
  }));
  check("budget exposed before clarification", await get("time-panel").isHidden());
  await page.getByRole("button", { name: "两地合计两天" }).click();
  await expect("total-time", "2–4 分钟");
  await click("reset");
  await page.getByRole("button", { name: "每城两天，共四天" }).click();
  await expect("total-time", "4–7 分钟");
  await get("try-button").click();
  await get("copy-prompt").click();
  const trip = await page.evaluate(() => window.testCopy);
  check("contradictory trip prompt", trip.startsWith(skill) && trip.includes("四天游") && !trip.includes("两天游"));
  await page.locator("input[value=track]").check();
  const draft = "校验页面\n<script>literal text</script>";
  await get("sample-task").fill(draft);
  await get("copy-prompt").click();
  check("tracking draft", await page.evaluate(() => window.testCopy) === skill + "开启本对话记录。" + draft);
  await page.evaluate(() => { navigator.clipboard.writeText = async () => { throw Error("denied"); }; });
  await get("copy-prompt").click();
  check("manual copy unavailable", await get("manual-prompt").isVisible() &&
    await get("manual-prompt").evaluate(el => el.selectionStart === 0 && el.selectionEnd === el.value.length));
  await get("sample-task").fill("  ");
  check("blank prompt allowed", await get("copy-prompt").isDisabled());
  await get("close-try").click();
  await get("try-button").click();
  check("tracking persisted", await page.locator("input[value=once]").isChecked());
  await page.keyboard.press("Escape");
  await choose("unclear");
  await page.getByRole("button", { name: "整体排查、修复并补充验证" }).click();
  await expect("total-time", "20–40 分钟");
  await choose("unknown");
  await expect("total-time", "时间待定");
  await click("start");
  await click("revise");
  await expect("remaining-time", "5–10 分钟");
  await expect("budget-reference", "登记时未估时");
  check("late estimate shown as initial", await get("initial-forecast").isHidden());
  await choose("clear");
  for (const [status, next] of [["积累记录", "4 个同类结果"], ["观察效果", "6 次对照"], ["已用于校准", "8–15 分钟 → 10–18 分钟"]]) {
    await click("learning");
    await expect("learning-status", status);
    check("missing learning feedback for " + status, (await get("learning-next").innerText()).includes(next));
    await expect("total-time", status === "已用于校准" ? "10–18 分钟" : "8–15 分钟");
  }
  await click("start");
  await click("advance");
  check("total competes with remaining", await get("total-time").isHidden());
  check("missing live time", await get("remaining-time").isVisible() && await get("finish-time").isVisible());
  await expect("plan-count", "1 / 3 个阶段完成");
  for (const [action, pause] of [["wait", "等待你回复"], ["interrupt", "已中断"],
    ["disconnect", "连接中断"], ["toggle", "未启用"]]) {
    await click(action);
    await expect("status-text", pause);
    check("stale finish shown during " + pause, await get("finish-time").isHidden() && await get("budget-timeline").isHidden());
    await click(action);
    await expect("remaining-time", "等待重估");
    await click("revise");
    await expect("remaining-time", "5–10 分钟");
  }
  await click("overrun");
  await expect("status-text", "预测待更新");
  check("stale countdown", await get("finish-time").isHidden());
  await click("revise");
  await click("advance");
  await click("advance");
  await expect("status-text", "已完成");
  check("timing crowded out verification", await get("time-panel").isHidden());
  check("missing completion evidence", await get("completion-panel").isVisible());
  await choose("preview");
  await click("start");
  await click("advance");
  await expect("status-text", "进行中");
  await expect("evidence-label", "待验收");
  check("preview lost the agreed checks", (await get("expectation-evidence").textContent()).includes("验证页面交互"));
  await get("compact-button").click();
  check("compact view lost budget", await get("time-panel").isVisible());
  await choose("clear");
  const midnight = await page.evaluate(() => new Date(2026, 0, 1, 23, 55).getTime());
  await page.clock.setFixedTime(midnight);
  await click("reset");
  await expect("finish-time", "明天 00:03–00:10");
  check(errors.join("\n"), errors.length === 0);
  return "All dashboard scenarios passed";
}
