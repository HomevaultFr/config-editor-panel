import { createConfigEditorApi } from "./api-client.js";
import { editorActions } from "./panel-editor-actions.js";
import { fileActions } from "./panel-file-actions.js";
import { panelBackupActions } from "./panel-backup-actions.js";
import { panelSystemActions } from "./panel-system-actions.js";
import { treeActions } from "./panel-tree-actions.js";
import { languageFromHass, translate } from "./i18n.js";
import { renderPanelTemplate } from "./panel-template.js";
import "./file-tree.js";
import "./editor-host.js";

const PANEL_ACTIONS = {
  ...treeActions,
  ...editorActions,
  ...fileActions,
  ...panelBackupActions,
  ...panelSystemActions,
};

export class HaConfigEditorPanel extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    this._apiClient = createConfigEditorApi(hass);
    if (!this._loaded) {
      this._loaded = true;
      this._expanded = new Set([""]);
      this._selectedTreeItem = null;
      this._directoryCache = new Map();
      this._sidebarWidth = this.loadSidebarWidth();
      this._capabilities = this.defaultCapabilities();
      this.render();
      this.loadCapabilities().finally(() => this.loadFiles());
    }
  }

  async api(path, options = {}) {
    this._apiClient ||= createConfigEditorApi(this._hass);
    return this._apiClient(path, options);
  }

  language() {
    return languageFromHass(this._hass);
  }

  t(key, values = {}) {
    return translate(this.language(), key, values);
  }

  defaultCapabilities() {
    return {
      read_only_mode: false,
      can_write_files: true,
      can_create: true,
      can_rename: true,
      can_delete: true,
      can_restore_backup: true,
      can_reload_yaml: true,
      can_restart: true,
    };
  }

  async loadCapabilities() {
    try {
      const capabilities = await this.api("capabilities");
      this._capabilities = {
        ...this.defaultCapabilities(),
        ...capabilities,
      };
    } catch (err) {
      this._capabilities = this.defaultCapabilities();
      this.setStatus(err.message, "error");
    }
    this.applyCapabilities();
  }

  capability(name, fallback = true) {
    if (!this._capabilities) return fallback;
    return this._capabilities[name] !== false;
  }

  canWriteFiles() {
    return this.capability("can_write_files");
  }

  canCreate() {
    return this.capability("can_create", this.canWriteFiles()) && this.canWriteFiles();
  }

  canRename() {
    return this.capability("can_rename", this.canWriteFiles()) && this.canWriteFiles();
  }

  canDelete() {
    return this.capability("can_delete", this.canWriteFiles()) && this.canWriteFiles();
  }

  canRestoreBackup() {
    return this.capability("can_restore_backup", this.canWriteFiles()) && this.canWriteFiles();
  }

  canReloadYaml() {
    return this.capability("can_reload_yaml");
  }

  canRestart() {
    return this.capability("can_restart");
  }

  ensureWritableAction() {
    if (this.canWriteFiles()) return true;
    const message = this.t("read_only_mode");
    this.setStatus(message, "error");
    return false;
  }

  ensureCapability(allowed, messageKey = "action_not_allowed") {
    if (allowed) return true;
    this.setStatus(this.t(messageKey), "error");
    return false;
  }

  loadSidebarWidth() {
    const fallback = 340;
    try {
      const value = Number(window.localStorage.getItem("config-editor-sidebar-width"));
      return this.clampSidebarWidth(Number.isFinite(value) && value > 0 ? value : fallback);
    } catch (_err) {
      return fallback;
    }
  }

  clampSidebarWidth(value) {
    const viewportLimit = Math.max(260, Math.floor(window.innerWidth * 0.45));
    return Math.min(Math.max(value, 240), Math.min(560, viewportLimit));
  }

  setSidebarWidth(value, persist = false) {
    this._sidebarWidth = this.clampSidebarWidth(value);
    this.querySelector(".layout")?.style.setProperty(
      "--config-editor-sidebar-width",
      `${this._sidebarWidth}px`,
    );
    if (persist) {
      try {
        window.localStorage.setItem("config-editor-sidebar-width", String(this._sidebarWidth));
      } catch (_err) {
        // Ignore storage failures; resizing still works for the current view.
      }
    }
  }

  render() {
    renderPanelTemplate(this, { sidebarWidth: this._sidebarWidth, t: (key) => this.t(key) });
    this._fileTree = this.querySelector("#files");
    this._editorHost = this.querySelector("#editorHost");
    this._editorHost?.clear?.();
    this.bindPanelEvents();
    this._documentClickHandler = () => this.closeSystemMenu();
    document.addEventListener("click", this._documentClickHandler);
  }

  bindPanelEvents() {
    this.on("#newFolder", "click", () => this.createFolder());
    this.on("#newFile", "click", () => this.createFile());
    this.on("#refresh", "click", () => this.loadFiles());
    this.on("#reload", "click", () => this.reloadFile());
    this.on("#backups", "click", () => this.openBackups());
    this.on("#rename", "click", () => this.renameSelected());
    this.on("#delete", "click", () => this.deleteSelected());
    this.on("#save", "click", () => this.saveFile());
    this.on("#checkConfig", "click", () => this.checkConfig());
    this.on("#backupClose", "click", () => this.closeBackups());
    this.on("#backupRefresh", "click", () => this.loadBackups());
    this.on("#backupRestore", "click", () => this.restoreSelectedBackup());
    this.bindTreeEvents();
    this.bindEditorEvents();
    this.bindSystemMenuEvents();
    this.on("#resizeHandle", "pointerdown", (event) => this.startSidebarResize(event));
  }

  on(selector, eventName, handler) {
    this.querySelector(selector)?.addEventListener(eventName, handler);
  }

  bindTreeEvents() {
    this._fileTree?.addEventListener("file-open", (event) => {
      if (this._busy) return;
      this.openFile(event.detail.path);
    });
    this._fileTree?.addEventListener("directory-toggle", (event) => {
      if (this._busy) return;
      this.selectTreeItem("directory", event.detail.path);
      if (this._expanded.has(event.detail.path)) {
        this._expanded.delete(event.detail.path);
      } else {
        this._expanded.add(event.detail.path);
        this.loadDirectory(event.detail.path);
      }
      this.renderTree();
    });
  }

  bindEditorEvents() {
    this._editorHost?.addEventListener("editor-status", (event) =>
      this.setStatus(event.detail.message, ""),
    );
    this._editorHost?.addEventListener("editor-value-changed", (event) => {
      this.onEditorChanged(event.detail.value);
    });
    this._editorHost?.addEventListener("editor-save-requested", () => this.saveFile());
  }

  bindSystemMenuEvents() {
    this.on("#systemMenuButton", "click", (event) => {
      event.stopPropagation();
      this.toggleSystemMenu();
    });
    this.on("#systemMenu", "click", (event) => event.stopPropagation());
    this.on("#reloadYamlAction", "click", () => {
      this.closeSystemMenu();
      this.reloadYaml();
    });
    this.on("#restartAction", "click", () => {
      this.closeSystemMenu();
      this.restartHomeAssistant();
    });
  }

  disconnectedCallback() {
    if (this._documentClickHandler) {
      document.removeEventListener("click", this._documentClickHandler);
    }
    this.stopSidebarResize();
  }

  startSidebarResize(event) {
    if (window.matchMedia("(max-width: 800px)").matches) return;
    event.preventDefault();
    const layout = this.querySelector(".layout");
    const handle = this.querySelector("#resizeHandle");
    if (!layout || !handle) return;
    const left = layout.getBoundingClientRect().left;
    handle.classList.add("resizing");
    this._resizeMoveHandler = (moveEvent) => {
      this.setSidebarWidth(moveEvent.clientX - left);
    };
    this._resizeEndHandler = () => {
      this.setSidebarWidth(this._sidebarWidth, true);
      this.stopSidebarResize();
    };
    document.addEventListener("pointermove", this._resizeMoveHandler);
    document.addEventListener("pointerup", this._resizeEndHandler, { once: true });
  }

  stopSidebarResize() {
    if (this._resizeMoveHandler) {
      document.removeEventListener("pointermove", this._resizeMoveHandler);
      this._resizeMoveHandler = null;
    }
    if (this._resizeEndHandler) {
      document.removeEventListener("pointerup", this._resizeEndHandler);
      this._resizeEndHandler = null;
    }
    this.querySelector("#resizeHandle")?.classList.remove("resizing");
  }

  toggleSystemMenu() {
    this.querySelector("#systemMenu")?.classList.toggle("hidden");
  }

  closeSystemMenu() {
    this.querySelector("#systemMenu")?.classList.add("hidden");
  }

  applyCapabilities() {
    this.updateFileActionButtons();
    this.updateSystemActionButtons();
    this.setDirty(this._dirty);
  }

  isSecretsDeniedError(path, err) {
    return path === "secrets.yaml" && err.status === 403 && err.code === "not_allowed";
  }

  handlePermissionError(err) {
    if (
      ![
        "permission_denied",
        "read_only_filesystem",
        "read_only_mode",
        "insufficient_storage",
      ].includes(err.code)
    ) {
      return false;
    }
    const message = this.t(err.code) || err.message;
    window.alert(message);
    this.setStatus(message, "error");
    return true;
  }

  setStatus(message, kind = "") {
    const status = this.querySelector("#statusInline");
    if (!status) return;
    const visibleMessage = message || "";
    status.textContent = visibleMessage || "";
    status.className = `inline-status ${visibleMessage ? kind : "hidden"}`.trim();
  }

  setBadge(id, text, kind = "") {
    const badge = this.querySelector(`#${id}`);
    if (!badge) return;
    badge.textContent = text || "";
    badge.className = `badge ${text ? kind : "hidden"}`.trim();
  }

  setValidationState(state, message = "") {
    this._validationState = state;
    this._validationMessage = message;
    if (!this._path) {
      this.setBadge("yamlState", "", "");
    } else if (state === "valid") {
      this.setBadge("yamlState", this.t("yaml_valid"), "ok");
    } else if (state === "error") {
      this.setBadge("yamlState", this.t("yaml_error"), "error");
    } else {
      this.setBadge("yamlState", this.t("yaml_not_checked"), "");
    }
  }

  setConfigState(state, message = "") {
    this._configState = state;
    this._configMessage = message;
    if (state === "error") {
      this.setBadge("configState", this.t("config_error"), "error");
    } else {
      this.setBadge("configState", "", "");
    }
  }

  updateFileActionButtons() {
    const newFolder = this.querySelector("#newFolder");
    const newFile = this.querySelector("#newFile");
    const reload = this.querySelector("#reload");
    const backups = this.querySelector("#backups");
    const rename = this.querySelector("#rename");
    const deleteButton = this.querySelector("#delete");
    const busy = Boolean(this._busy);
    if (newFolder) newFolder.disabled = busy || !this.canCreate();
    if (newFile) newFile.disabled = busy || !this.canCreate();
    if (reload) reload.disabled = busy || !this._path;
    if (rename) rename.disabled = busy || !this._selectedTreeItem || !this.canRename();
    if (backups) backups.disabled = busy || !this._path;
    if (deleteButton) deleteButton.disabled = busy || !this._selectedTreeItem || !this.canDelete();
    this.updateBackupButtons();
    this.updateSystemActionButtons();
  }

  updateBackupButtons() {
    const restore = this.querySelector("#backupRestore");
    if (restore) {
      restore.disabled =
        this._busy || !this._path || !this._selectedBackupId || !this.canRestoreBackup();
    }
    this.querySelectorAll("#backupList .backup-row").forEach((row) => {
      row.disabled = this._busy;
    });
  }

  setBusy(busy) {
    this._busy = Boolean(busy);
    this.updateFileActionButtons();
    const save = this.querySelector("#save");
    if (save) {
      save.disabled = this._busy || !this._path || !this._dirty || !this.canWriteFiles();
    }
  }

  updateSystemActionButtons() {
    const reloadYaml = this.querySelector("#reloadYamlAction");
    const restart = this.querySelector("#restartAction");
    const systemButton = this.querySelector("#systemMenuButton");
    const reloadDisabled = this._busy || !this.canReloadYaml();
    const restartDisabled = this._busy || !this.canRestart();
    if (reloadYaml) reloadYaml.disabled = reloadDisabled;
    if (restart) restart.disabled = restartDisabled;
    if (systemButton) systemButton.disabled = reloadDisabled && restartDisabled;
    if (systemButton?.disabled) {
      this.closeSystemMenu();
    }
  }
}

Object.assign(HaConfigEditorPanel.prototype, PANEL_ACTIONS);

if (!customElements.get("ha-config-editor-panel")) {
  customElements.define("ha-config-editor-panel", HaConfigEditorPanel);
}
