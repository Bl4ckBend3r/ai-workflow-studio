export function integrationStatus(tool) {
  const missing = tool.missing ?? []
  const ready = !missing.length && (tool.ready ?? (tool.installed && Array.isArray(tool.missing)))
  const label = ready ? (tool.tested ? 'Przetestowany' : 'Gotowy')
    : tool.installed ? 'Zainstalowany' : 'Niedostępny'
  return {ready, label, missing}
}
