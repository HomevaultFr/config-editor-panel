import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";

export const HA_IMAGE = process.env.HA_IMAGE || "ghcr.io/home-assistant/home-assistant:2026.6.0";
export const HA_PORT = Number(process.env.HA_E2E_PORT || "18123");
export const HA_BASE_URL = process.env.HA_BASE_URL || `http://127.0.0.1:${HA_PORT}`;
export const HA_STARTUP_TIMEOUT_MS = Number(process.env.HA_E2E_STARTUP_TIMEOUT_MS || "600000");
export const ADMIN_USERNAME = "admin@example.test";
export const ADMIN_PASSWORD = "admin-password";
export const USER_USERNAME = "user@example.test";
export const USER_PASSWORD = "user-password";
export const MALICIOUS_FILE = "xss-<img src=x onerror=window.__configEditorXss=1>.yaml";

const ROOT = path.resolve(new URL("../..", import.meta.url).pathname);
const TMP_ROOT = path.join(ROOT, ".tmp", "homeassistant-e2e");
const STATE_PATH = path.join(TMP_ROOT, "state.json");

function dockerBinary() {
  for (const candidate of ["docker", "podman"]) {
    const result = spawnSync(candidate, ["--version"], { stdio: "ignore" });
    if (result.status === 0) return candidate;
  }
  throw new Error("Docker or Podman is required for Home Assistant e2e tests");
}

async function pathExists(target) {
  try {
    await fs.access(target);
    return true;
  } catch (_err) {
    return false;
  }
}

async function writeExecutable(target, content) {
  await fs.writeFile(target, content, "utf8");
  await fs.chmod(target, 0o755);
}

function runImageShell(runtime, command) {
  return spawnSync(
    runtime,
    ["run", "--rm", "--entrypoint", "/bin/sh", "-v", `${TMP_ROOT}:/work`, HA_IMAGE, "-c", command],
    { stdio: "ignore" },
  );
}

async function removeConfigDir(configDir, runtime) {
  try {
    await fs.rm(configDir, { recursive: true, force: true });
    return;
  } catch (err) {
    if (err.code !== "EACCES" && err.code !== "EPERM") throw err;
  }
  const result = runImageShell(runtime, "rm -rf /work/config");
  if (result.status !== 0) {
    throw new Error("Unable to remove the previous Home Assistant e2e config directory");
  }
}

function restoreConfigOwnership(runtime) {
  const { uid, gid } = os.userInfo();
  runImageShell(runtime, `if [ -d /work/config ]; then chown -R ${uid}:${gid} /work/config; fi`);
}

async function prepareConfigDir() {
  const runtime = dockerBinary();
  const configDir = path.join(TMP_ROOT, "config");
  await removeConfigDir(configDir, runtime);
  await fs.mkdir(path.join(configDir, "custom_components"), { recursive: true });
  await fs.cp(
    path.join(ROOT, "custom_components", "config_editor"),
    path.join(configDir, "custom_components", "config_editor"),
    { recursive: true },
  );

  await fs.writeFile(
    path.join(configDir, "configuration.yaml"),
    [
      "homeassistant:",
      "  name: Config Editor E2E",
      "  country: US",
      "  time_zone: UTC",
      "  auth_providers:",
      "    - type: command_line",
      "      command: /config/auth.sh",
      "      meta: true",
      "    - type: homeassistant",
      "default_config:",
      "config_editor:",
      "automation: !include automations.yaml",
      "script: !include scripts.yaml",
      "scene: !include scenes.yaml",
      "logger:",
      "  default: warning",
      "",
    ].join("\n"),
    "utf8",
  );
  await fs.writeFile(path.join(configDir, "automations.yaml"), "[]\n", "utf8");
  await fs.writeFile(path.join(configDir, "scripts.yaml"), "{}\n", "utf8");
  await fs.writeFile(path.join(configDir, "scenes.yaml"), "[]\n", "utf8");
  await fs.writeFile(path.join(configDir, MALICIOUS_FILE), "xss: safe\n", "utf8");
  await fs.mkdir(path.join(configDir, "deps", "generated"), { recursive: true });
  await fs.writeFile(
    path.join(configDir, "deps", "generated", "hidden.yaml"),
    "hidden: true\n",
    "utf8",
  );
  await writeExecutable(
    path.join(configDir, "auth.sh"),
    `#!/bin/sh
if [ "$username" = "${ADMIN_USERNAME}" ] && [ "$password" = "${ADMIN_PASSWORD}" ]; then
  echo "name = Config Editor Admin"
  echo "group = system-admin"
  exit 0
fi
if [ "$username" = "${USER_USERNAME}" ] && [ "$password" = "${USER_PASSWORD}" ]; then
  echo "name = Config Editor User"
  echo "group = system-users"
  exit 0
fi
exit 1
`,
  );
  return { configDir, runtime };
}

