export const editorActions = {
  clearCurrentFile() {
    this._path = "";
    this._sha256 = "";
    this._modified = null;
    this._loadedContent = "";
    this._editor = null;
    this._selectedTreeItem = null;
    this.querySelector("#current").textContent = this.t("no_file_selected");
    this.querySelector("#crumbs").textContent = this.t("choose_file");
    this._editorHost?.clear();
    this.closeBackups();
    this.setDirty(false);
    this.setValidationState("unchecked");
    this.setConfigState("unchecked");
    this.updateFileActionButtons();
  },

  mountEditor(content) {
    const host = this._editorHost || this.querySelector("#editorHost");
    if (!host?.mountEditor) return;
    this._editorHost = host;
    this._editor = host.mountEditor(content, { fallbackMessage: this.t("textarea_fallback") });
  },

  setEditorValue(value) {
    if (this._editorHost?.setValue) {
      this._editorHost.setValue(value);
      this._editor = this._editorHost.editor;
      return;
    }
    if (!this._editor) return;
    this._editor.value = value;
    this._editor.yaml = value;
    if (this._editor.tagName === "TEXTAREA") {
      this._editor.value = value;
    }
  },

  getEditorValue() {
    if (this._editorHost?.getValue) {
      return this._editorHost.getValue();
    }
    if (!this._editor) return "";
    if (this._editor.tagName === "TEXTAREA") {
      return this._editor.value;
    }
    if (this._editor.tagName === "HA-YAML-EDITOR" && typeof this._editor.yaml === "string") {
      return this._editor.yaml;
    }
    const value = this._editor.value ?? this._editor.yaml ?? "";
    return typeof value === "string" ? value : "";
  },

  onEditorChanged(value) {
    if (!this._path) return;
    const content = typeof value === "string" ? value : this.getEditorValue();
    this.setDirty(content !== this._loadedContent);
    this.setValidationState("unchecked");
    this.setConfigState("unchecked");
    this.scheduleValidation();
  },

  setDirty(dirty) {
    this._dirty = Boolean(dirty);
    if (!this._path) {
      this.setBadge("saveState", "", "");
    } else if (this._dirty) {
      this.setBadge("saveState", this.t("unsaved"), "warning");
    } else {
      this.setBadge("saveState", "", "");
    }
    this.querySelector("#save").disabled =
      this._busy || !this._path || !this._dirty || !this.canWriteFiles();
  },

  scheduleValidation() {
    clearTimeout(this._validationTimer);
    this._validationTimer = setTimeout(() => this.validateYaml({ automatic: true }), 700);
  },

  async validateYaml({ automatic = false } = {}) {
    if (!this._path) return;
    const content = this.getEditorValue();
    const sequence = (this._validationSequence || 0) + 1;
    this._validationSequence = sequence;
    try {
      const result = await this.api("validate", {
        method: "POST",
        body: JSON.stringify({ content }),
      });
      if (sequence !== this._validationSequence || content !== this.getEditorValue()) {
        return;
      }
      this.setValidationState(result.valid ? "valid" : "error", result.error || "");
      if (!automatic || !result.valid) {
        this.setStatus(
          result.valid ? this.t("yaml_valid") : result.error,
          result.valid ? "ok" : "error",
        );
      } else {
        this.setStatus("", "");
      }
    } catch (err) {
      if (sequence !== this._validationSequence) {
        return;
      }
      this.setValidationState("error", err.message);
      this.setStatus(err.message, "error");
    }
  },
};
