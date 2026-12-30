import { RISK_LEVELS } from '../lib/risk.js'

export default function RiskBadge({ level }) {
  const { label, color } = RISK_LEVELS[level]
  return (
    <span className="risk-badge">
      <span className="risk-dot" style={{ background: color }} />
      {label}
    </span>
  )
}
