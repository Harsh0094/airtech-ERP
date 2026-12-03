# Phase 6 — Accessories, kits and quotation automation (DD-015)

## Status (2026-12-03)

| Sub-phase | State | Commit(s) |
|---|---|---|
| 6a: Indian amounts, multi-part intro, preset notes, sender | **Done** | `d466453`, `f3ec64d` (sender rule change) |
| 6b-1: data, migration 021, seed, master API | **Done** | `3b049ce` |
| 6b-2: master screens | **Done**, checked in the browser by the owner on 2026-12-03 (Sales sees no master menus) | `4f49601` |
| 6c: quotation form automation | **Done**, waiting for the owner's check. Includes migration 022 (blank rate) and the 3 polish items | see `git log` ("phase 6c") |
| 6d-fix: owner's 6c check (rows by id, letter attendees and intro, validity days, Outright Advance, Rental security deposit, duplicate report) | **Done**, waiting for the owner's check. Migration 023 to run by the owner. DD-015 rules 19-25 | see `git log` ("phase 6d-fix") |
| Templates | Moved to Phase 7b | none |

The owner applied migration 021 and ran `scripts/seed_accessories.py` on the real database. The result: 264 accessories, 324 compatibility links, 48 standard sets, 281 slot defaults, 12 accessories of type Other (mounting brackets) and 7 empty slots. These match the e2e trial run.

### Changes agreed after the plan was approved
- **Sender rule (supersedes 6a item 4 below).** The sender is the creator of the quotation, or of the revision. A draft save refreshes the sender (name, mobile, tel) only when the saver is that creator. Saves by a Sales Manager, Admin or approver never change it. The fallback is the enquiry owner, then the creator. Recorded in DD-014 and covered by unit and e2e tests.
- **Handset antennas.** The 44 Excel "Spare Part" rows with Part Type Antenna are also seeded, as type Antenna, so the Antenna slot can be filled. The owner confirmed this on 2026-12-03 (DD-015 rule 7).
- **Products list.** It hides accessories (`GET /products?accessories=false`). Accessories have their own screen.
- **Kit change log.** It records items by product code.
- **Delivery.** Stop after each sub-phase for the owner's check. The owner runs migrations and seeds themselves, after a backup. Never read `.env`.

### Polish items (do in 6c)
Reported by the owner on 2026-12-03 after the 6b-2 browser check. All three are on the Standard set panel of `ModelAccessoriesPage.tsx`.
1. **Qty box looks empty.** Show the value (default 1) and make the input wide enough to display it.
2. **Slot label input is too narrow.** "Leather Carrying Case" is cut off. Widen the input so typical labels show in full.
3. **Readable change history.** The history shows raw text ("slots: none → qty 1 label…"). Show one readable line per change instead, for example:
   - "Added slot Battery: KENWOOD-P0401 (qty 1)"
   - "Changed default Charger Tray: X → Y"
   - "Removed slot Belt Clip"

   Format it from the existing `accessory_master_audit` before/after data. The audit rows themselves stay unchanged (append-only).

### What 6c builds on (already in place)
- `quotation_items.inclusions`, `origin` and `link_key` columns (migration 021). They are not yet read or written by the quotation service.
- `GET /products/{id}/quote-options`: slots with their default and allowed options, extras, applicable kits, `verified` and `inclusions_text`.
- `POST /kits/{id}/expand {units, link_key}`: lines with an `origin` snapshot.
- Pure helpers in `backend/app/modules/accessories/expand.py`: `expand_kit`, `inclusions_text`, `slot_default_entries`.
- Frontend: `accessoriesApi.quoteOptions`, `kitsApi.expand` (`frontend/src/api/accessories.ts`), types `QuoteOptions` / `KitExpansion` (`frontend/src/api/types.ts`), and `inclusionsPreview` / `slotCandidates` (`frontend/src/lib/accessoryMaster.ts`).
- The quotation form already marks a missing price ("Price missing" / `priceMissing` in `frontend/src/lib/quotationForm.ts`). Approved addition 2 (block Submit for approval) is still to be built in 6c.

