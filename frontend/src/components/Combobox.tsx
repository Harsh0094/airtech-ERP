// Keyboard-first combobox (ARIA combobox + listbox) for the quotation pickers (Phase 2).
// Type to filter, ↑/↓ to move, Enter or Tab to pick, Esc to close.
import { useId, useState, type ReactNode, type Ref } from 'react'

const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(' ')

export function Combobox<T>({
  text,
  onTextChange,
  options,
  getKey,
  renderOption,
  onSelect,
  onOpen,
  onCancel,
  loading,
  emptyText = 'No matches',
  placeholder,
  inputRef,
  className,
  ariaLabel,
}: {
  /** The input's text (controlled by the caller). */
  text: string
  onTextChange: (text: string) => void
  options: T[]
  getKey: (option: T) => string
  renderOption: (option: T) => ReactNode
  /** Called with the picked option. The caller moves focus to the next field. */
  onSelect: (option: T) => void
  /** Called when the list opens without typing (focus or ↓), e.g. to load suggestions. */
  onOpen?: () => void
  /** Called on Esc or blur without a pick, so the caller can restore the text. */
  onCancel?: () => void
  loading?: boolean
  emptyText?: string
  placeholder?: string
  inputRef?: Ref<HTMLInputElement>
  className?: string
  ariaLabel: string
}) {
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [typed, setTyped] = useState(false)
  const highlighted = Math.min(active, Math.max(options.length - 1, 0))

  const show = () => {
    if (!open) onOpen?.()
    setOpen(true)
  }
  const close = () => {
    setOpen(false)
    setTyped(false)
  }
  const pick = (option: T) => {
    close()
    onSelect(option)
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault()
        if (!open) show()
        else setActive(Math.min(highlighted + 1, options.length - 1))
        break
      case 'ArrowUp':
        e.preventDefault()
        setActive(Math.max(highlighted - 1, 0))
        break
      case 'Enter':
        // Never submit the quotation form from a picker.
        e.preventDefault()
        if (open && options[highlighted]) pick(options[highlighted])
        break
      case 'Tab':
        // Tab after typing picks the highlighted option. The caller then moves focus,
        // so the browser's own Tab is suppressed to avoid skipping a field.
        if (open && typed && options[highlighted] && !e.shiftKey) {
          e.preventDefault()
          pick(options[highlighted])
        } else {
          close()
        }
        break
      case 'Escape':
        if (open) {
          e.preventDefault()
          e.stopPropagation()
          close()
          onCancel?.()
        }
        break
    }
  }

  return (
    <div className={cx('relative', className)}>
      <input
        ref={inputRef}
        role="combobox"
        aria-label={ariaLabel}
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && options[highlighted] ? `${listId}-${highlighted}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={text}
        onChange={(e) => {
          onTextChange(e.target.value)
          setTyped(true)
          setActive(0)
          setOpen(true)
        }}
        onFocus={(e) => {
          e.target.select()
          show()
        }}
        onBlur={() => {
          if (open) {
            close()
            onCancel?.()
          }
        }}
        onKeyDown={onKeyDown}
        className="block w-full rounded-md border-0 bg-white px-2 py-2 text-sm text-slate-900 shadow-xs ring-1 ring-inset ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-inset focus:ring-indigo-600"
      />
      {open && (
        <ul
          id={listId}
          role="listbox"
          className="absolute left-0 z-30 mt-1 max-h-72 w-full min-w-72 overflow-auto rounded-md bg-white py-1 text-sm shadow-lg ring-1 ring-slate-200"
        >
          {options.map((option, i) => (
            <li
              key={getKey(option)}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === highlighted}
              // mousedown, not click: picking must happen before the input's blur closes the list.
              onMouseDown={(e) => {
                e.preventDefault()
                pick(option)
              }}
              onMouseEnter={() => setActive(i)}
              className={cx('cursor-pointer px-3 py-1.5', i === highlighted ? 'bg-indigo-50 text-indigo-900' : 'text-slate-700')}
            >
              {renderOption(option)}
            </li>
          ))}
          {options.length === 0 && <li className="px-3 py-1.5 text-slate-400">{loading ? 'Searching…' : emptyText}</li>}
        </ul>
      )}
    </div>
  )
}
