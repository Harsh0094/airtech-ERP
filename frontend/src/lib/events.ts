// Tiny app-wide signal so the sidebar's unassigned-queue badge refreshes
// after an enquiry is created or assigned.
const EVENT = 'airtech:enquiries-changed'

export function notifyEnquiriesChanged() {
  window.dispatchEvent(new Event(EVENT))
}

export function onEnquiriesChanged(handler: () => void) {
  window.addEventListener(EVENT, handler)
  return () => window.removeEventListener(EVENT, handler)
}
