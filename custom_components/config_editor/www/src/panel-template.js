import { PANEL_STYLES } from "./styles.js";

const PANEL_TEMPLATE = `
  <style>${PANEL_STYLES}</style>
  <div class="layout">
    <aside class="sidebar">
      <div class="sidebar-header">
        <span class="sidebar-title">/config</span>
        <div class="sidebar-actions">
          <button class="icon" id="newFolder" data-i18n-title="new_folder">
            <ha-icon icon="mdi:folder-plus"></ha-icon>
          </button>
          <button class="icon" id="newFile" data-i18n-title="new_file">
            <ha-icon icon="mdi:file-plus"></ha-icon>
          </button>
          <button class="icon" id="refresh" data-i18n-title="refresh_tree">
            <ha-icon icon="mdi:refresh"></ha-icon>
          </button>
          <button class="icon" id="rename" disabled data-i18n-title="rename_selected">
            <ha-icon icon="mdi:rename-box-outline"></ha-icon>
          </button>
          <button class="icon danger" id="delete" disabled data-i18n-title="delete_selected">
            <ha-icon icon="mdi:delete-outline"></ha-icon>
          </button>
        </div>
      </div>
      <config-editor-file-tree class="tree" id="files"></config-editor-file-tree>
    </aside>
    <div class="resize-handle" id="resizeHandle" title="Resize file tree"></div>
    <main class="editor">
      <div class="topbar">
        <div class="path">
          <div class="title-line">
            <div class="path-title" id="current" data-i18n-text="no_file_selected"></div>
            <span class="badge hidden" id="saveState"></span>
            <span class="badge hidden" id="yamlState"></span>
            <span class="badge hidden" id="configState"></span>
          </div>
          <div class="meta-line">
            <span class="crumbs" id="crumbs" data-i18n-text="choose_file"></span>
            <span class="inline-status hidden" id="statusInline"></span>
          </div>
        </div>
        <div class="actions">
          <button id="reload" disabled data-i18n-title="reload_file">
            <ha-icon icon="mdi:file-refresh-outline"></ha-icon>
            <span data-i18n-text="reload_file"></span>
          </button>
          <button id="backups" disabled data-i18n-title="backups">
            <ha-icon icon="mdi:backup-restore"></ha-icon>
            <span data-i18n-text="backups"></span>
          </button>
          <button id="checkConfig" data-i18n-title="check_config">
            <ha-icon icon="mdi:check-circle-outline"></ha-icon>
            <span data-i18n-text="check_config"></span>
          </button>
          <button id="save" class="primary" disabled data-i18n-title="save">
            <ha-icon icon="mdi:content-save"></ha-icon>
            <span data-i18n-text="save"></span>
          </button>
          <div class="system-menu-wrapper">
            <button class="icon" id="systemMenuButton" data-i18n-title="power_actions">
              <ha-icon icon="mdi:power"></ha-icon>
            </button>
            <div class="system-menu hidden" id="systemMenu">
              <button class="menu-item" id="reloadYamlAction">
                <ha-icon icon="mdi:reload"></ha-icon>
                <span data-i18n-text="reload_yaml"></span>
              </button>
              <button class="menu-item" id="restartAction">
                <ha-icon icon="mdi:restart"></ha-icon>
                <span data-i18n-text="restart_server"></span>
              </button>
            </div>
          </div>
        </div>
      </div>
      <config-editor-editor-host id="editorHost"></config-editor-editor-host>
      <section class="backup-panel hidden" id="backupPanel" aria-live="polite">
        <div class="backup-header">
          <div class="backup-title" data-i18n-text="backups"></div>
          <div class="backup-actions">
            <button class="icon" id="backupRefresh" data-i18n-title="refresh_tree">
              <ha-icon icon="mdi:refresh"></ha-icon>
            </button>
            <button class="icon" id="backupClose" data-i18n-title="close">
              <ha-icon icon="mdi:close"></ha-icon>
            </button>
          </div>
        </div>
        <div class="backup-body">
          <div class="backup-list" id="backupList"></div>
          <pre class="backup-preview" id="backupPreview"></pre>
        </div>
        <div class="backup-footer">
          <button id="backupRestore" class="primary" disabled>
            <ha-icon icon="mdi:restore"></ha-icon>
            <span data-i18n-text="restore_backup"></span>
          </button>
        </div>
      </section>
    </main>
  </div>
`;

export function renderPanelTemplate(host, { sidebarWidth, t }) {
  const template = document.createElement("template");
  template.innerHTML = PANEL_TEMPLATE;
  const fragment = template.content.cloneNode(true);
  const layout = fragment.querySelector(".layout");
  layout?.style.setProperty("--config-editor-sidebar-width", `${sidebarWidth}px`);
  for (const element of fragment.querySelectorAll("[data-i18n-text]")) {
    element.textContent = t(element.dataset.i18nText);
  }
  for (const element of fragment.querySelectorAll("[data-i18n-title]")) {
    element.setAttribute("title", t(element.dataset.i18nTitle));
  }
  host.replaceChildren(fragment);
}