async function waitForHomeAssistant(baseURL) {
  const deadline = Date.now() + HA_STARTUP_TIMEOUT_MS;
  let lastError;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(baseURL, { redirect: "manual" });
      if ([200, 302, 303].includes(response.status)) return;
    } catch (err) {
      lastError = err;
    }
    await new Promise((resolve) => setTimeout(resolve, 1_000));
  }
  throw new Error(
    `Home Assistant did not become ready at ${baseURL}: ${lastError?.message || "timeout"}`,
  );
}

async function requestJSON(url, options = {}) {
  const response = await fetch(url, options);
  const text = await response.text();
  let data = {};
  if (text) {
    data = JSON.parse(text);
  }
  if (!response.ok) {
    throw new Error(`${options.method || "GET"} ${url} failed with ${response.status}: ${text}`);
  }
  return data;
}

async function completeOnboarding(baseURL) {
  const clientID = `${baseURL}/`;
  const statusURL = `${baseURL}/api/onboarding`;
  let steps = await requestJSON(statusURL);
  if (steps.every((step) => step.done)) return;

  let accessToken = "";
  if (!steps.find((step) => step.step === "user")?.done) {
    const user = await requestJSON(`${baseURL}/api/onboarding/users`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        client_id: clientID,
        name: "Config Editor Admin",
        username: ADMIN_USERNAME,
        password: ADMIN_PASSWORD,
        language: "en",
      }),
    });
    const token = await requestJSON(`${baseURL}/auth/token`, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type: "authorization_code",
        code: user.auth_code,
        client_id: clientID,
      }),
    });
    accessToken = token.access_token;
    steps = await requestJSON(statusURL);
  }

  if (!accessToken) {
    throw new Error("Home Assistant onboarding was partially complete without an access token");
  }

  const authHeaders = {
    authorization: `Bearer ${accessToken}`,
    "content-type": "application/json",
  };
  if (!steps.find((step) => step.step === "core_config")?.done) {
    await requestJSON(`${baseURL}/api/onboarding/core_config`, {
      method: "POST",
      headers: authHeaders,
      body: "{}",
    });
  }
  steps = await requestJSON(statusURL);
  if (!steps.find((step) => step.step === "analytics")?.done) {
    await requestJSON(`${baseURL}/api/onboarding/analytics`, {
      method: "POST",
      headers: authHeaders,
      body: "{}",
    });
  }
  steps = await requestJSON(statusURL);
  if (!steps.find((step) => step.step === "integration")?.done) {
    await requestJSON(`${baseURL}/api/onboarding/integration`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        client_id: clientID,
        redirect_uri: clientID,
      }),
    });
  }
}

export async function ensureHomeAssistant() {
  await fs.mkdir(TMP_ROOT, { recursive: true });
  if (process.env.HA_BASE_URL) {
    await fs.writeFile(
      STATE_PATH,
      JSON.stringify({ baseURL: process.env.HA_BASE_URL, external: true }, null, 2),
      "utf8",
    );
    await waitForHomeAssistant(process.env.HA_BASE_URL);
    return;
  }

  const { configDir, runtime } = await prepareConfigDir();
  const containerName = `config-editor-panel-e2e-${process.pid}-${Date.now()}`;
  const args = [
    "run",
    "--rm",
    "--name",
    containerName,
    "-p",
    `${HA_PORT}:8123`,
    "-e",
    "TZ=UTC",
    "-v",
    `${configDir}:/config`,
    HA_IMAGE,
  ];
  const child = spawn(runtime, args, {
    cwd: ROOT,
    env: process.env,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const logPath = path.join(TMP_ROOT, "homeassistant.log");
  await fs.writeFile(logPath, "", "utf8");
  const logHandle = await fs.open(logPath, "a");
  child.stdout.on("data", (chunk) => logHandle.write(chunk).catch(() => {}));
  child.stderr.on("data", (chunk) => logHandle.write(chunk).catch(() => {}));
  child.on("exit", () => logHandle.close().catch(() => {}));

  await fs.writeFile(
    STATE_PATH,
    JSON.stringify({ baseURL: HA_BASE_URL, configDir, containerName, runtime, logPath }, null, 2),
    "utf8",
  );
  await waitForHomeAssistant(HA_BASE_URL);
  await completeOnboarding(HA_BASE_URL);
}

export async function stopHomeAssistant() {
  if (!(await pathExists(STATE_PATH))) return;
  const state = JSON.parse(await fs.readFile(STATE_PATH, "utf8"));
  if (!state.external && state.runtime && state.containerName) {
    spawnSync(state.runtime, ["rm", "-f", state.containerName], { stdio: "ignore" });
    restoreConfigOwnership(state.runtime);
  }
}

export async function readState() {
  return JSON.parse(await fs.readFile(STATE_PATH, "utf8"));
}
