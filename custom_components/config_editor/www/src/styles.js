export const PANEL_STYLES = `
        :host {
          background: var(--primary-background-color);
          color: var(--primary-text-color);
          display: block;
          height: 100vh;
          height: 100dvh;
        }
        .layout {
          display: grid;
          grid-template-columns: var(--config-editor-sidebar-width, 340px) 4px minmax(0, 1fr);
          height: 100vh;
          height: 100dvh;
          min-height: 520px;
        }
        .sidebar {
          display: grid;
          grid-template-rows: auto 1fr;
          min-width: 0;
          overflow: hidden;
        }
        .resize-handle {
          background: transparent;
          cursor: col-resize;
          min-width: 4px;
          position: relative;
          touch-action: none;
          width: 4px;
        }
        .resize-handle::after {
          background: var(--divider-color);
          bottom: 0;
          content: "";
          left: 1px;
          position: absolute;
          top: 0;
          width: 1px;
        }
        .resize-handle:hover,
        .resize-handle.resizing {
          background: color-mix(in srgb, var(--primary-color) 8%, transparent);
        }
        .resize-handle:hover::after,
        .resize-handle.resizing::after {
          background: var(--primary-color);
        }
        .sidebar-header {
          align-items: center;
          border-bottom: 1px solid var(--divider-color);
          display: flex;
          gap: 8px;
          padding: 12px;
        }
        .sidebar-title {
          font-weight: 600;
          margin-right: auto;
          min-width: 0;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .sidebar-actions {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          justify-content: flex-end;
        }
        .tree {
          overflow: auto;
          padding: 8px 6px 16px;
        }
        .tree-row {
          align-items: center;
          background: transparent;
          border: 0;
          border-radius: 6px;
          color: var(--primary-text-color);
          cursor: pointer;
          display: grid;
          font: inherit;
          grid-template-columns: 22px 24px minmax(0, 1fr);
          min-height: 32px;
          padding: 0 8px;
          text-align: left;
          width: 100%;
        }
        .tree-row:hover {
          background: var(--secondary-background-color);
        }
        .tree-row.active {
          background: color-mix(in srgb, var(--primary-color) 18%, transparent);
          color: var(--primary-text-color);
          font-weight: 600;
        }
        .tree-row .label {
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .tree-row .marker {
          color: var(--secondary-text-color);
          font-family: var(--code-font-family, monospace);
          text-align: center;
        }
        .tree-row .node-icon {
          color: var(--secondary-text-color);
        }
        .tree-row.active .node-icon {
          color: var(--primary-color);
        }
        .editor {
          display: grid;
          grid-template-rows: auto minmax(0, 1fr);
          min-width: 0;
          position: relative;
        }
        .topbar {
          align-items: center;
          border-bottom: 1px solid var(--divider-color);
          display: grid;
          gap: 8px;
          grid-template-columns: minmax(0, 1fr) auto;
          padding: 10px 12px;
        }
        .path {
          min-width: 0;
        }
        .title-line {
          align-items: center;
          display: flex;
          gap: 8px;
          min-width: 0;
        }
        .path-title {
          font-size: 15px;
          font-weight: 600;
          min-width: 0;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .meta-line {
          align-items: center;
          color: var(--secondary-text-color);
          display: flex;
          flex-wrap: wrap;
          font-size: 12px;
          gap: 6px;
          margin-top: 3px;
          min-width: 0;
        }
        .crumbs {
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .inline-status {
          color: var(--secondary-text-color);
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .inline-status::before {
          color: var(--divider-color);
          content: "|";
          margin-right: 6px;
        }
        .inline-status.hidden {
          display: none;
        }
        .inline-status.error {
          color: var(--error-color);
        }
        .inline-status.ok {
          color: var(--success-color, #0b8043);
        }
        .badge {
          align-items: center;
          border: 1px solid var(--divider-color);
          border-radius: 6px;
          color: var(--secondary-text-color);
          display: inline-flex;
          font-size: 12px;
          font-weight: 600;
          min-height: 22px;
          padding: 1px 7px;
          white-space: nowrap;
        }
        .badge.hidden {
          display: none;
        }
        .badge.ok {
          border-color: color-mix(in srgb, var(--success-color, #0b8043) 35%, transparent);
          color: var(--success-color, #0b8043);
        }
        .badge.warning {
          border-color: color-mix(in srgb, var(--warning-color, #f4b400) 55%, transparent);
          color: var(--warning-color, #b26a00);
        }
        .badge.error {
          border-color: color-mix(in srgb, var(--error-color) 45%, transparent);
          color: var(--error-color);
        }
        .actions {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          justify-content: flex-end;
        }
        .system-menu-wrapper {
          position: relative;
        }
        .system-menu {
          background: var(--card-background-color);
          border: 1px solid var(--divider-color);
          border-radius: 6px;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.18);
          display: grid;
          gap: 2px;
          min-width: 190px;
          padding: 6px;
          position: absolute;
          right: 0;
          top: calc(100% + 6px);
          z-index: 3;
        }
        .system-menu.hidden {
          display: none;
        }
        .menu-item {
          background: transparent;
          border: 0;
          justify-content: flex-start;
          min-height: 34px;
          width: 100%;
        }
        .menu-item:hover {
          background: var(--secondary-background-color);
        }
        .backup-panel {
          background: var(--card-background-color);
          border-left: 1px solid var(--divider-color);
          bottom: 0;
          box-shadow: -8px 0 24px rgba(0, 0, 0, 0.16);
          display: grid;
          grid-template-rows: auto minmax(0, 1fr) auto;
          max-width: min(560px, 100%);
          position: absolute;
          right: 0;
          top: 56px;
          width: min(520px, 100%);
          z-index: 2;
        }
        .backup-panel.hidden {
          display: none;
        }
        .backup-header,
        .backup-footer {
          align-items: center;
          border-bottom: 1px solid var(--divider-color);
          display: flex;
          gap: 8px;
          padding: 10px 12px;
        }
        .backup-footer {
          border-bottom: 0;
          border-top: 1px solid var(--divider-color);
          justify-content: flex-end;
        }
        .backup-title {
          font-size: 15px;
          font-weight: 600;
          margin-right: auto;
        }
        .backup-actions {
          display: flex;
          gap: 6px;
        }
        .backup-body {
          display: grid;
          grid-template-rows: minmax(120px, 34%) minmax(0, 1fr);
          min-height: 0;
        }
        .backup-list {
          border-bottom: 1px solid var(--divider-color);
          overflow: auto;
          padding: 8px;
        }
        .backup-row {
          align-items: start;
          background: transparent;
          border: 0;
          border-radius: 6px;
          display: grid;
          gap: 2px;
          justify-items: start;
          min-height: 48px;
          padding: 7px 8px;
          text-align: left;
          width: 100%;
        }
        .backup-row:hover {
          background: var(--secondary-background-color);
        }
        .backup-row.active {
          background: color-mix(in srgb, var(--primary-color) 16%, transparent);
        }
        .backup-row-title {
          font-size: 13px;
          font-weight: 600;
          max-width: 100%;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .backup-row-meta {
          color: var(--secondary-text-color);
          font-size: 12px;
        }
        .backup-preview {
          background: var(--code-editor-background-color, var(--secondary-background-color));
          color: var(--primary-text-color);
          font-family: var(--code-font-family, monospace);
          font-size: 13px;
          line-height: 1.45;
          margin: 0;
          overflow: auto;
          padding: 12px;
          white-space: pre;
        }
        button {
          align-items: center;
          background: var(--card-background-color);
          border: 1px solid var(--divider-color);
          border-radius: 6px;
          color: var(--primary-text-color);
          cursor: pointer;
          display: inline-flex;
          font: inherit;
          gap: 6px;
          min-height: 34px;
          padding: 7px 10px;
        }
        button.primary {
          background: var(--primary-color);
          border-color: var(--primary-color);
          color: var(--text-primary-color);
        }
        button.danger {
          color: var(--error-color);
        }
        button.icon {
          justify-content: center;
          min-width: 34px;
          padding: 7px;
        }
        button[disabled] {
          cursor: default;
          opacity: 0.5;
        }
        button.primary[disabled] {
          background: var(--card-background-color);
          border-color: var(--divider-color);
          color: var(--disabled-text-color, var(--secondary-text-color));
          opacity: 0.6;
        }
        ha-icon {
          --mdc-icon-size: 18px;
        }
        #editorHost {
          --code-mirror-height: 100%;
          --code-mirror-max-height: 100%;
          height: 100%;
          min-height: 0;
          overflow: hidden;
          position: relative;
        }
        ha-code-editor,
        ha-yaml-editor {
          display: block;
          height: 100%;
          min-height: 0;
          --code-mirror-height: 100%;
          --code-mirror-max-height: 100%;
        }
        textarea {
          background: var(--code-editor-background-color, var(--card-background-color));
          border: 0;
          box-sizing: border-box;
          color: var(--primary-text-color);
          font-family: var(--code-font-family, monospace);
          font-size: 14px;
          height: 100%;
          line-height: 1.45;
          outline: none;
          padding: 14px;
          resize: none;
          width: 100%;
        }
        .empty {
          align-items: center;
          color: var(--secondary-text-color);
          display: flex;
          height: 100%;
          justify-content: center;
          padding: 24px;
          text-align: center;
        }
        @media (max-width: 800px) {
          .layout {
            grid-template-columns: 1fr;
            grid-template-rows: 240px minmax(0, 1fr);
          }
          .sidebar {
            border-bottom: 1px solid var(--divider-color);
            border-right: 0;
          }
          .resize-handle {
            display: none;
          }
          .topbar {
            grid-template-columns: 1fr;
          }
          .actions {
            justify-content: flex-start;
          }
          .sidebar-header {
            align-items: flex-start;
          }
        }

`;
