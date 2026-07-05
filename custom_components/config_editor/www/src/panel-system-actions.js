import { callSystemAction } from "./system-actions.js";

export const panelSystemActions = {
  ensureSavedBeforeSystemAction() {
    if (this._dirty) {
      const message = this.t("save_before_system_action");
      this.setStatus(message, "error");
      return false;
    }
    return true;
  },

  async checkConfig() {
    if (!this.ensureSavedBeforeSystemAction()) return;
    try {
      this.setConfigState("unchecked");
      await callSystemAction(this._hass, "check_config");
      this.setConfigState("valid");
      this.setStatus(this.t("configuration_valid"), "ok");
    } catch (err) {
      this.setConfigState("error", err.message);
      this.setStatus(err.message || this.t("config_error"), "error");
    }
  },

  async reloadYaml() {
    if (!this.ensureCapability(this.canReloadYaml(), "action_not_allowed")) return;
    if (!this.ensureSavedBeforeSystemAction()) return;
    try {
      this.setConfigState("unchecked");
      await callSystemAction(this._hass, "reload_all");
      this.setConfigState("reloaded");
      this.setStatus(this.t("yaml_configuration_reloaded"), "ok");
    } catch (err) {
      this.setConfigState("error", err.message);
      this.setStatus(err.message || this.t("yaml_reload_failed"), "error");
    }
  },

  async restartHomeAssistant() {
    if (!this.ensureCapability(this.canRestart(), "action_not_allowed")) return;
    if (!this.ensureSavedBeforeSystemAction()) return;
    if (!window.confirm(this.t("restart_confirm"))) return;
    try {
      await callSystemAction(this._hass, "restart");
      this.setStatus(this.t("restart_requested"), "ok");
    } catch (err) {
      this.setStatus(err.message, "error");
    }
  },
};
