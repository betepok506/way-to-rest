import {
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'

type ExpandableTextTag = 'h2' | 'p' | 'span'

interface ExpandableTextProps {
  text: string
  lines: number
  label: string
  as?: ExpandableTextTag
  className?: string
  id?: string
}

export function ExpandableText({
  text,
  lines,
  label,
  as: TextTag = 'p',
  className,
  id,
}: ExpandableTextProps) {
  const textRef = useRef<HTMLElement | null>(null)
  const [expanded, setExpanded] = useState(false)
  const [overflowing, setOverflowing] = useState(false)
  const generatedId = useId()
  const contentId = id ?? generatedId

  const setTextElement = (node: HTMLElement | null) => {
    textRef.current = node
  }

  useLayoutEffect(() => {
    const element = textRef.current
    if (!element || expanded) {
      return
    }

    const measure = () => {
      setOverflowing(element.scrollHeight > element.clientHeight + 1)
    }
    measure()

    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', measure)
      return () => window.removeEventListener('resize', measure)
    }

    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [expanded, lines, text])

  const contentClassName = [
    'expandable-text__content',
    expanded ? '' : 'expandable-text__content--clamped',
    className ?? '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className="expandable-text">
      <TextTag
        ref={setTextElement}
        id={contentId}
        className={contentClassName}
        style={expanded ? undefined : { WebkitLineClamp: lines }}
      >
        {text}
      </TextTag>
      {overflowing ? (
        <button
          type="button"
          className="expandable-text__toggle"
          aria-expanded={expanded}
          aria-controls={contentId}
          aria-label={
            expanded ? `Свернуть ${label}` : `Показать полностью: ${label}`
          }
          onClick={() => setExpanded((current) => !current)}
        >
          {expanded ? 'Свернуть' : 'Показать полностью'}
        </button>
      ) : null}
    </div>
  )
}
