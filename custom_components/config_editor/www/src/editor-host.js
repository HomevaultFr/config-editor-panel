export class ConfigEditorEditorHost extends HTMLElement {
  constructor() {
    super();
    this._editor = null;
  }

  get editor() {
    return this._editor;
  }

  clear() {
    this._editor = null;
    const empty = document.createElement("div");
    empty.className = "empty";
    this.replaceChildren(empty);
  }

  mountEditor(content, { fallbackMessage = "" } = {}) {
    this.replaceChildren();
    let editor;
    if (customElements.get("ha-code-editor")) {
      editor = document.createElement("ha-code-editor");
      editor.mode = "yaml";
      editor.setAttribute("mode", "yaml");
      editor.setAttribute("lint", "");
      editor.setAttribute("autocomplete-entities", "");
      editor.setAttribute("autocomplete-icons", "");
    } else {
      editor = document.createElement("textarea");
      editor.spellcheck = false;
      if (fallbackMessage) {
        this.dispatchEvent(
          new CustomEvent("editor-status", { detail: { message: fallbackMessage }, bubbles: true }),
        );
      }
    }

    this._editor = editor;
    this.setValue(content);
    editor.addEventListener("value-changed", (event) => {
      this.dispatchValueChanged(event.detail?.value ?? this.getValue());
    });
    editor.addEventListener("yaml-changed", (event) => {
      this.dispatchValueChanged(event.detail?.value ?? event.detail?.yaml ?? this.getValue());
    });
    editor.addEventListener("input", () => this.dispatchValueChanged(this.getValue()));
    editor.addEventListener("editor-save", () => {
      this.dispatchEvent(new CustomEvent("editor-save-requested", { bubbles: true }));
    });
    this.append(editor);
    setTimeout(() => {
      if (editor.codemirror?.focus) {
        editor.codemirror.focus();
      } else if (editor.focus) {
        editor.focus();
      }
    }, 0);
    return editor;
  }

  dispatchValueChanged(value) {
    this.dispatchEvent(
      new CustomEvent("editor-value-changed", { detail: { value }, bubbles: true }),
    );
  }

  setValue(value) {
    if (!this._editor) return;
    this._editor.value = value;
    this._editor.yaml = value;
    if (this._editor.tagName === "TEXTAREA") {
      this._editor.value = value;
    }
  }

  getValue() {
    if (!this._editor) return "";
    if (this._editor.tagName === "TEXTAREA") {
      return this._editor.value;
    }
    if (this._editor.tagName === "HA-YAML-EDITOR" && typeof this._editor.yaml === "string") {
      return this._editor.yaml;
    }
    const value = this._editor.value ?? this._editor.yaml ?? "";
    return typeof value === "string" ? value : "";
  }
}

if (!customElements.get("config-editor-editor-host")) {
  customElements.define("config-editor-editor-host", ConfigEditorEditorHost);
}
