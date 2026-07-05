export const treeActions = {
  async loadFiles() {
    const sequence = (this._loadFilesSequence || 0) + 1;
    this._loadFilesSequence = sequence;
    this._directoryCache = new Map();
    try {
      await this.loadDirectory("", { force: true });
      await this.loadExpandedDirectories();
      if (sequence !== this._loadFilesSequence) {
        return;
      }
      if (this._selectedTreeItem && !this.treeItemExists(this._selectedTreeItem)) {
        this._selectedTreeItem = null;
      }
      this.renderTree();
      this.updateFileActionButtons();
      this.setStatus(
        this.t("editable_counts", {
          files: this._files.length,
          folders: this._directories.length,
        }),
        "ok",
      );
    } catch (err) {
      if (sequence !== this._loadFilesSequence) {
        return;
      }
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    }
  },

  async loadExpandedDirectories() {
    const expanded = [...(this._expanded || new Set())].filter(Boolean);
    for (const path of expanded) {
      await this.loadDirectory(path);
    }
  },

  entriesEndpoint(path) {
    return `entries?path=${encodeURIComponent(path || "")}`;
  },

  async loadDirectory(path = "", { force = false } = {}) {
    const directoryPath = path || "";
    this._directoryCache ||= new Map();
    if (!force && this._directoryCache.has(directoryPath)) {
      return;
    }
    try {
      const data = await this.api(this.entriesEndpoint(directoryPath));
      this._directoryCache.set(data.path || directoryPath, {
        files: data.files || [],
        directories: data.directories || [],
      });
      this.rebuildLoadedEntries();
      this.renderTree();
    } catch (err) {
      if (!this.handlePermissionError(err)) {
        this.setStatus(err.message, "error");
      }
    }
  },

  rebuildLoadedEntries() {
    const files = new Map();
    const directories = new Map();
    for (const entries of this._directoryCache?.values?.() || []) {
      for (const directory of entries.directories || []) {
        directories.set(directory.path, directory);
      }
      for (const file of entries.files || []) {
        files.set(file.path, file);
      }
    }
    this._files = [...files.values()].sort((a, b) => a.path.localeCompare(b.path));
    this._directories = [...directories.values()].sort((a, b) => a.path.localeCompare(b.path));
  },

  invalidateDirectoryCache() {
    this._directoryCache = new Map();
  },

  treeItemExists(item) {
    if (!item) return false;
    const entries = item.type === "directory" ? this._directories : this._files;
    return (entries || []).some((entry) => entry.path === item.path);
  },

  selectTreeItem(type, path) {
    this._selectedTreeItem = { type, path };
    this.updateFileActionButtons();
  },

  renderTree() {
    const container = this.querySelector("#files");
    if (!container) return;
    container.update({
      files: this._files || [],
      directories: this._directories || [],
      expanded: this._expanded || new Set(),
      selectedItem: this._selectedTreeItem,
      busy: Boolean(this._busy),
    });
  },

  currentDirectory() {
    if (this._selectedTreeItem?.type === "directory") {
      return this._selectedTreeItem.path;
    }
    const filePath =
      this._selectedTreeItem?.type === "file" ? this._selectedTreeItem.path : this._path;
    if (filePath && filePath.includes("/")) {
      return filePath.split("/").slice(0, -1).join("/");
    }
    if (!this._path || !this._path.includes("/")) {
      return "";
    }
    return this._path.split("/").slice(0, -1).join("/");
  },

  defaultNewFilePath() {
    const directory = this.currentDirectory();
    return directory ? `${directory}/new-file.yaml` : "new-file.yaml";
  },

  defaultNewFolderPath() {
    const directory = this.currentDirectory();
    return directory ? `${directory}/new-folder` : "new-folder";
  },

  expandPath(path) {
    const parts = path.split("/").filter(Boolean);
    let current = "";
    for (const part of parts) {
      current = current ? `${current}/${part}` : part;
      this._expanded.add(current);
    }
  },
};
