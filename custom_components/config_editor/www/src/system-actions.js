export async function callSystemAction(hass, service) {
  await hass.callService("homeassistant", service);
}