---

## Context
Test quotation QT-202612-969650 (Format C) needed 9 hand-typed accessory lines and a hand-typed "along with …" text. Today nothing links one product to another: there are no accessory, compatibility, standard-set or kit tables. Products live in `products` (DD-010) with HSN/SAC (DD-014), audited in `product_audit`. Phase 6 adds an accessory master, a model↔accessory compatibility table, standard sets and kits. It then uses them to fill the quotation form automatically. It also fixes 4 small PDF/form issues. The design is recorded as **DD-015**.

The work is delivered in 4 commits. I stop for your check after each one: **6a → 6b-1 → 6b-2 → 6c**. I never run migrate.py against your DB and never read .env.

### Additions you approved (they apply throughout)
1. **A model with no compatibility rows is not blocked.**
   - `quote-options` returns all active accessories of each slot type with `verified:false`. The form shows a "not verified" warning.
   - Save-time validation skips the compatibility 422 for that model, but inactive items are still blocked.
   - Tests cover this.
2. **A blank rate is never auto-filled.**
   - Such a line shows in red in the form.
   - **Submit for approval** is blocked with a clear message, both in the UI and in the backend `change_status` Draft→Pending Approval check. The backend returns 422 naming the lines.
   - Tests cover this.
3. **Run order at the end of 6b-1.** I print: backup → `python scripts/migrate.py` → `python scripts/seed_accessories.py --dry-run` → review the report → `python scripts/seed_accessories.py`.

### Decisions confirmed with you
- **Extras** have a per-extra toggle, *Included* or *Charged separately*. The default is Charged separately: the extra becomes its own priced line under the radio, in the same group, with the master rate. An Included extra joins the "along with" text and always carries the "changed" tag.
- **Kit prices** come from Format C. Antenna 4,200, RF cable 395/m, N-male 425, T-Connector 425, Power Supply 3,500. Installation is 5,000 for a Base Station and 10,000 for an Amplifier.
- **Excel seed** takes only the 220 *Accessory* rows. Their category is mapped to a type, and anything unmapped becomes type `Other`. Spare parts are not seeded.
- **Standard sets** are derived automatically where the answer is unique. See 6b-1.

---

## 6a — Small fixes (commit 1) — DONE (`d466453`, `f3ec64d`)
1. **Indian amounts.** Change `format_money` in `backend/app/modules/quotations/pdf_service_original.py:49` to lakh grouping (`1,87,200.00`). Negative values and the paise rounding stay as they are today. This is not one of the exact-string patched lines in `pdf_service.py`, but I'll check that those patch targets still match byte for byte. Every PDF total, rate and amount column goes through it. The letter, email and .eml carry no amounts; I'll grep to confirm.
2. **Multi-part intro.** In `templates/quotation.html:181`, add a line before the `part-index` list: `<p>Further in continuation to your requirement, we are pleased to quote for:</p>`.
3. **Part note presets.** In `frontend/src/pages/quotations/QuotationPartCard.tsx:428-454`, replace the hidden "Use a preset…" select with a visible **"Insert preset note"** button. It opens a list of preset cards that show the **full** text, already filled by `fillPreset`. Choosing a card inserts the whole text. If a note is already there, it asks before replacing it, as now. Before changing anything, I'll confirm whether the Airtalk text was actually being cut off (the select labels are truncated to 57 characters) and fix the root cause if so. A node test checks that `fillPreset` on the Airtalk preset returns the complete sentence with "Walkie-talkie, Base Station and Amplifier".
4. **Closing-block sender.**
   - On create, the sender is the creator (`_sender`, `service.py:607`).
   - On every draft save, `_REFRESH_SENDER` (`service.py:617`) becomes a snapshot of **the saving user**, using `full_name or name`, mobile and tel.
   - A revision uses the user who creates it.
   - If the sender is empty (old quotations), the PDF, email and .eml fall back to the **enquiry owner** (`sales_enquiries.assigned_to_user_id`: name, mobile, tel). The PDF uses this in `pdf_service.get_quotation` and in the email defaults.
   - Mob./Tel. print only when present (already conditional in `quotation.html:479-480`). The closing block now renders with the fallback too.

