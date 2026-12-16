// The Doctor and its AI helper are two sections of the Maintenance page
// now: when the helper applies a suggestion, the Doctor's findings change.
// The helper calls doctorChanged(); the Doctor (and its "suggestions
// waiting" line) listens with onDoctorChanged() and reads again.

let changes = 0
const listeners = new Set()

/** Something outside the Doctor changed what it found. */
export function doctorChanged() {
  changes += 1
  for (const fn of [...listeners]) {
    try {
      fn(changes)
    } catch {
      // One listener's failure doesn't stop the others.
    }
  }
}

/** Call `fn` on every doctorChanged(); returns the unsubscribe. */
export function onDoctorChanged(fn) {
  listeners.add(fn)
  return () => {
    listeners.delete(fn)
  }
}
