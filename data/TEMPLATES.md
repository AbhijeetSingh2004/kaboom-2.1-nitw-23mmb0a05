# Order form templates

Design spec for the four document templates used by the synthetic data generator.
Every value printed in a document comes from `ground_truth.json`; this spec only defines layout and wording.

**How they are built:** every template is written as a Word document with python-docx and converted to PDF with LibreOffice (`data/generation/generate_contracts.py`). Template A documents reach the pipeline as `.docx`; Templates B, C and D as `.pdf`. Input files are named `DOC001.docx`, `DOC002.pdf`, and so on, in `data/documents/`.

**Template letters follow the ground truth file:** `TEMPLATE_C` = legal-heavy, `TEMPLATE_D` = scanned-looking.

## Shared conventions (all templates)

- **Seller:** Kaboom Software, Inc., 1200 Meridian Works Lane, Suite 400, Austin, TX 78701 (fictional address). Seller signatory: *Daniel Okonkwo-Reyes, VP Sales* (fictional).
- **Product:** "Kaboom Workflow Automation Platform" (plus add-ons where a table needs line items).
- **Order form number:** `OF-<year>-<3 digits>` printed on every document. DOC012 prints the same number as DOC007 (same contract, scanned twice).
- **Signatures:** never an image of a real signature. Use a typed name in a script-style font, or the line "Signed electronically by <name> on <date>".
- **Signature date:** on or a few days before the start date, never after it.
- **No unrequested values:** a document never prints a value that the ground truth marks `missing` (e.g. no payment line at all in DOC008), and never prints a second value for a field unless the ground truth marks it `flagged`.
- **Distractor numbers are allowed** (liability caps, MSA dates, quote numbers, "Received" stamps). They test grounding, must not be the correct answer for any extracted field, and are listed per template below.

---

## Template A: Standard order form

**Format:** one page, portrait. Delivered to the pipeline as **DOCX**.

### 1. Layout
Clean business form. "KABOOM" wordmark top left; "ORDER FORM" title centred; order form number and effective date in a small box top right. Below that, a two-column party block (Customer on the left, Provider on the right). Then a two-column label/value table for the commercial terms, a short renewal paragraph, a payment line, and a two-column signature block at the bottom. Sans-serif, 10.5 pt, generous spacing.

### 2. Section order
1. Header (wordmark, title, order form no., effective date)
2. Parties (Customer / Provider)
3. Products ordered (one line)
4. Commercial terms table
5. Renewal
6. Payment terms
7. Signatures

### 3. Example wording (DOC001)
> **Customer:** Northwind Logistics Group
> **Customer contact:** Marisol Okafor, VP of Operations, marisol.okafor@northwindlogistics.example
>
> | Term | Value |
> |---|---|
> | Subscription Start Date | January 1, 2026 |
> | Subscription Term | 36 months |
> | Currency | USD |
> | Total Contract Value | USD 120,000.00 |
> | Billing Frequency | Annually in advance |
>
> **Renewal.** This Order Form will automatically renew for successive twelve (12) month periods unless either party provides written notice of non-renewal at least sixty (60) days before the end of the then-current term.
>
> **Payment Terms.** Net 30. Invoices are payable within thirty (30) days of the invoice date.

### 4. Fields shown
Order form no., effective date, customer name, customer contact (name, title, email), provider name and address, product, start date, term (months), currency, total contract value, billing frequency, renewal clause, notice days, payment terms, signatory names, titles and dates.

### 5. Scenarios using Template A
| Doc | What is different |
|---|---|
| DOC001 | Clean. Exact name, all fields present. |
| DOC003 | Customer printed as "Kestral & Finch Foods". Signer email priya.raman@kfoods.example appears in the signature block. Everything else clean. |
| DOC005 | Customer "Quillfeather Analytics Ltd", contact imogen.castellanos@quillfeather.example. Payment Net 45. All commercial fields clean. |
| DOC008 | **Payment Terms row and paragraph removed entirely**, and the billing frequency row too (it would hint at payment timing). Renewal: "This Order Form expires at the end of the Subscription Term and does not renew automatically." |

**Distractors:** effective date (the signature date, which differs from the start date in DOC003 and DOC005).

---

## Template B: Table-heavy order form

**Format:** one to two pages, portrait. Delivered as a text **PDF**.

### 1. Layout
A grid-heavy quote-style form. A shaded header band holds the title "Kaboom Order Form" plus the quote and order form numbers. The party details are a 4-column grid (label | customer | label | provider). An **Order Summary** box at the top right shows start date, term, currency and total. The **pricing table** is the centrepiece, with two merged headers:

- **"Item"** spans two header rows (row merge).
- **"Annual Fees (CUR)"** spans the Year 1 / Year 2 / (Year 3) columns (column merge).
- The last column is **"Total"**.

