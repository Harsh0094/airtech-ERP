import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { productsApi } from "../../api/products";
import type { Product, ProductInput, RentalPeriodUnit } from "../../api/types";
import {
  Button,
  Card,
  ErrorBanner,
  Field,
  Input,
  Loading,
  PageHeader,
  Select,
  Textarea,
} from "../../components/ui";
import { formatDateTime, formatMoney } from "../../lib/format";
import { useAction, useAsync } from "../../lib/useAsync";

const PERIODS: RentalPeriodUnit[] = ["day", "week", "month", "year"];

interface FormState {
  category_id: string;
  brand: string;
  model_number: string;
  name: string;
  description: string;
  unit: string;
  sale_price: string;
  rental_price: string;
  /** DD-019: blank = daily price missing (never calculated from the monthly price). */
  rental_price_daily: string;
  rental_period_unit: RentalPeriodUnit;
  gst_rate: string;
  hsn_code: string;
  sac_code: string;
  /** 6d: blank = the category's security deposit per unit. */
  deposit_per_unit: string;
  /** DD-021 (#18): blank = the category's "along with" text. */
  along_with_text: string;
}

const EMPTY: FormState = {
  category_id: "",
  brand: "",
  model_number: "",
  name: "",
  description: "",
  unit: "Nos",
  sale_price: "",
  rental_price: "",
  rental_price_daily: "",
  rental_period_unit: "month",
  gst_rate: "18",
  hsn_code: "",
  sac_code: "",
  deposit_per_unit: "",
  along_with_text: "",
};

/** Blank means "price missing" (DD-010). */
const price = (v: string) => (v.trim() === "" ? null : Number(v));

function toForm(p: Product): FormState {
  return {
    category_id: p.category_id,
    brand: p.brand ?? "",
    model_number: p.model_number ?? "",
    name: p.name,
    description: p.description ?? "",
    unit: p.unit ?? "Nos",
    sale_price: p.sale_price === null ? "" : String(p.sale_price),
    rental_price: p.rental_price === null ? "" : String(p.rental_price),
    rental_price_daily:
      p.rental_price_daily === null || p.rental_price_daily === undefined ? "" : String(p.rental_price_daily),
    rental_period_unit: p.rental_period_unit ?? "month",
    gst_rate: p.gst_rate === null ? "18" : String(p.gst_rate),
    hsn_code: p.hsn_code ?? "",
    sac_code: p.sac_code ?? "",
    deposit_per_unit:
      p.deposit_per_unit === null || p.deposit_per_unit === undefined
        ? ""
        : String(p.deposit_per_unit),
    along_with_text: p.along_with_text ?? "",
  };
}

export function ProductFormPage() {
  const { id } = useParams();
  const existing = useAsync(
    () => (id ? productsApi.get(id) : Promise.resolve(null)),
    [id],
  );
  if (id && !existing.data) {
    return existing.error ? (
      <ErrorBanner error={existing.error} />
    ) : (
      <Loading />
    );
  }
  return <ProductForm key={id ?? "new"} id={id} product={existing.data} />;
}

