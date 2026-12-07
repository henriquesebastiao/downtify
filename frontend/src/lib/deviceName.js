// The name the user gave this browser ("Name of this device"), kept in
// localStorage and sent with the presence and the playback reports so the
// other devices list it by that name.

export const DEVICE_NAME_KEY = 'downtify-device-name'
export const DEVICE_NAME_MAX = 40

/** Text on one line, at most 40 characters (what the server keeps too). */
export function cleanDeviceName(value) {
  if (typeof value !== 'string') return ''
  return value
    .replace(/[\u0000-\u001f\u007f]+/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .join(' ')
    .slice(0, DEVICE_NAME_MAX)
    .trim()
}

function storage() {
  try {
    return globalThis.localStorage || null
  } catch {
    return null
  }
}

/** The saved name, or `''`. */
export function storedDeviceName() {
  try {
    return cleanDeviceName(storage()?.getItem(DEVICE_NAME_KEY) || '')
  } catch {
    return ''
  }
}

/** Save the name (`''` forgets it); returns what was kept. */
export function saveDeviceName(value) {
  const name = cleanDeviceName(value)
  try {
    if (name) storage()?.setItem(DEVICE_NAME_KEY, name)
    else storage()?.removeItem(DEVICE_NAME_KEY)
  } catch {
    // Not kept: it still applies until the page closes.
  }
  return name
}
