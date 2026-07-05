import { expect, test } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

import {
  ADMIN_PASSWORD,
  ADMIN_USERNAME,
  MALICIOUS_FILE,
  USER_PASSWORD,
  USER_USERNAME,
  readState,
} from "./ha-runtime.mjs";

async function clickIfVisible(locator) {
  try {
    await locator.click({ timeout: 2_000 });
    return true;
  } catch (_err) {
    return false;
  }
}

async function fillFirst(locators, value) {
  for (const locator of locators) {
    try {
      await locator.first().fill(value, { timeout: 5_000 });
      return;
    } catch (_err) {
      // Try the next selector shape; Home Assistant login markup changes over time.
    }
  }
  throw new Error(`Unable to fill login field for ${value}`);
}

async function login(page, username, password, providerName) {
  await page.goto("/");
  if (providerName) {
    await clickIfVisible(page.getByRole("button", { name: providerName }));
    await clickIfVisible(page.getByText(providerName));
  }
  await fillFirst(
    [
      page.getByLabel(/username|email/i),
      page.locator('input[name="username"]'),
      page.locator('input[autocomplete="username"]'),
    ],
    username,
  );
  await fillFirst(
    [
      page.getByLabel(/password/i),
      page.locator('input[name="password"]'),
      page.locator('input[type="password"]'),
    ],
    password,
  );
  await Promise.all([
    page.waitForResponse((response) => response.url().includes("/auth/token") && response.ok()),
    page.getByRole("button", { name: /log in|sign in|submit/i }).click(),
  ]);
  await page.waitForFunction(() => window.localStorage.getItem("hassTokens"));
  await page.goto("/config-editor");
}

async function panel(page) {
  const panelElement = page.locator("ha-config-editor-panel");
  await expect(panelElement).toBeVisible();
  await expect(panelElement.locator("#files")).toBeVisible();
  return panelElement;
}

async function adminApi(page, apiPath, body) {
  const tokens = JSON.parse(await page.evaluate(() => window.localStorage.getItem("hassTokens")));
  const response = await page.evaluate(
    async ({ accessToken, path: requestPath, payload }) => {
      const result = await fetch(requestPath, {
        method: "POST",
        headers: {
          authorization: `Bearer ${accessToken}`,
          "content-type": "application/json",
        },
        body: JSON.stringify(payload),
      });
      const text = await result.text();
      let data = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch (_err) {
        data = null;
      }
      return { status: result.status, ok: result.ok, text, data };
    },
    { accessToken: tokens.access_token, path: apiPath, payload: body },
  );
  expect(response, `${apiPath} returned ${response.status}: ${response.text}`).toMatchObject({
    ok: true,
  });
  return response.data;
}

async function adminGet(page, apiPath) {
  const tokens = JSON.parse(await page.evaluate(() => window.localStorage.getItem("hassTokens")));
  const response = await page.evaluate(
    async ({ accessToken, path: requestPath }) => {
      const result = await fetch(requestPath, {
        headers: { authorization: `Bearer ${accessToken}` },
      });
      const text = await result.text();
      let data = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch (_err) {
        data = null;
      }
      return { status: result.status, ok: result.ok, text, data };
    },
    { accessToken: tokens.access_token, path: apiPath },
  );
  expect(response, `${apiPath} returned ${response.status}: ${response.text}`).toMatchObject({
    ok: true,
  });
  return response.data;
}

async function getConfigEditorEntry(page) {
  const entries = await adminGet(page, "/api/config/config_entries/entry");
  const configEditorEntry = entries.find((entry) => entry.domain === "config_editor");
  expect(configEditorEntry).toBeTruthy();
  return configEditorEntry;
}

async function openFile(panelElement, relativePath) {
  await panelElement.evaluate(async (element, filePath) => {
    await element.openFile(filePath, { force: true });
  }, relativePath);
  await expect(panelElement.locator("#current")).toHaveText(relativePath);
}

async function setEditorContent(panelElement, content) {
  await panelElement.evaluate((element, value) => {
    element.setEditorValue(value);
    element.onEditorChanged(value);
  }, content);
}

