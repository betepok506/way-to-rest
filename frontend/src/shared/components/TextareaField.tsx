import { useId } from 'react'
import './form.css'
import { MissingIndicator } from './MissingIndicator'

export interface TextareaFieldProps {
  name: string
  label: string
  value: string
  onChange: (value: string) => void
  onBlur?: () => void
  error?: string
  hint?: string
  rows?: number
  placeholder?: string
  disabled?: boolean
  required?: boolean
  spellCheck?: boolean
  missing?: boolean
  maxLength?: number
}

export function TextareaField({
  name,
  label,
  value,
  onChange,
  onBlur,
  error,
  hint,
  rows = 4,
  placeholder,
  disabled = false,
  required = true,
  spellCheck,
  missing = false,
  maxLength,
}: TextareaFieldProps) {
  const generatedId = useId()
  const inputId = `${name}-${generatedId}`
  const errorId = `${inputId}-error`
  const hintId = `${inputId}-hint`
  const describedBy = [hint ? hintId : null, error ? errorId : null]
    .filter((item): item is string => item !== null)
    .join(' ')

  return (
    <div className="field">
      <label className="field-label" htmlFor={inputId}>
        <span>{label}</span>
        {missing ? <MissingIndicator /> : null}
      </label>
      <textarea
        id={inputId}
        name={name}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        className="field-input field-textarea"
        rows={rows}
        placeholder={placeholder}
        disabled={disabled}
        required={required}
        maxLength={maxLength}
        spellCheck={spellCheck}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
      />
      {hint ? (
        <p id={hintId} className="field-hint">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="field-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}
