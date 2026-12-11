const istTime = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  hour: '2-digit',
  minute: '2-digit',
  hour12: true,
});

export function formatChatTime(value) {
  if (value == null || value === '') return 'Just now';
  // The existing backend returns UTC database datetimes without an offset.
  // Preserve explicit offsets and mark only naive ISO timestamps as UTC.
  const normalized = typeof value === 'string'
    ? value.trim().replace(' ', 'T')
    : value;
  const utcValue = typeof normalized === 'string' &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(normalized)
    ? normalized + 'Z'
    : normalized;
  const timestamp = new Date(utcValue);
  if (Number.isNaN(timestamp.getTime())) return 'Time unavailable';
  return istTime.format(timestamp) + ' IST';
}