function ProductForm({
  id,
  product,
}: {
  id: string | undefined;
  product: Product | null;
}) {
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(
    product ? toForm(product) : EMPTY,
  );
  const [errors, setErrors] = useState<
    Partial<Record<keyof FormState, string>>
  >({});
  const categories = useAsync(() => productsApi.categories(), []);
  const history = useAsync(
    () => (id ? productsApi.history(id) : Promise.resolve([])),
    [id],
  );
  const save = useAction();
  const category = categories.data?.find((c) => c.category_id === form.category_id);
  const categoryDeposit = category?.deposit_per_unit ?? 0;

  const set = (key: keyof FormState) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });

  const validate = () => {
    const next: typeof errors = {};
    for (const key of [
      "category_id",
      "brand",
      "model_number",
      "name",
    ] as const) {
      if (!form[key].trim()) next[key] = "Required";
    }
    for (const key of ["sale_price", "rental_price", "rental_price_daily", "deposit_per_unit"] as const) {
      const v = price(form[key]);
      if (v !== null && (Number.isNaN(v) || v < 0))
        next[key] = "Enter a number of 0 or more, or leave blank";
    }
    const gst = Number(form.gst_rate);
    if (form.gst_rate.trim() === "" || Number.isNaN(gst) || gst < 0 || gst > 28)
      next.gst_rate = "GST must be between 0 and 28";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validate()) return;
    const body: ProductInput = {
      category_id: form.category_id,
      brand: form.brand.trim(),
      model_number: form.model_number.trim(),
      name: form.name.trim(),
      description: form.description.trim() || null,
      unit: form.unit.trim() || "Nos",
      sale_price: price(form.sale_price),
      rental_price: price(form.rental_price),
      rental_price_daily: price(form.rental_price_daily),
      rental_period_unit: form.rental_period_unit,
      gst_rate: Number(form.gst_rate),
      hsn_code: form.hsn_code.trim() || null,
      sac_code: form.sac_code.trim() || null,
      deposit_per_unit: price(form.deposit_per_unit),
      along_with_text: form.along_with_text.trim() || null,
    };
    const saved = await save.run(() =>
      id ? productsApi.update(id, body) : productsApi.create(body),
    );
    if (saved) navigate("/products");
  };

  return (
    <>
      <PageHeader
        title={
          product
            ? `Edit ${product.brand ?? ""} ${product.model_number ?? ""}`
            : "Add product"
        }
        subtitle={
          product
            ? `Code ${product.product_code}${product.active ? "" : " · Inactive"}`
            : undefined
        }
      />
      <ErrorBanner error={categories.error ?? save.error} className="mb-4" />
      <form onSubmit={submit} className="space-y-6">
        <Card title="Product">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Category" required error={errors.category_id}>
              <Select
                value={form.category_id}
                onChange={set("category_id")}
                placeholder="Select…"
                options={(categories.data ?? [])
                  .filter((c) => c.active || c.category_id === form.category_id)
                  .map((c) => ({ value: c.category_id, label: c.name }))}
              />
            </Field>
            <Field label="Brand" required error={errors.brand}>
              <Input
                value={form.brand}
                onChange={set("brand")}
                maxLength={100}
              />
            </Field>
            <Field label="Model number" required error={errors.model_number}>
              <Input
                value={form.model_number}
                onChange={set("model_number")}
                maxLength={100}
              />
            </Field>
            <Field label="Name" required error={errors.name}>
              <Input value={form.name} onChange={set("name")} maxLength={255} />
            </Field>
            <Field label="Description" className="sm:col-span-2">
              <Textarea
                value={form.description}
                onChange={set("description")}
              />
            </Field>
            <Field
              label='"Along with" text'
              className="sm:col-span-2"
              hint={`Added to the quotation line, e.g. "along with N-male Connectors, …". Blank = the category's text${
                category?.along_with_text ? `: "${category.along_with_text}"` : ""
              }.`}
            >
              <Input value={form.along_with_text} onChange={set("along_with_text")} maxLength={500} />
            </Field>
            <Field label="Unit">
              <Input value={form.unit} onChange={set("unit")} maxLength={30} />
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="HSN code" hint="Goods. Printed under the quotation line.">
                <Input value={form.hsn_code} onChange={set("hsn_code")} maxLength={20} />
              </Field>
              <Field label="SAC code" hint="Services (rental, installation).">
                <Input value={form.sac_code} onChange={set("sac_code")} maxLength={20} />
              </Field>
            </div>
          </div>
        </Card>
        <Card title="Prices">
          <div className="grid gap-4 sm:grid-cols-4">
            <Field
              label="Sale price (₹)"
              error={errors.sale_price}
              hint="Leave blank if not known yet (shown as Price missing)."
            >
              <Input
                type="number"
                min={0}
                step="0.01"
                value={form.sale_price}
                onChange={set("sale_price")}
              />
            </Field>
            <Field label="Rental price (₹)" error={errors.rental_price}>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={form.rental_price}
                onChange={set("rental_price")}
              />
            </Field>
            <Field
              label="Rental price per day (₹)"
              error={errors.rental_price_daily}
              hint="For Rental lines quoted in Days. Blank = missing; never worked out from the monthly price."
            >
              <Input
                type="number"
                min={0}
                step="0.01"
                value={form.rental_price_daily}
                onChange={set("rental_price_daily")}
              />
            </Field>
            <Field label="Rental period">
              <Select
                value={form.rental_period_unit}
                onChange={set("rental_period_unit")}
                options={PERIODS}
              />
            </Field>
            <Field label="GST %" required error={errors.gst_rate}>
              <Input
                type="number"
                min={0}
                max={28}
                step="0.01"
                value={form.gst_rate}
                onChange={set("gst_rate")}
              />
            </Field>
            <Field
              label="Security deposit / unit (₹)"
              error={errors.deposit_per_unit}
              className="sm:col-span-2"
              hint={`Rental quotations: qty × this, no GST. Blank = the category's ${formatMoney(categoryDeposit)}.`}
            >
              <Input
                type="number"
                min={0}
                step="0.01"
                value={form.deposit_per_unit}
                onChange={set("deposit_per_unit")}
                placeholder={String(categoryDeposit)}
              />
            </Field>
          </div>
        </Card>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate("/products")}>
            Cancel
          </Button>
          <Button type="submit" loading={save.pending}>
            {id ? "Save changes" : "Add product"}
          </Button>
        </div>
      </form>
      {id && history.data && history.data.length > 0 && (
        <Card title="Change history" className="mt-6">
          <ul className="space-y-2 text-sm">
            {history.data.map((h) => (
              <li key={h.event_id}>
                <span className="font-medium">
                  {h.action.replace(/_/g, " ")}
                </span>{" "}
                by {h.actor_name ?? "unknown"} · {formatDateTime(h.occurred_at)}
                {h.before_data && (
                  <span className="text-slate-500">
                    {" — "}
                    {Object.keys(h.after_data)
                      .map(
                        (k) =>
                          `${k}: ${String(h.before_data?.[k] ?? "—")} → ${String(h.after_data[k] ?? "—")}`,
                      )
                      .join(", ")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