**Tests:** `tests/test_phase6a.py` covers Indian formatting (0, 999, 1,000, 1,87,200.00, 12,34,56,789.50), the intro line in rendered multi-part HTML, sender = last saver, fallback to the enquiry owner, and no Mob./Tel. line when empty. The frontend `tests/quotationParts.test.ts` gets the Airtalk preset case.

---

## 6b-1 — Data, migration, seed and master API (commit 2) — DONE (`3b049ce`)

### Migration `backend/migrations/021_accessories_kits.sql`
Add-only and idempotent (`IF NOT EXISTS`, `ON CONFLICT DO NOTHING`, fixed UUIDs, no semicolons in comments).

- **`products`**:
  - `accessory_type TEXT NULL`, with a CHECK constraint (NOT VALID) for: Battery, Charger, Antenna, Belt Clip, Carrying Case, Earpiece/Headset, Cable, Connector, Power Supply, Installation, Other.
  - `inclusion_label TEXT NULL`: the short name printed in "along with", e.g. "Li-on Battery".
  - `catalogue_ref TEXT NULL UNIQUE`: the Excel M001/P0010 id, used for idempotent re-seeding.
- **Categories:** add `Installation` to `product_categories`. Accessories go in the existing `Accessory` category.
- **`product_compatibility`**: `(model_product_id, accessory_product_id)` primary key, plus `created_by` and `created_at`.
- **`product_standard_slots`**: `slot_id`, `model_product_id`, `slot_type` (accessory type), `label` (e.g. "Charger Adaptor"), `default_accessory_id` (nullable), `qty NUMERIC` (default 1), `position`. Unique on (model, position).
- **`kits`**: `kit_id`, `name`, `applies_product_id` (nullable), `applies_category_id` (nullable; exactly one of the two is set), `target_sale_type` (default 'Outright Sale'), `part_title` (default "Outright offer for accessories of Public Mobile Radio Trunking System"), `default_remark`, `active`, timestamps, `created_by`/`updated_by`.
- **`kit_items`**: `kit_item_id`, `kit_id` (FK), `product_id` (FK), `qty_per_unit NUMERIC(16,3)`, `unit`, `position`.
- **`accessory_master_audit`**: `event_id`, `entity` (compatibility|slot|kit), `entity_id`, `action`, `actor_id`, `occurred_at`, `before_data`, `after_data`. Product and accessory field changes keep using `product_audit`.
- **`quotation_items`**:
  - `inclusions JSONB`: snapshot list `[{slot_type,label,product_id,product_code,name,qty,source:'default'|'swapped'|'extra'}]`.
  - `origin JSONB`: `{source:'standard'|'kit'|'extra', kit_id, kit_item_id, link_key, default:{description,qty,unit,rate,hsn_code,sac_code,remark,inclusions}}`.
  - `link_key TEXT`: the stable key that ties kit and extra lines to their main line across replace-all saves.
- **Seeded from the formats** (fixed UUIDs, brand `Generic`, Format C prices, Nos unless noted):
  - Antenna for Base Station: HSN 852560111, 4,200
  - Antenna for Amplifier: HSN 852560111, 4,200
  - RF Cable for Base Station: HSN 85442010, Mtrs, 395
  - RF Cable for Amplifier: HSN 85442010, Mtrs, 395
  - N-male Connector for Base Station: HSN 85369090, 425
  - N-male Connector for Amplifier: HSN 85369090, 425
  - T-Connector for Amplifier: HSN 85369090, 425
  - Power Supply for Base Station: HSN 85044090, 3,500
  - Power Supply for Amplifier: HSN 85044090, 3,500
  - Installation charges for Base Station: SAC 998716, type Installation, category Installation, 5,000
  - Installation charges for Amplifier: SAC 998716, type Installation, category Installation, 10,000