Body rows are recurring and one-time line items, then a **Subtotal** row, a **Discount** row, a bold shaded **TOTAL** row, and a **footnote row** merged across all columns in small italic text. After the table comes a 2-row terms table (Renewal | Payment) and a signature grid.

### 2. Section order
1. Header band (title, quote no., order form no.)
2. Party grid
3. Order Summary box
4. Pricing table (line items, subtotal, discount, total, footnote)
5. Terms table (renewal, payment)
6. Signatures

### 3. Example wording (DOC011, the pricing table)
```
| Item                              | Annual Fees (USD)       | Total     |
|                                   | Year 1     | Year 2     |           |
|-----------------------------------|------------|------------|-----------|
| Platform subscription             | 25,000.00  | 25,000.00  | 50,000.00 |
| Implementation services (one-time)| 22,000.00  | -          | 22,000.00 |
| Subtotal                          | 47,000.00  | 25,000.00  | 72,000.00 |
| Launch discount*                  | -3,500.00  | -          | -3,500.00 |
| TOTAL                             | 43,500.00  | 25,000.00  | 68,500.00 |
| * Launch discount applies to the one-time implementation fee only. Fees exclusive of applicable taxes. |
```
> **Renewal:** Auto-renews for successive 12-month terms unless either party gives forty-five (45) days' written notice before term end.
> **Payment:** Net 60 from date of invoice.

### 4. Fields shown
Quote no., order form no., customer name, address and contact, provider, start date, term, currency, Order Summary total, line items per year, subtotal, discount, total, footnote, renewal and notice days, payment terms, signatures.

### 5. Scenarios using Template B
| Doc | Table content | What is different |
|---|---|---|
| DOC006 | Years 1–3, EUR, **European number format**. Platform Licence 30.000,00/yr; Premium Support 4.000,00/yr; Subtotal 102.000,00; Multi-year discount* −6.000,00 (Year 1 column only); TOTAL 96.000,00 (per-year totals 28.000,00 / 34.000,00 / 34.000,00). Footnote: "* Discount applied to Year 1 invoice only. All fees exclusive of VAT." | Buyer "Halvorsen Precision Manufacturing AS". Auto-renew, 90 days' notice, Net 30. |
| DOC009 | Years 1–2, USD. Annual subscription 38,000.00 / 38,000.00 → 76,000.00; Discount row "0.00"; TOTAL 76,000.00. Footnote: "Prices in USD, exclusive of applicable taxes." | **Order Summary box says USD 72,000.00**, which conflicts with the table total. Buyer "Pellmore Assurance Ltd." Auto-renew, 30 days' notice, Net 45. |
| DOC011 | As in the example above. | CRM opportunity says 75,000. The document itself is internally consistent. |

**Distractors:** quote number, per-year column totals, subtotal (never the contract value).

---

## Template C: Legal-heavy order form

**Format:** one to two pages, portrait. Delivered as a text **PDF**.

### 1. Layout
Reads like a lawyer drafted it. Serif font, 10 pt, justified text, numbered clauses with bold clause headings, narrow paragraph spacing, and a running footer "Kaboom Order Form – Confidential – Page X of 2". No tables at all: every commercial term sits inside a sentence. The signature blocks at the end are written as "IN WITNESS WHEREOF…".

### 2. Section order
1. Title "ORDER FORM" with the order form no.
2. Preamble (parties and the reference to the MSA)
3. Clause 1: Incorporation of the Master Subscription Agreement
4. Clause 2: Subscribed Services
5. Clause 3: Subscription Term
6. Clause 4: Fees
7. Clause 5: Invoicing and Payment
8. Clause 6: Renewal
9. Clause 7: Taxes
10. Clause 8: Limitation of Liability (reference only)
11. Clause 9: Order of Precedence
12. Signatures

### 3. Example wording (DOC002)
> This Order Form is entered into by and between **Kaboom Software, Inc.**, a Delaware corporation ("**Kaboom**"), and **Ember Coast Energy, L.L.C.** ("**Customer**"), and is governed by the Master Subscription Agreement between the parties dated March 2, 2026 (the "**Agreement**").
>
> **3. Subscription Term.** The subscription shall commence on April 15, 2026 and shall continue for a period of twenty-four (24) months (the "**Subscription Term**").
>
> **4. Fees.** In consideration of the Subscribed Services, Customer shall pay Kaboom an annual subscription fee of USD 44,000 for each year of the Subscription Term.
>
> **5. Invoicing and Payment.** Kaboom shall invoice Customer annually in advance. All undisputed amounts are due and payable within thirty (30) days of the date of the applicable invoice.
>
> **6. Renewal.** Upon expiry of the Subscription Term, this Order Form shall automatically renew for successive periods of twelve (12) months unless either party notifies the other in writing of its intention not to renew no later than thirty (30) days prior to the expiry of the then-current term.
>
> **8. Limitation of Liability.** Kaboom's aggregate liability under this Order Form shall not exceed the fees paid by Customer in the twelve (12) months preceding the event giving rise to the claim.

