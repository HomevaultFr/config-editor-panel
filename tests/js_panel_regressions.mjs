import assert from "node:assert/strict";

const registry = new Map();
globalThis.HTMLElement = class {};
globalThis.customElements = {
  get: (name) => registry.get(name),
  define: (name, klass) => registry.set(name, klass),
};
Object.defineProperty(globalThis, "navigator", {
  configurable: true,
  value: { language: "en-US" },
});
globalThis.window = {
  localStorage: {
    getItem: () => null,
    setItem: () => {},
  },
  innerWidth: 1280,
  alert: () => {},
  confirm: () => false,
};

await import("../custom_components/config_editor/www/src/config-editor-panel.js");

const Panel = registry.get("ha-config-editor-panel");

async function testReloadKeepsDirtyContentWhenDiscardIsRejected() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._dirty = true;
  let requested = false;
  panel.api = async () => {
    requested = true;
    return {};
  };

  await panel.reloadFile();

  assert.equal(requested, false);
  assert.equal(panel._dirty, true);
}

async function testSaveSuccessClearsDirtyEvenIfEditorValueChangesAfterResponse() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._sha256 = "a".repeat(64);
  panel._dirty = true;
  panel._loadedContent = "old\n";
  let saveStarted = false;
  panel.getEditorValue = () => (saveStarted ? "new\n# editor churn\n" : "new\n");
  panel.setBusy = () => {};
  panel.setConfigState = () => {};
  panel.setStatus = () => {};
  panel.loadFiles = async () => {};
  panel.setDirty = (dirty) => {
    panel._dirty = Boolean(dirty);
  };
  panel.api = async () => {
    saveStarted = true;
    return { path: "configuration.yaml", sha256: "c".repeat(64), modified: 123 };
  };

  await panel.saveFile();

  assert.equal(panel._path, "configuration.yaml");
  assert.equal(panel._sha256, "c".repeat(64));
  assert.equal(panel._dirty, false);
  assert.equal(panel._loadedContent, "new\n");
}

async function testSaveResponseUpdatesSameFileAfterEditorRemount() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._sha256 = "a".repeat(64);
  panel._dirty = true;
  panel._loadedContent = "old\n";
  panel.getEditorValue = () => "new\n";
  panel.setBusy = () => {};
  panel.setConfigState = () => {};
  panel.setStatus = () => {};
  panel.loadFiles = async () => {};
  panel.setDirty = (dirty) => {
    panel._dirty = Boolean(dirty);
  };
  panel.api = async () => {
    return { path: "configuration.yaml", sha256: "c".repeat(64), modified: 123 };
  };

  await panel.saveFile();

  assert.equal(panel._path, "configuration.yaml");
  assert.equal(panel._sha256, "c".repeat(64));
  assert.equal(panel._modified, 123);
  assert.equal(panel._loadedContent, "new\n");
  assert.equal(panel._dirty, false);
}

async function testSaveUsesRawYamlTextWhenYamlEditorValueIsParsedObject() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._sha256 = "a".repeat(64);
  panel._dirty = true;
  panel._loadedContent = "old: true\n";
  panel._editor = {
    tagName: "HA-YAML-EDITOR",
    value: { parsed: true },
    yaml: "new: true\n",
  };
  panel.setBusy = () => {};
  panel.setConfigState = () => {};
  panel.setStatus = () => {};
  panel.loadFiles = async () => {};
  panel.setDirty = (dirty) => {
    panel._dirty = Boolean(dirty);
  };

  let payload;
  panel.api = async (_endpoint, options) => {
    payload = JSON.parse(options.body);
    return { path: "configuration.yaml", sha256: "c".repeat(64), modified: 123 };
  };

  await panel.saveFile();

  assert.equal(typeof payload.content, "string");
  assert.equal(payload.content, "new: true\n");
  assert.equal(panel._loadedContent, "new: true\n");
  assert.equal(panel._dirty, false);
}

