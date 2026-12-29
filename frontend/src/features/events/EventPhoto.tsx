export function EventPhoto() {
  return (
    <span
      className="event-photo"
      role="img"
      aria-label="Фото события пока не добавлено"
    >
      <svg
        className="event-photo__icon"
        viewBox="0 0 48 48"
        aria-hidden="true"
        focusable="false"
      >
        <rect
          x="5"
          y="9"
          width="38"
          height="30"
          rx="6"
          fill="rgba(255, 255, 255, 0.6)"
          stroke="currentColor"
          strokeWidth="2"
        />
        <circle cx="17" cy="19" r="3.2" fill="currentColor" />
        <path
          d="M9 34l10-10 7 7 5-5 8 8"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="event-photo__label" aria-hidden="true">
        Фото
      </span>
    </span>
  )
}
