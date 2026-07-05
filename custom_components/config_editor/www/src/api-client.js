export function createConfigEditorApi(hass) {
  return async function configEditorApi(path, options = {}) {
    const response = await hass.fetchWithAuth(`/api/config_editor/${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.message || response.statusText);
      error.status = response.status;
      error.code = data.code;
      throw error;
    }
    return data;
  };
}