async function testSaveUsesPostUpdateEndpointForProxyCompatibility() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._sha256 = "a".repeat(64);
  panel._dirty = true;
  panel._loadedContent = "old\n";
  panel.getEditorValue = () => "new\n";
  panel.setBusy = () => {};
  panel.setConfigState = () => {};
  panel.setStatus = () => {};
  panel.loadFiles = async () => {};
  panel.setDirty = (dirty) => {
    panel._dirty = Boolean(dirty);
  };

  let endpoint;
  let method;
  panel.api = async (requestedEndpoint, options) => {
    endpoint = requestedEndpoint;
    method = options.method;
    return { path: "configuration.yaml", sha256: "c".repeat(64), modified: 123 };
  };

  await panel.saveFile();

  assert.equal(endpoint, "file/update");
  assert.equal(method, "POST");
}

async function testDirectoryVersionIsFetchedLazily() {
  const panel = new Panel();
  let endpoint;
  panel.api = async (requestedEndpoint) => {
    endpoint = requestedEndpoint;
    return { path: "folder", version: "d".repeat(64) };
  };

  const version = await panel.directoryVersion("folder");

  assert.equal(endpoint, "directory?path=folder");
  assert.equal(version, "d".repeat(64));
}

async function testFileTreeLoadsRootAndExpandedFoldersLazily() {
  const panel = new Panel();
  panel._expanded = new Set([""]);
  panel.renderTree = () => {};
  panel.updateFileActionButtons = () => {};
  panel.setStatus = () => {};
  const endpoints = [];
  panel.api = async (requestedEndpoint) => {
    endpoints.push(requestedEndpoint);
    if (requestedEndpoint === "entries?path=") {
      return {
        path: "",
        directories: [{ path: "folder", name: "folder", modified: 1 }],
        files: [{ path: "configuration.yaml", name: "configuration.yaml", size: 1, modified: 1 }],
      };
    }
    if (requestedEndpoint === "entries?path=folder") {
      return {
        path: "folder",
        directories: [{ path: "folder/deep", name: "deep", modified: 1 }],
        files: [{ path: "folder/nested.yaml", name: "nested.yaml", size: 1, modified: 1 }],
      };
    }
    throw new Error(`unexpected endpoint ${requestedEndpoint}`);
  };

  await panel.loadFiles();
  await panel.loadDirectory("folder");
  await panel.loadDirectory("folder");

  assert.deepEqual(endpoints, ["entries?path=", "entries?path=folder"]);
  assert.deepEqual(
    panel._files.map((entry) => entry.path),
    ["configuration.yaml", "folder/nested.yaml"],
  );
  assert.deepEqual(
    panel._directories.map((entry) => entry.path),
    ["folder", "folder/deep"],
  );
}

async function testRestoreBackupUsesCurrentHashAndRefreshesEditor() {
  const panel = new Panel();
  panel._path = "configuration.yaml";
  panel._sha256 = "a".repeat(64);
  panel._dirty = false;
  panel.setBusy = () => {};
  panel.setConfigState = () => {};
  panel.setStatus = () => {};
  panel.setDirty = (dirty) => {
    panel._dirty = Boolean(dirty);
  };
  panel.setEditorValue = (value) => {
    panel._editorValue = value;
  };
  panel.loadFiles = async () => {};
  panel.loadBackups = async () => {};
  window.confirm = () => true;

  let endpoint;
  let method;
  let payload;
  panel.api = async (requestedEndpoint, options) => {
    endpoint = requestedEndpoint;
    method = options.method;
    payload = JSON.parse(options.body);
    return {
      path: "configuration.yaml",
      content: "old: true\n",
      sha256: "b".repeat(64),
      modified: 123,
    };
  };

  await panel.restoreBackup("20260622T000000Z-configuration.yaml");

  assert.equal(endpoint, "backup/restore");
  assert.equal(method, "POST");
  assert.deepEqual(payload, {
    path: "configuration.yaml",
    id: "20260622T000000Z-configuration.yaml",
    sha256: "a".repeat(64),
  });
  assert.equal(panel._sha256, "b".repeat(64));
  assert.equal(panel._loadedContent, "old: true\n");
  assert.equal(panel._editorValue, "old: true\n");
  assert.equal(panel._dirty, false);
}