test("admin can load the panel, edit a YAML file, and reload YAML", async ({ page }) => {
  const state = await readState();
  test.skip(!state.configDir, "This scenario requires the managed Home Assistant config directory");

  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  await openFile(panelElement, "configuration.yaml");
  const configPath = path.join(state.configDir, "configuration.yaml");
  const original = await fs.readFile(configPath, "utf8");
  const updated = `${original.trimEnd()}\n# e2e-save-marker\n`;
  await setEditorContent(panelElement, updated);
  await panelElement.locator("#save").click();
  await expect.poll(() => fs.readFile(configPath, "utf8")).toBe(updated);
  await expect(panelElement.locator("#save")).toBeDisabled();

  await panelElement.locator("#systemMenuButton").click();
  await panelElement.locator("#reloadYamlAction").click();
  await expect(panelElement.locator("#statusInline")).toContainText("YAML configuration reloaded");
});

test("admin can run Config Editor config, options, and reconfigure flows", async ({ page }) => {
  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);

  const createFlow = await adminApi(page, "/api/config/config_entries/flow", {
    handler: "config_editor",
  });
  expect(createFlow).toMatchObject({ type: "abort", reason: "single_instance_allowed" });

  const configEditorEntry = await getConfigEditorEntry(page);

  const optionsFlow = await adminApi(page, "/api/config/config_entries/options/flow", {
    handler: configEditorEntry.entry_id,
  });
  expect(optionsFlow.type).toBe("form");

  const restrictiveOptions = {
    read_only_mode: true,
    allow_secrets: false,
    allow_all_files: false,
    allow_restart: false,
    allow_yaml_reload: false,
    backup_keep_per_file: 3,
    editable_paths: "packages\ncustom_components/demo/options.json",
    ignored_directories: "generated, node_modules",
    allowed_extensions: "json, .txt",
    backup_secrets: true,
  };
  const savedOptions = await adminApi(
    page,
    `/api/config/config_entries/options/flow/${optionsFlow.flow_id}`,
    restrictiveOptions,
  );
  expect(savedOptions.type).toBe("create_entry");
  await expect
    .poll(async () => adminGet(page, "/api/config_editor/capabilities"))
    .toMatchObject({
      read_only_mode: true,
      can_write_files: false,
      can_restart: false,
      can_reload_yaml: false,
      backup_secrets: true,
      editable_paths: ["packages", "custom_components/demo/options.json"],
      ignored_directories: ["generated", "node_modules"],
      allowed_extensions: [".json", ".txt"],
    });

  const reconfigureFlow = await adminApi(page, "/api/config/config_entries/flow", {
    handler: "config_editor",
    entry_id: configEditorEntry.entry_id,
  });
  expect(reconfigureFlow.type).toBe("form");

  const defaultOptions = {
    read_only_mode: false,
    allow_secrets: false,
    allow_all_files: false,
    allow_restart: true,
    allow_yaml_reload: true,
    backup_keep_per_file: 10,
    editable_paths: "",
    ignored_directories: "",
    allowed_extensions: "",
    backup_secrets: false,
  };
  const reconfigured = await adminApi(
    page,
    `/api/config/config_entries/flow/${reconfigureFlow.flow_id}`,
    defaultOptions,
  );
  expect(reconfigured).toMatchObject({ type: "abort", reason: "reconfigure_successful" });
  await expect
    .poll(async () => adminGet(page, "/api/config_editor/capabilities"))
    .toMatchObject({
      read_only_mode: false,
      can_write_files: true,
      can_restart: true,
      can_reload_yaml: true,
      backup_secrets: false,
      editable_paths: [],
      ignored_directories: [],
      allowed_extensions: [],
    });
});

test("save conflict preserves external disk changes", async ({ page }) => {
  const state = await readState();
  test.skip(!state.configDir, "This scenario requires the managed Home Assistant config directory");

  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  const filePath = path.join(state.configDir, "automations.yaml");
  await openFile(panelElement, "automations.yaml");
  await fs.writeFile(filePath, "[]\n# external change\n", "utf8");
  await setEditorContent(panelElement, "[]\n# panel change\n");
  await panelElement.locator("#save").click();

  await expect(panelElement.locator("#statusInline")).toContainText("changed on disk");
  await expect.poll(() => fs.readFile(filePath, "utf8")).toBe("[]\n# external change\n");
});