- **Seeded kits.** Both use the remark "You need to buy these items because these items can't be reused."
  - *Base Station installation kit* (category Base Station), per unit: Antenna 1, RF Cable 50 m, N-male 2, Power Supply 1, Installation 1.
  - *Amplifier installation kit* (category Amplifier), per unit: Antenna 5, RF Cable 150 m, N-male 10, T-Connector 4, Power Supply 1, Installation 1. Two amplifiers reproduce Format C exactly: 10, 300, 20, 8, 2, 2.

### Seed script `backend/scripts/seed_accessories.py`
It has `--dry-run` and `--file`, and mirrors `scripts/seed_products.py`.
- **Accessories.** Read the `Products` sheet and keep the rows whose Item Type is Accessory. Map Category/Part Type to a type: Battery→Battery, Charger→Charger, Antenna→Antenna, Housing & Case/Leather Case→Carrying Case, belt clip→Belt Clip, Audio→Earpiece/Headset, Cable/Connector→Cable or Connector, Power→Power Supply, anything else→Other. Upsert by `catalogue_ref`, with no prices, and audit as `imported_create`/`imported_update`.
- **Compatibility.** Map the `Compatibility` sheet's Model ID to the model product using the same brand/model(+band) mapping that `seed_products.map_models` uses, which I'll reuse. This also backfills `catalogue_ref` on the models. Insert the links, skipping duplicates.
- **Standard sets.** For each Handset, create slots Battery ("Li-on Battery"), Belt Clip, Antenna, Charger Adaptor, Charger Tray and Carrying Case ("Leather Carrying Case"). A slot gets a default when exactly one compatible accessory of that type (or matching name, to tell adaptor from tray) exists. Otherwise the slot stays empty.
- The script prints a report: rows mapped to Other, unmatched models, and empty slots.

### Backend module `app/modules/accessories/`
It has `service.py`, `schemas.py`, `expand.py` (pure functions) and the router `endpoints/accessories.py`, registered in `router.py` and added to the Postman `ORDER` list.

**Roles:** `MANAGERS = ("Admin","Store Manager")` for every write, as in `products.py:22-25`. `PICKERS` (Sales roles plus managers) get read-only option endpoints.

| Route | Roles |
|---|---|
| `GET/POST /accessories`, `PATCH /accessories/{id}`, `/{id}/deactivate`, `/{id}/activate`, `/{id}/history` | MANAGERS |
| `GET /accessories/export`, `POST /accessories/import?dry_run=` | MANAGERS |
| `GET/PUT /products/{model_id}/compatibility` | GET: PICKERS, PUT: MANAGERS |
| `GET/PUT /products/{model_id}/standard-set` | GET: PICKERS, PUT: MANAGERS |
| `GET /accessories/compatibility/export`, `POST /accessories/compatibility/import?dry_run=` | MANAGERS |
| `GET/POST /kits`, `GET/PATCH /kits/{id}`, `/kits/{id}/deactivate`, `/kits/{id}/activate`, `/kits/{id}/history` | MANAGERS |
| `GET /products/{id}/quote-options?sale_type=` | PICKERS |
| `POST /kits/{id}/expand` | PICKERS |

- **Accessories** reuse the products service (`_apply_update`, `_audit`, `validate_row`, `read_xlsx`/`export_xlsx`). `accessory_type` is required and the category is Accessory or Installation.
- **Compatibility import/export** uses the columns `Model code, Accessory code` and is all-or-nothing.
- **`quote-options`** is the single call the form needs. It returns the slots, with their default and the compatible active options per slot type, the compatible extras, and the kits that apply to the product or its category.
- **`/kits/{id}/expand`** takes `{units}` and returns lines `{description, product_id, product_code, qty = qty_per_unit × units, unit, rate = sale_price (blank if missing), hsn_code, sac_code, remark, origin}`.
- **Writes and audit.** A PUT replaces the set, computes the added and removed difference, and writes `accessory_master_audit` with the old and new values. Kit edits audit their header fields and the item list. Nothing is ever hard-deleted.