async function testBusyStateUpdatesBackupRows() {
  const panel = new Panel();
  const restore = { disabled: false };
  const save = { disabled: false };
  const rows = [{ disabled: false }, { disabled: false }];
  panel._path = "configuration.yaml";
  panel._selectedBackupId = "20260622T000000Z-configuration.yaml";
  panel._dirty = false;
  panel.querySelector = (selector) => {
    if (selector === "#backupRestore") return restore;
    if (selector === "#save") return save;
    return null;
  };
  panel.querySelectorAll = (selector) => (selector === "#backupList .backup-row" ? rows : []);

  panel.setBusy(true);

  assert.equal(restore.disabled, true);
  assert.deepEqual(
    rows.map((row) => row.disabled),
    [true, true],
  );

  panel.setBusy(false);

  assert.equal(restore.disabled, false);
  assert.deepEqual(
    rows.map((row) => row.disabled),
    [false, false],
  );
}

async function testCapabilitiesDisableMutationsAndBlockSave() {
  const panel = new Panel();
  const elements = new Map(
    [
      "#newFolder",
      "#newFile",
      "#reload",
      "#backups",
      "#rename",
      "#delete",
      "#backupRestore",
      "#save",
      "#reloadYamlAction",
      "#restartAction",
      "#systemMenuButton",
    ].map((selector) => [selector, { disabled: false }]),
  );
  elements.set("#systemMenu", { classList: { add: () => {} } });
  panel._capabilities = {
    read_only_mode: true,
    can_write_files: false,
    can_create: false,
    can_rename: false,
    can_delete: false,
    can_restore_backup: false,
    can_reload_yaml: false,
    can_restart: false,
  };
  panel._path = "configuration.yaml";
  panel._dirty = true;
  panel._selectedTreeItem = { type: "file", path: "configuration.yaml" };
  panel._selectedBackupId = "20260622T000000Z-configuration.yaml";
  panel.querySelector = (selector) => elements.get(selector) || null;
  panel.querySelectorAll = () => [];

  panel.setBusy(false);

  assert.equal(elements.get("#newFolder").disabled, true);
  assert.equal(elements.get("#newFile").disabled, true);
  assert.equal(elements.get("#rename").disabled, true);
  assert.equal(elements.get("#delete").disabled, true);
  assert.equal(elements.get("#backupRestore").disabled, true);
  assert.equal(elements.get("#save").disabled, true);
  assert.equal(elements.get("#reloadYamlAction").disabled, true);
  assert.equal(elements.get("#restartAction").disabled, true);
  assert.equal(elements.get("#systemMenuButton").disabled, true);
  assert.equal(elements.get("#reload").disabled, false);
  assert.equal(elements.get("#backups").disabled, false);

  let requested = false;
  let status = "";
  panel.api = async () => {
    requested = true;
    return {};
  };
  panel.setStatus = (message) => {
    status = message;
  };
  panel.t = (key) => key;

  await panel.saveFile();

  assert.equal(requested, false);
  assert.equal(status, "read_only_mode");
}

await testReloadKeepsDirtyContentWhenDiscardIsRejected();
await testSaveSuccessClearsDirtyEvenIfEditorValueChangesAfterResponse();
await testSaveResponseUpdatesSameFileAfterEditorRemount();
await testSaveUsesRawYamlTextWhenYamlEditorValueIsParsedObject();
await testSaveUsesPostUpdateEndpointForProxyCompatibility();
await testDirectoryVersionIsFetchedLazily();
await testFileTreeLoadsRootAndExpandedFoldersLazily();
await testRestoreBackupUsesCurrentHashAndRefreshesEditor();
await testBusyStateUpdatesBackupRows();
await testCapabilitiesDisableMutationsAndBlockSave();
