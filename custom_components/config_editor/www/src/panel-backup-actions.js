import { renderBackupRows } from "./backup-panel.js";

export const panelBackupActions = {
  closeBackups() {
    this.querySelector("#backupPanel")?.classList.add("hidden");
  },

  async openBackups() {
    if (!this._path) return;
    this.querySelector("#backupPanel")?.classList.remove("hidden");
    await this.loadBackups();
  },

  async loadBackups() {
    if (!this._path) return;
    try {
      const data = await this.api(`backups?path=${encodeURIComponent(this._path)}`);
      this._backups = data.backups || [];
      if (!this._backups.some((backup) => backup.id === this._selectedBackupId)) {
        this._selectedBackupId = null;
      }
      this.renderBackups();
      this.updateBackupButtons();
      if (!this._selectedBackupId && this._backups.length > 0) {
        await this.selectBackup(this._backups[0].id);
      } else if (!this._selectedBackupId) {
        const preview = this.querySelector("#backupPreview");
        if (preview) {
          preview.textContent = this.t("no_backups");
        }
      }
    } catch (err) {
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    }
  },

  renderBackups() {
    const list = this.querySelector("#backupList");
    if (!list) return;
    renderBackupRows({
      list,
      backups: this._backups || [],
      selectedBackupId: this._selectedBackupId,
      busy: this._busy,
      noBackupsLabel: this.t("no_backups"),
      onSelect: (backupId) => this.selectBackup(backupId),
    });
  },

  async selectBackup(backupId) {
    this._selectedBackupId = backupId;
    this.renderBackups();
    this.updateBackupButtons();
    await this.previewBackup(backupId);
  },

  async previewBackup(backupId) {
    const preview = this.querySelector("#backupPreview");
    if (!this._path || !backupId || !preview) return;
    try {
      const data = await this.api(
        `backup?path=${encodeURIComponent(this._path)}&id=${encodeURIComponent(backupId)}`,
      );
      preview.textContent = data.content || "";
    } catch (err) {
      preview.textContent = this.t("backup_preview_failed");
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    }
  },

  async restoreSelectedBackup() {
    if (!this._selectedBackupId) return;
    await this.restoreBackup(this._selectedBackupId);
  },

  async restoreBackup(backupId) {
    if (!this._path || !backupId) return;
    if (!this.ensureCapability(this.canRestoreBackup(), "read_only_mode")) return;
    if (this._dirty) {
      this.setStatus(this.t("save_before_system_action"), "error");
      return;
    }
    if (window.confirm && !window.confirm(this.t("backup_restore_confirm", { path: this._path }))) {
      return;
    }
    this.setBusy(true);
    try {
      const result = await this.api("backup/restore", {
        method: "POST",
        body: JSON.stringify({
          path: this._path,
          id: backupId,
          sha256: this._sha256,
        }),
      });
      this._sha256 = result.sha256;
      this._modified = result.modified;
      this._loadedContent = result.content || "";
      this.setEditorValue(this._loadedContent);
      this.setDirty(false);
      this.setConfigState("unchecked");
      this.invalidateDirectoryCache();
      await this.loadFiles();
      await this.loadBackups();
      this.setStatus(this.t("backup_restored", { path: result.path }), "ok");
    } catch (err) {
      if (err.status === 409 || err.code === "conflict") {
        this.setStatus(this.t("file_changed_on_disk"), "error");
      } else if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    } finally {
      this.setBusy(false);
    }
  },
};
