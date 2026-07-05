import { buildTree, isFolder, sortedNodes } from "./tree-model.js";

export class ConfigEditorFileTree extends HTMLElement {
  constructor() {
    super();
    this._files = [];
    this._directories = [];
    this._expanded = new Set();
    this._selectedItem = null;
    this._busy = false;
  }

  update({
    files = [],
    directories = [],
    expanded = new Set(),
    selectedItem = null,
    busy = false,
  } = {}) {
    this._files = files;
    this._directories = directories;
    this._expanded = expanded;
    this._selectedItem = selectedItem;
    this._busy = busy;
    this.render();
  }

  render() {
    const root = buildTree({ directories: this._directories, files: this._files });
    this.replaceChildren();
    for (const node of sortedNodes(root.children)) {
      this.renderNode(node, 0);
    }
  }

  renderNode(node, depth) {
    const folder = isFolder(node);
    const nodeType = folder ? "directory" : "file";
    const nodePath = node.file ? node.file.path : node.path;
    const active = this._selectedItem?.type === nodeType && this._selectedItem?.path === nodePath;
    const button = document.createElement("button");
    button.className = `tree-row${active ? " active" : ""}`;
    button.style.paddingLeft = `${8 + depth * 16}px`;
    button.title = nodePath;
    button.disabled = this._busy;

    const marker = document.createElement("span");
    marker.className = "marker";
    marker.textContent = folder ? (this._expanded.has(node.path) ? "-" : "+") : "";
    button.append(marker);

    const icon = document.createElement("ha-icon");
    icon.className = "node-icon";
    icon.setAttribute(
      "icon",
      folder
        ? this._expanded.has(node.path)
          ? "mdi:folder-open"
          : "mdi:folder"
        : "mdi:file-document-outline",
    );
    button.append(icon);

    const label = document.createElement("span");
    label.className = "label";
    label.textContent = node.name;
    button.append(label);

    if (folder) {
      button.addEventListener("click", () => {
        this.dispatchEvent(
          new CustomEvent("directory-toggle", { detail: { path: node.path }, bubbles: true }),
        );
      });
    } else if (node.file) {
      button.addEventListener("click", () => {
        this.dispatchEvent(
          new CustomEvent("file-open", { detail: { path: node.file.path }, bubbles: true }),
        );
      });
    }

    this.append(button);
    if (folder && this._expanded.has(node.path)) {
      for (const child of sortedNodes(node.children)) {
        this.renderNode(child, depth + 1);
      }
    }
  }
}

if (!customElements.get("config-editor-file-tree")) {
  customElements.define("config-editor-file-tree", ConfigEditorFileTree);
}