**Tests** (`tests/test_accessories.py`, FakeDB pattern as in `test_quotation_parts.py`):
- role permissions (Sales gets 403 on every write)
- `accessory_type` validation
- the audit row on PATCH, PUT compatibility and kit edit, with old → new values
- import dry-run
- kit expansion: qty scaling for 2 amplifiers giving 10/300/20/8/2/2, HSN/SAC, remark, missing price left blank
- an inactive kit or item is excluded
- migration 021 has no `DROP` and no `;` in comments

Postman requests come from `export_postman_collection.py --offline`.

---

## 6b-2 — Master screens (commit 3) — DONE (`4f49601`)
All screens use `canManageProducts`. They sit in the "Master data" nav section of `src/components/Layout.tsx`, with routes in `src/App.tsx`.
- `pages/accessories/AccessoryListPage.tsx`: filters by type, active and q, plus import (dry-run preview, then apply) and export for accessories and compatibility. It reuses the patterns of `ProductListPage` and `ProductImportPage`.
- `AccessoryFormPage.tsx`: code, name, type, HSN or SAC, unit (Nos/Mtrs), sale price, inclusion label, active, and history.
- `pages/products/ModelAccessoriesPage.tsx` at `/products/:id/accessories` (linked from the product list), in two panels:
  - **Compatibility:** a checklist of accessories filtered by type, with search.
  - **Standard set:** slot rows (type, label, default chosen from compatible accessories only, qty, up/down order), a live "along with …" preview, and history.
- `pages/kits/KitListPage.tsx` and `KitFormPage.tsx`: name, applies-to (product or category), target sale type, part title, default remark, active, items (product picker, qty per unit, unit) and history.
- New code: `src/api/accessories.ts`, `src/api/kits.ts`, types in `types.ts`, and `ACCESSORY_TYPES` in `constants.ts`, mirroring the backend Literal.

---

## 6c — Quotation form automation (commit 4) — DONE (waiting for the owner's check)

**Agreed at the start of 6c (2026-12-03).** `quotation_items.rate` was NOT NULL, so a blank rate could not be saved. The owner chose a nullable rate: migration `022_quotation_item_blank_rate.sql`, which the owner applies. A blank rate counts as 0, prints empty and blocks Submit for approval (DD-015 rule 18). Kit lines also store `origin.units` and `origin.kit_name`, so the form can offer the quantity update.
Also includes the 3 polish items listed under Status → Polish items.

### Backend (`app/modules/quotations/`)
- `QuotationItemIn` gets `inclusions`, `origin` and `link_key`. `_insert_items` stores them, `_fetch` returns them, and `_copy_parts` copies them on revision.
- **Save-time validation** (`accessories/service.validate_quote_lines`), on create and draft edit:
  - every inclusion and every extra line whose `origin.source='extra'` must be **compatible** with its main line's product
  - every inclusion and every kit line must be **active**
  - an exception applies when the same product is already in the stored draft (or the quotation it was revised from), so old quotations keep their accessories
  - a violation returns 422 with readable text
- **"Changed" tag.** On fetch, each line gets `changed: bool` and `changed_fields: []`. These compare the current description, qty, unit, rate, HSN/SAC, remark and inclusions against `origin.default`.
  - A line with origin `extra` whose inclusion has `source='extra'` (Included) is always changed.
  - Any swapped or removed slot is changed.
- The master is only ever read here. `origin.default` and `inclusions` are the snapshot.
- **PDF.** The description prints as `description + ", along with " + labels joined with ", " + "."` when `inclusions` is not empty. This reproduces the Format line "Rental Charges for Walkie-talkie, along with Li-on Battery, Belt Clip, Antenna, Charger Adaptor, Charger Tray, Leather Carrying Case." The label is the accessory's `inclusion_label`, falling back to the slot label and then the name. The pure helper is `parts.inclusions_text` and is shared by the PDF and the API.
- `_ITEM_KEYS` gains `inclusions`, so draft history (F23) records changes to inclusions.

