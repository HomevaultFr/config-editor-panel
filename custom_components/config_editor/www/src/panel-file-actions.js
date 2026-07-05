export const fileActions = {
  async createFolder() {
    if (!this.ensureWritableAction()) return;
    const path = window.prompt(this.t("new_folder_prompt"), this.defaultNewFolderPath());
    if (!path) return;
    this.setBusy(true);
    try {
      const result = await this.api("directory", {
        method: "POST",
        body: JSON.stringify({ path }),
      });
      this.expandPath(result.path);
      this._selectedTreeItem = { type: "directory", path: result.path };
      this.invalidateDirectoryCache();
      await this.loadFiles();
      this.setStatus(
        result.created
          ? this.t("created_folder", { path: result.path })
          : this.t("folder_exists", { path: result.path }),
        "ok",
      );
    } catch (err) {
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    } finally {
      this.setBusy(false);
    }
  },

  async createFile() {
    if (!this.ensureWritableAction()) return;
    if (this._dirty && !window.confirm(this.t("discard_unsaved"))) {
      return;
    }
    const path = window.prompt(this.t("new_file_prompt"), this.defaultNewFilePath());
    if (!path) return;
    this.setBusy(true);
    try {
      const result = await this.api("file", {
        method: "POST",
        body: JSON.stringify({
          path,
          content: "",
        }),
      });
      const directory = result.path.includes("/")
        ? result.path.split("/").slice(0, -1).join("/")
        : "";
      if (directory) {
        this.expandPath(directory);
      }
      this.invalidateDirectoryCache();
      await this.loadFiles();
      await this.openFile(result.path, { force: true });
      this.setStatus(this.t("created_file", { path: result.path }), "ok");
    } catch (err) {
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    } finally {
      this.setBusy(false);
    }
  },

  async openFile(path, { force = false } = {}) {
    if (!force && this._dirty && !window.confirm(this.t("discard_unsaved"))) {
      return;
    }
    const sequence = (this._openFileSequence || 0) + 1;
    this._openFileSequence = sequence;
    try {
      const data = await this.api(`file?path=${encodeURIComponent(path)}`);
      if (sequence !== this._openFileSequence) {
        return;
      }
      this._path = data.path;
      this.selectTreeItem("file", data.path);
      this._sha256 = data.sha256;
      this._modified = data.modified;
      this._loadedContent = data.content;
      this.querySelector("#current").textContent = data.path;
      this.querySelector("#crumbs").textContent = `config / ${data.path.split("/").join(" / ")}`;
      this.updateFileActionButtons();
      this.mountEditor(data.content);
      this.setDirty(false);
      this.setValidationState("unchecked");
      this.setConfigState("unchecked");
      this.scheduleValidation();
      this.renderTree();
      this.setStatus(this.t("loaded"), "ok");
    } catch (err) {
      if (sequence !== this._openFileSequence) {
        return;
      }
      if (this.isSecretsDeniedError(path, err)) {
        window.alert(this.t("secrets_not_allowed"));
        this.setStatus("", "");
        return;
      }
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    }
  },

  async reloadFile() {
    if (!this._path) return;
    await this.openFile(this._path);
  },

  async renameFile() {
    return this.renameSelected();
  },

  selectedItemContainsCurrentFile(item) {
    if (!item || !this._path) return false;
    if (item.type === "file") {
      return item.path === this._path;
    }
    return this._path === item.path || this._path.startsWith(`${item.path}/`);
  },

  async directoryVersion(path) {
    const data = await this.api(`directory?path=${encodeURIComponent(path)}`);
    return data.version || "";
  },

  async shaForFile(path) {
    if (path === this._path) {
      return this._sha256;
    }
    const data = await this.api(`file?path=${encodeURIComponent(path)}`);
    return data.sha256;
  },

  async renameSelected() {
    const item = this._selectedTreeItem;
    if (!item) return;
    if (!this.ensureCapability(this.canRename(), "read_only_mode")) return;
    if (this._dirty && this.selectedItemContainsCurrentFile(item)) {
      this.setStatus(this.t("save_before_system_action"), "error");
      return;
    }
    const isDirectory = item.type === "directory";
    const newPath = window.prompt(
      this.t(isDirectory ? "rename_directory_prompt" : "rename_prompt"),
      item.path,
    );
    if (!newPath || newPath === item.path) return;
    this.setBusy(true);
    try {
      const oldPath = item.path;
      const body = isDirectory
        ? { path: oldPath, new_path: newPath, version: await this.directoryVersion(oldPath) }
        : { path: oldPath, new_path: newPath, sha256: await this.shaForFile(oldPath) };
      const result = await this.api(isDirectory ? "directory/rename" : "file/rename", {
        method: "POST",
        body: JSON.stringify(body),
      });
      this.expandPath(result.path);
      this.invalidateDirectoryCache();
      await this.loadFiles();
      if (isDirectory) {
        const currentFileWasInside =
          this._path === oldPath || this._path?.startsWith(`${oldPath}/`);
        this._selectedTreeItem = { type: "directory", path: result.path };
        if (currentFileWasInside) {
          const suffix = this._path.slice(oldPath.length);
          await this.openFile(`${result.path}${suffix}`, { force: true });
        } else {
          this.renderTree();
          this.updateFileActionButtons();
        }
      } else {
        await this.openFile(result.path, { force: true });
      }
      this.setStatus(this.t("renamed_path", { path: result.path }), "ok");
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

  async deleteFile() {
    return this.deleteSelected();
  },

  async deleteSelected() {
    const item = this._selectedTreeItem;
    if (!item) return;
    if (!this.ensureCapability(this.canDelete(), "read_only_mode")) return;
    if (this._dirty && this.selectedItemContainsCurrentFile(item)) {
      this.setStatus(this.t("save_before_system_action"), "error");
      return;
    }
    const isDirectory = item.type === "directory";
    const message = this.t(isDirectory ? "delete_directory_confirm" : "delete_confirm", {
      path: item.path,
    });
    if (!window.confirm(message)) return;
    this.setBusy(true);
    try {
      const deletedPath = item.path;
      const body = isDirectory
        ? { path: item.path, version: await this.directoryVersion(item.path) }
        : { path: item.path, sha256: await this.shaForFile(item.path) };
      await this.api(isDirectory ? "directory/delete" : "file/delete", {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (this.selectedItemContainsCurrentFile(item)) {
        this.clearCurrentFile();
      } else {
        this._selectedTreeItem = null;
      }
      this.invalidateDirectoryCache();
      await this.loadFiles();
      this.setStatus(this.t("deleted_path", { path: deletedPath }), "ok");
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

  async saveFile() {
    if (!this._path || !this._dirty) return;
    if (!this.ensureWritableAction()) return;
    this.setBusy(true);
    try {
      const content = this.getEditorValue();
      const result = await this.api("file/update", {
        method: "POST",
        body: JSON.stringify({
          path: this._path,
          content,
          sha256: this._sha256,
        }),
      });
      this._sha256 = result.sha256;
      this._modified = result.modified;
      this._loadedContent = content;
      this.setDirty(false);
      this.setConfigState("unchecked");
      this.setStatus(this.t("saved_path", { path: result.path }), "ok");
      this.invalidateDirectoryCache();
      await this.loadFiles();
    } catch (err) {
      if (err.status === 409 || err.code === "conflict") {
        this.setStatus(this.t("file_changed_on_disk"), "error");
      } else if (this.handlePermissionError(err)) {
        return;
      } else {
        this.setStatus(err.message, "error");
      }
    } finally {
      this.setBusy(false);
    }
  },
};