test("admin can preview and restore a file backup without SSH", async ({ page }) => {
  const state = await readState();
  test.skip(!state.configDir, "This scenario requires the managed Home Assistant config directory");

  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  const filePath = path.join(state.configDir, "scripts.yaml");
  await openFile(panelElement, "scripts.yaml");
  await setEditorContent(panelElement, "restored_marker: false\n");
  await panelElement.locator("#save").click();
  await expect.poll(() => fs.readFile(filePath, "utf8")).toBe("restored_marker: false\n");

  await panelElement.locator("#backups").click();
  await expect(panelElement.locator("#backupPanel")).toBeVisible();
  await expect(panelElement.locator("#backupPreview")).toContainText("{}");
  await panelElement.evaluate((panel) => {
    window.confirm = () => true;
    return panel.restoreSelectedBackup();
  });

  await expect.poll(() => fs.readFile(filePath, "utf8")).toBe("{}\n");
  await expect(panelElement.locator("#statusInline")).toContainText(
    "Restored scripts.yaml from backup",
  );
  const backupRows = panelElement.locator("#backupList .backup-row");
  await expect(backupRows).toHaveCount(2);
  await expect(backupRows.first()).toBeEnabled();
  await backupRows.first().click();
  await expect(panelElement.locator("#backupPreview")).toContainText("restored_marker: false");
});

test("deps directory is ignored in the file tree", async ({ page }) => {
  const state = await readState();
  test.skip(!state.configDir, "This scenario requires the managed Home Assistant config directory");

  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  await expect(panelElement.locator(".tree-row", { hasText: "deps" })).toHaveCount(0);
  await expect(panelElement.locator(".tree-row", { hasText: "hidden.yaml" })).toHaveCount(0);
});

test("non-admin users cannot use the config editor API", async ({ page }) => {
  await login(page, USER_USERNAME, USER_PASSWORD, /command line/i);
  const response = await page.evaluate(async () => {
    const tokens = JSON.parse(window.localStorage.getItem("hassTokens"));
    const result = await fetch("/api/config_editor/files", {
      headers: {
        authorization: `Bearer ${tokens.access_token}`,
      },
    });
    return { status: result.status, text: await result.text() };
  });
  expect(response.status).toBe(403);
});

test("file names and status messages render as text instead of HTML", async ({ page }) => {
  const state = await readState();
  test.skip(!state.configDir, "This scenario requires the managed Home Assistant config directory");

  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  await page.evaluate(() => {
    window.__configEditorXss = 0;
  });
  await expect(panelElement.locator(".label", { hasText: MALICIOUS_FILE })).toBeVisible();
  await expect(panelElement.locator("#files img")).toHaveCount(0);
  await panelElement.evaluate((element) => {
    element.setStatus('<img src=x onerror="window.__configEditorXss=1">', "error");
  });
  await expect(panelElement.locator("#statusInline")).toContainText("<img src=x");
  await expect(panelElement.locator("#statusInline img")).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => window.__configEditorXss)).toBe(0);
});

test("restart button confirms and calls the Home Assistant restart service without restarting CI", async ({
  page,
}) => {
  await login(page, ADMIN_USERNAME, ADMIN_PASSWORD, /home assistant/i);
  const panelElement = await panel(page);

  await panelElement.evaluate((panel) => {
    window.__restartCalls = [];
    panel._hass = {
      ...panel._hass,
      callService(domain, service, data) {
        window.__restartCalls.push({ domain, service, data });
        return Promise.resolve();
      },
    };
    window.confirm = () => true;
  });
  await panelElement.locator("#systemMenuButton").click();
  await panelElement.locator("#restartAction").click();

  await expect
    .poll(() => page.evaluate(() => window.__restartCalls))
    .toEqual([{ domain: "homeassistant", service: "restart" }]);
  await expect(panelElement.locator("#statusInline")).toContainText("Restart requested");
});
