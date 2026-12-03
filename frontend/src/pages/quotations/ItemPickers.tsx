// Category and product pickers for a quotation line (Phase 2).
import { useEffect, useRef, useState, type Ref } from 'react'
import type { QuotationCategory } from '../../api/constants'
import { productsApi } from '../../api/products'
import type { Product, ProductCategory } from '../../api/types'
import { Combobox } from '../../components/Combobox'
import { formatMoney } from '../../lib/format'
import { isOutright, matchCategories, productLabel, productRate } from '../../lib/quotationForm'

export function CategoryPicker({
  categories,
  value,
  onSelect,
  inputRef,
}: {
  categories: ProductCategory[]
  value: string
  onSelect: (category: ProductCategory) => void
  inputRef?: Ref<HTMLInputElement>
}) {
  const selected = categories.find((c) => c.category_id === value)?.name ?? ''
  // null = showing the selected name; a string = what the user is typing.
  const [typing, setTyping] = useState<string | null>(null)
  const text = typing ?? selected
  return (
    <Combobox
      ariaLabel="Product category"
      placeholder="Category"
      text={text}
      onTextChange={setTyping}
      options={matchCategories(categories, typing ?? '')}
      getKey={(c) => c.category_id}
      renderOption={(c) => c.name}
      onSelect={(c) => {
        setTyping(null)
        onSelect(c)
      }}
      onCancel={() => setTyping(null)}
      inputRef={inputRef}
    />
  )
}

export function ProductPicker({
  categoryId,
  label,
  saleType,
  onSelect,
  inputRef,
}: {
  categoryId: string
  label: string
  saleType: QuotationCategory | ''
  onSelect: (product: Product) => void
  inputRef?: Ref<HTMLInputElement>
}) {
  const [typing, setTyping] = useState<string | null>(null)
  // The text to search for; null = no search wanted (list closed).
  const [query, setQuery] = useState<string | null>(null)
  const [results, setResults] = useState<Product[]>([])
  const [loading, setLoading] = useState(false)
  const request = useRef(0)

  useEffect(() => {
    if (query === null) return
    const id = ++request.current
    // Debounced so typing "K90" sends one request, not three.
    const timer = setTimeout(() => {
      setLoading(true)
      productsApi
        .search(query, categoryId)
        .then((found) => id === request.current && setResults(found))
        .catch(() => id === request.current && setResults([]))
        .finally(() => id === request.current && setLoading(false))
    }, 150)
    return () => clearTimeout(timer)
  }, [query, categoryId])

  const reset = () => {
    setTyping(null)
    setQuery(null)
  }

  return (
    <Combobox
      ariaLabel="Product"
      placeholder={categoryId ? 'Type model…' : 'Search all products…'}
      text={typing ?? label}
      onTextChange={(t) => {
        setTyping(t)
        setQuery(t)
      }}
      onOpen={() => setQuery(typing ?? '')}
      options={query === null ? [] : results}
      loading={loading}
      emptyText="No active product matches. Type a free-text description instead."
      getKey={(p) => p.product_id}
      renderOption={(p) => {
        const rate = productRate(p, saleType)
        return (
          <div className="flex items-baseline justify-between gap-3">
            <span>
              <span className="font-medium">{productLabel(p)}</span>
              <span className="ml-2 text-xs text-slate-500">{p.name}</span>
            </span>
            {rate !== null ? (
              <span className="whitespace-nowrap tabular-nums text-slate-600">{formatMoney(rate)}</span>
            ) : isOutright(saleType) || saleType === 'Rental' ? (
              <span className="whitespace-nowrap text-xs font-medium text-amber-700">Price missing</span>
            ) : null}
          </div>
        )
      }}
      onSelect={(p) => {
        reset()
        onSelect(p)
      }}
      onCancel={reset}
      inputRef={inputRef}
    />
  )
}
