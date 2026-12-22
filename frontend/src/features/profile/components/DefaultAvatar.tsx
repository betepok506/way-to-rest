export function DefaultAvatar() {
  return (
    <svg
      className="default-avatar"
      viewBox="0 0 64 64"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="32" cy="32" r="32" fill="#0f684b" />
      <circle cx="32" cy="24" r="11" fill="#d8f3e4" />
      <path
        d="M12 56c2.5-11 10.3-18 20-18s17.5 7 20 18"
        fill="#d8f3e4"
      />
    </svg>
  )
}