### 4. Fields shown
Parties (with legal suffixes), MSA date, start date, term in words and digits, fee wording (total or annual, per `value_type`), currency, invoicing and payment clause, renewal clause, notice days, signatures.

### 5. Scenarios using Template C
| Doc | What is different |
|---|---|
| DOC002 | Fee **stated only as an annual amount** (USD 44,000 per year). No total printed anywhere; the correct total of 88,000 must be computed. |
| DOC004 | Customer "Northwind Freight Logistics Ltd." with **no address, email or domain anywhere**. Signer "Gareth Pryce, Operations Director". Fees: "total fees of USD 60,000 for the Subscription Term". 12 months from July 15, 2026; auto-renew with 30 days' notice; Net 30. |
| DOC010 | Clause 6 replaced with the **self-contradicting clause**: "This Order Form may be renewed for successive twelve (12) month periods upon mutual written agreement of the parties. Unless either party provides reasonable prior notice of non-renewal, the subscription shall continue on the same terms." No notice days anywhere. USD 45,000 total, 12 months from February 1, 2026, Net 30. |

**Distractors:** the MSA date, the 12-month liability lookback (differs from the 24-month term in DOC002), and the 12-month renewal period (differs from the initial term).

---

## Template D: Scanned-looking order form

**Format:** first rendered as a crisp printed form, then converted into an **image-only PDF** with no text layer, so OCR is required.

### 1. Layout
An older pre-printed paper form. Every field is a labelled box with the label in small caps at the top-left of its box. Renewal and payment terms are **checkboxes** (☒ / ☐). There's a horizontal rule between sections and a rubber-stamp style "RECEIVED" mark in the top margin. The signature lines have typed names under them.

**Scan effects** (applied in this order):
1. Render at 150 dpi in greyscale.
2. Off-white paper tint.
3. Rotation of about +0.8°.
4. Gaussian noise and a slight blur.
5. A faint vertical streak.
6. JPEG quality around 55.
7. Wrap the image as a PDF page.

DOC012 uses different settings: rotation −0.5°, a different noise seed, and a crop offset of a few pixels.

### 2. Section order
1. Header (wordmark, "ORDER FORM", order form no., "RECEIVED" stamp)
2. Section A: Customer details (boxes)
3. Section B: Subscription (product, start date, term, end date)
4. Section C: Fees (currency, total contract value)
5. Section D: Renewal (checkboxes and notice period box)
6. Section E: Payment (checkboxes)
7. Section F: Authorised signatures

### 3. Example wording (DOC007)
```
SECTION A – CUSTOMER
[ CUSTOMER LEGAL NAME:  Calder Ridge Health Network            ]
[ CONTACT: Felicity Amadi   ] [ TITLE: Chief Information Officer ]

SECTION B – SUBSCRIPTION
[ START DATE (DD/MM/YYYY): 01/01/2025 ] [ TERM (MONTHS): 24 ]
[ END DATE: 31/12/2026 ]

SECTION C – FEES
[ CURRENCY: GBP ] [ TOTAL CONTRACT VALUE: 150,000.00 ]

SECTION D – RENEWAL
☒ Auto-renews for successive 12-month periods   ☐ Does not auto-renew
[ NOTICE OF NON-RENEWAL (DAYS BEFORE END): 60 ]

SECTION E – PAYMENT
☐ Net 15   ☒ Net 30   ☐ Net 45   ☐ Net 60
```
Stamp in the top margin: **RECEIVED 12 DEC 2024**.

### 4. Fields shown
Order form no., customer name, contact and title, start date (with the DD/MM/YYYY hint), term, end date, currency, total contract value, renewal checkbox, notice days, payment checkbox, signatures.

### 5. Scenarios using Template D
| Doc | What is different |
|---|---|
| DOC007 | Clean content, scan effects only. GBP, UK date format. Ends 2026-12-31, 30 days after the reference date. |
| DOC012 | **Same content and same order form number as DOC007**, re-scanned with different scan settings (rotation −0.5°, different noise, slight crop shift), so its file and hash differ from DOC007. Expected outcome: duplicate, no action. |

**Distractors:** the "RECEIVED" stamp date and the unticked checkbox options (OCR must read which box is ticked, not just which text is present).

---

## Scenario-to-template summary

| Template | Style | Documents |
|---|---|---|
| A | Standard (delivered as DOCX) | DOC001, DOC003, DOC005, DOC008 |
| B | Table-heavy (PDF) | DOC006, DOC009, DOC011 |
| C | Legal-heavy (PDF) | DOC002, DOC004, DOC010 |
| D | Scanned (image PDF) | DOC007, DOC012 |
