import './missing.css'

export function MissingIndicator() {
  return (
    <span
      className="missing-indicator"
      title="Поле не заполнено"
      aria-hidden="true"
    >
      !
    </span>
  )
}
