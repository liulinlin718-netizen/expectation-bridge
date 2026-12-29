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
  for (const width of [320, 390, 768, 1366]) {
    await page.setViewportSize({ width, height: 800 });
    check("page overflow at " + width, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    check("budget below fold at " + width, await get("total-time").evaluate(el => el.getBoundingClientRect().bottom < innerHeight));
  }
  await expect("status-text", "Before work");
  await expect("total-time", "8–15 min");
  await expect("elapsed-time", "0s");
  await get("language-button").click();
  await page.setViewportSize({ width: 390, height: 844 });
  await choose("trip");
  check("budget exposed before clarification", await get("time-panel").isHidden());
  await page.getByRole("button", { name: "两地合计两天" }).click();
  await expect("total-time", "2–4 分钟");
  await click("reset");
  await page.getByRole("button", { name: "每城两天，共四天" }).click();
  await expect("total-time", "4–7 分钟");
  await choose("unclear");
  await page.getByRole("button", { name: "整体排查、修复并补充验证" }).click();
  await expect("total-time", "20–40 分钟");
  await choose("unknown");
  await expect("total-time", "时间待定");
  await click("start");
  await click("revise");
  await expect("remaining-time", "5–10 分钟");
  await choose("clear");
  for (const status of ["积累记录", "观察效果", "已用于校准"]) {
    await click("learning");
    await expect("learning-status", status);
    await expect("total-time", status === "已用于校准" ? "10–18 分钟" : "8–15 分钟");
  }
  await click("start");
  await click("advance");
  await expect("plan-count", "1 / 3 个阶段完成");
  for (const [action, pause] of [["wait", "等待你回复"], ["interrupt", "已中断"],
    ["disconnect", "连接中断"], ["toggle", "未启用"]]) {
    await click(action);
    await expect("status-text", pause);
    await click(action);
    await expect("remaining-time", "等待重估");
    await click("revise");
    await expect("remaining-time", "5–10 分钟");
  }
  await click("overrun");
  await expect("status-text", "预测待更新");
  await click("revise");
  await click("advance");
  await click("advance");
  await expect("status-text", "已完成");
  check("missing completion evidence", await get("completion-panel").isVisible());
  await choose("preview");
  await click("start");
  await click("advance");
  await expect("status-text", "进行中");
  await get("compact-button").click();
  check("compact view lost budget", await get("time-panel").isVisible());
  check(errors.join("\n"), errors.length === 0);
  return "All dashboard scenarios passed";
}
