import { useState } from 'react'
import { clientLogger } from '../../../shared/logging/clientLogger'
import { FormField, type FormFieldProps } from '../../../shared/components/FormField'

type PasswordFieldProps = Omit<FormFieldProps, 'type' | 'endAdornment'>

export function PasswordField(props: PasswordFieldProps) {
  const [visible, setVisible] = useState(false)

  const toggleVisibility = () => {
    const nextVisible = !visible
    setVisible(nextVisible)
    clientLogger.info('form.password_visibility_toggled', {
      field: props.name,
      visible: nextVisible,
    })
  }

  return (
    <FormField
      {...props}
      type={visible ? 'text' : 'password'}
      endAdornment={
        <button
          type="button"
          className="password-toggle"
          onClick={toggleVisibility}
          disabled={props.disabled}
          aria-label={visible ? 'Скрыть пароль' : 'Показать пароль'}
          aria-pressed={visible}
        >
          {visible ? 'Скрыть' : 'Показать'}
        </button>
      }
    />
  )
}