### Frontend
Mostly in `src/lib/accessoryForm.ts` as pure, node-testable functions. Only type imports are allowed there, as in `quotationForm.ts`.
- **Picking a model** (`ItemEditor.pickProduct`, `QuotationPartCard.tsx:625`) calls `quote-options`. It fills `inclusions` from the slot defaults, sets `origin={source:'standard', default:{…}}`, gives the row a `link_key`, and shows a preview of the "along with" text under the description.
- **"Accessories" panel** on that line, with one row per slot:
  - **Swap:** a select that lists **only the compatible** options of that slot type.
  - **Remove:** an × button.
  - **+ Add extra:** compatible extras only, each with the toggle *Charged separately* (the default) or *Included*.
    - Charged separately inserts a priced line directly under the radio, in the same group, with the master rate, `origin.source='extra'` and the same `link_key`.
    - Included adds it to the inclusions with `source:'extra'`.
- **Kit prompt.** After a product is picked or its qty changes, if `quote-options.kits` is not empty, the form shows the banner **"Add <kit name> (x<qty>)?"**. Yes means:
  - find the Outright Sale part, or create one titled from `kit.part_title` and placed as Part A, re-lettering the others
  - find the group for this kit and `link_key`, or create one titled with the kit name
  - put the lines from `/kits/{id}/expand` (units = main qty) into that group, each with `origin.source='kit'`
- **Qty change on the main line** with existing kit lines shows "Update <kit name> quantities to x<n>?". Yes rescales only the qty of the linked kit lines. It never overwrites a rate the user edited.
- Every line stays fully editable.
- **Detail page.** `QuotationDetailPage.tsx:850-864` shows a **"changed"** badge (tooltip lists `changed_fields`), the inclusions text, and "(included extra)" markers. Approvers see these in Pending Approval.
- `types.ts` and `quotationForm.ts` are updated: `ItemRow` gains `inclusions`, `origin` and `linkKey`, and `itemsPayload`, `itemRowFromSaved` and `partsPayload` carry them.

**Tests:**
- Backend `tests/test_quotation_accessories.py`:
  - inclusions text from slots
  - a swap to a non-compatible accessory gives 422
  - a compatible swap is accepted
  - adding or removing extras
  - a deactivated accessory is blocked on a new quotation but kept on an existing draft or revision
  - the changed tag and its fields
  - an Included extra counts as changed
  - a revision copies `inclusions` and `origin`
  - the PDF prints "along with"
- Frontend `tests/accessoryForm.test.ts`: slot fill, compatible-only swap options, extra toggle (line vs inclusion), kit expansion into a new Part A Outright part with re-lettering, qty update scaling, changed detection.
- Frontend `tests/accessoryMaster.test.ts`: the standard-set history formatter (a pure helper in `src/lib/accessoryMaster.ts`) gives the added, changed-default and removed slot lines (polish item 3).

---

## DD-015 in `docs/DESIGN_DECISIONS.md`
It follows the existing heading format and is written in 6b-1, then updated in 6c with the form rules. It covers:
- accessory types (with Other)
- accessories as products with `accessory_type` and `inclusion_label`
- compatibility, slots and kits, with the per-unit qty rule
- Format C prices
- the seeding rules
- the master audit
- that deactivated means not pickable while the snapshot keeps it
- the extras toggle and the changed-tag rules
- that the master is never written from a quotation

It also updates the DD count in line 9, and fixes the stale "Record as DD-006" in `docs/ROADMAP.md:119` so that it points at DD-015.

## Verification (each sub-phase)
- From `backend/`: `pytest -m "not e2e"` all green, then `pytest -m e2e`, which uses the throwaway cluster from `tests/pg_server.py` and also applies migration 021 there, never your DB.
- `python scripts/export_postman_collection.py --offline`. The collection diff should show only the new requests.
- From `frontend/`: `npm run build`, `npm run lint` and `npm test`.
- For 6a, render a multi-part PDF HTML in tests and check `1,87,200.00`, the intro line and the sender.
- After your backup and your own `migrate.py`, the manual check is to recreate QT-202612-969650: pick the radio model, which fills the "along with" text, then 2 Amplifiers plus a Base Station in Rental, and accept both kit prompts. Part A should then match Format C with no manual lines.
- Commit after each of 6a, 6b-1, 6b-2 and 6c, with the attribution line, and stop for your check.
