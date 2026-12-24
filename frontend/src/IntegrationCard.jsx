import React from 'react'
import {ExternalLink} from 'lucide-react'
import {integrationStatus} from './integrationStatus.mjs'

export default function IntegrationCard({tool, version, checkVersions}) {
  const {ready, label, missing} = integrationStatus(tool)
  const paths = [[tool.name, tool.path], ...Object.entries(tool.dependencyPaths ?? {})]
    .filter(([, path]) => path)
  return <article className="tool-card integration-card">
    <div className="tool-title">
      <strong>{tool.name}</strong>
      <span className={ready ? 'tool-badge ok' : 'tool-badge'}>{label}</span>
    </div>
    <p>{tool.capability}</p>
    {(version || tool.version) && <p>Wersja · {version || tool.version}</p>}
    {tool.name === 'blender' && tool.installed && !version &&
      <button className="secondary" onClick={checkVersions}>Sprawdź wersję</button>}
    {missing.length > 0 && <p>Brakuje · {missing.join(', ')}</p>}
    {tool.tested && !ready && <p>Poprzedni test udany</p>}
    {paths.length > 0 && <details>
      <summary>Ścieżki</summary>
      {paths.map(([name, path]) => <p key={name}>{name} · <code>{path}</code></p>)}
    </details>}
    {tool.source && <a href={tool.source} target="_blank" rel="noreferrer">
      Dokumentacja <ExternalLink size={14}/>
    </a>}
  </article>
}
