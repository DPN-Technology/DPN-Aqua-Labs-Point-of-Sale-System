# DPN Aqua Labs — Register & Overview POS Redesign

## Copilot execution brief

You are working in the DPN Aqua Labs Point of Sale System repository as a senior product designer, frontend engineer, POS usability specialist, and QA engineer.

Your assignment is to substantially improve exactly two existing application areas:

1. **Register** — make it faster, more compact, and suitable for real cashier use.
2. **Overview** — improve its visual hierarchy, polish, layout, and readability.

The rest of the application is already in a direction the owner likes. Keep this a tightly scoped improvement. Do not redesign unrelated tabs, replace working business logic, or make broad architectural changes without a demonstrated need.

**Do the implementation. Do not stop at a plan, audit, mockup, or recommendations.**

---

## 1. Inspect the current implementation first

Before editing, inspect the repository and understand:

- Frontend framework, application shell, routing, and navigation.
- Existing Register and Overview pages and their component trees.
- Shared styles, design tokens, themes, and component conventions.
- Product, category, inventory, cart, customer, sales, tax, discount, and transaction data flows.
- Checkout, payment, cancellation, hold/suspend, and receipt behavior where implemented.
- Existing desktop, tablet, and mobile behavior.
- Existing tests, scripts, build commands, and documented development workflow.

Use the existing architecture and patterns. Reuse and improve components where appropriate. Avoid duplicate components, duplicate CSS, new competing state stores, unnecessary dependencies, speculative backend changes, and schema changes.

Record any important constraints you discover and continue with the best safe implementation.

## 2. Register — primary priority

### Core outcome

Turn Register into a compact, efficient, professional point-of-sale workstation—not a vertically stacked administrative page.

The current problem is excessive scrolling: the important register content does not fit in the visible screen, and staff must scroll too much to browse products, manage the cart, see totals, or reach checkout.

The target is that, on common desktop screens, the cashier can see and operate the core transaction workspace without page-level scrolling.

**Primary benchmark: 1366 × 768.** Also test 1920 × 1080, 1600 × 900, 1440 × 900, and 1280 × 720.

Do not solve this by blindly applying `overflow: hidden`. Fix the actual layout and allocate scrolling to the correct internal regions.

### Recommended workspace

Inspect the existing register first, then arrange its current capabilities into a coherent, compact layout. On wider displays, a product browsing area with a dedicated cart/transaction panel on the right is preferred where it fits the existing application.

**Compact register header**
- Keep the header short and useful.
- Make product search prominent and easy to focus.
- Preserve existing barcode scanner support and integrations.
- Retain supported customer lookup, cashier/register context, and transaction status.
- Avoid oversized headings, decorative banners, and wasted vertical space.

**Product browsing**
- Make searching, filtering, category selection, and adding products fast.
- Use compact product cards and a responsive grid that makes good use of available space.
- Show the supported product information: name, price, image when available, stock status, and variants when applicable.
- Provide clear feedback for unavailable or out-of-stock items.
- Use dynamic categories and existing inventory data rather than hardcoded catalog content.
- Aquarium-oriented categories may include freshwater fish, aquatic plants, aquariums, filtration, heating, lighting, food, water treatments, substrate, and accessories, but only use categories that are supported by current data/configuration.
- Keep long result lists in an internally scrollable catalog region.

**Cart and transaction panel**
- Keep the cart visible and accessible throughout the transaction.
- Preserve the existing add, remove, quantity-editing, duplicate-item, variant, and other supported cart behaviors.
- Show line items, quantities, unit prices, line totals, discounts, and applicable tax information as supported.
- Allow the cart item list to scroll internally when long.
- Keep totals and primary actions anchored and visible; a long cart must never push checkout below the viewport.
- Display a clear empty-cart state.

**Totals**
- Make the grand total immediately identifiable.
- Clearly organize subtotal, discounts, applicable tax, additional charges, and grand total where supported.
- Continue using the application's real calculation/state paths.
- Do not change tax rules, discount behavior, rounding, or pricing calculations as part of a visual redesign.

**Checkout and actions**
- Make the primary checkout action prominent, accessible, and consistently available.
- Preserve only actions that are actually implemented, such as checkout, payment selection, hold/suspend, customer selection, clear cart, or cancel transaction.
- Keep actions visible in a compact cart footer or equivalent layout.
- Confirm destructive actions such as clearing or cancelling a transaction.
- Preserve real validation, payment flow, transaction persistence, and receipt behavior. Do not create fake payment processing or nonfunctional controls.

**Interaction quality**
- Review search autofocus and focus handling.
- Support sensible keyboard navigation and Enter/Escape behavior where appropriate.
- Keep touch targets usable on touch-enabled register hardware.
- Handle loading, errors, empty results, empty cart, and unavailable inventory clearly.
- Avoid duplicate product additions or state inconsistencies.
- Preserve scanner workflow and ensure it does not conflict with keyboard input.

### Register visual direction

Preserve the existing DPN Aqua Labs identity: premium dark surfaces, existing purple accents, strong readable contrast, refined typography, clear dividers, consistent spacing, and subtle interaction states.

The Register should feel like commercial retail software. Avoid generic dashboard styling, oversized cards, decorative glow overload, excessive gradients, excessive animation, inconsistent radius/spacing, and unnecessary nested containers.

### Register responsive behavior

At all required desktop widths:
- The main Register workspace should fit the available viewport height after accounting for the application shell/header.
- Product browsing and cart item lists may scroll internally.
- Transaction totals and checkout actions remain visible.
- No clipped buttons, overlapping content, or accidental horizontal overflow.
- Do not hide content to fake a fit.

At tablet and mobile sizes, provide an intentional responsive layout. Reflow or switch panels as appropriate while retaining access to products, cart, totals, and checkout. Do not merely shrink desktop elements until they become unusable.

## 3. Overview — visual and information-design improvement

The current Overview is useful, but its presentation does not feel sufficiently polished. Improve the visual hierarchy, alignment, consistency, and information density without removing useful existing capabilities.

### Dashboard structure

Review existing Overview information and organize it into clear, purposeful sections. A possible hierarchy:

1. Compact page heading and relevant date/range context.
2. Primary KPI summary.
3. Primary sales/performance visualization.
4. Secondary performance or inventory section.
5. Recent activity and relevant operational alerts.

Adapt this to the real data and existing product capabilities. Do not add redundant widgets simply to fill empty space.

### KPI cards

Improve existing summary cards for metrics that genuinely exist, such as:
- Today's revenue.
- Sales/transaction count.
- Average transaction value.
- Inventory value.
- Low-stock products.
- Active customers.
- Outstanding operational tasks.

Use consistent card geometry, clear labels, readable primary values, appropriate supporting context, responsive sizing, and correct currency/quantity formatting.

Only display supported metrics. Do not fabricate figures, comparisons, percentages, trends, or historical data.

### Charts and data presentation

Inspect current charts and improve them where useful. Existing data may support:
- Revenue or sales over time.
- Transaction activity.
- Product performance.
- Inventory distribution.
- Top-selling items.

Charts must be useful, readable, responsive, and based on actual data. Improve labels, legends, tooltips, axes, spacing, and empty/loading/error states as appropriate. Avoid decorative charts that communicate no useful information.

### Recent activity and alerts

Where supported, make recent transactions, customer activity, inventory warnings, low-stock notifications, and operational alerts easier to scan. Use meaningful empty states rather than placeholder activity.

### Overview visual quality

Preserve the DPN Aqua Labs visual identity and improve polish through:
- Stronger visual hierarchy.
- Consistent spacing and alignment.
- Better use of horizontal space.
- More consistent KPI and chart sizing.
- Balanced information density.
- Readable labels and values.
- Subtle borders/surfaces and appropriate purple accents.
- Responsive layouts without awkward whitespace.

The result should look like a premium business management dashboard, not an assortment of unrelated cards.

## 4. Preserve scope and behavior

Limit changes to:
- Register.
- Overview.
- Shared components/styles that directly affect these two areas.

Do not unnecessarily redesign or modify other navigation tabs, customer management, inventory management, supplier functions, settings, permissions, backend services, database schemas, or integrations.

Do not remove existing functionality to make the layout simpler. Find a better presentation for it. Do not replace real data with mock data. Do not leave placeholder controls or TODOs for core functionality.

If a shared component must change, test its existing consumers for regressions.

## 5. Quality, accessibility, and maintainability

Review affected code for duplicated UI/styling, unused code, unnecessary state/effects, brittle hardcoded dimensions, overcomplicated rendering, performance issues, inconsistent design tokens, missing accessible names, poor contrast, keyboard traps, and inadequate focus indicators.

Refactor only when it provides a clear benefit and remains within scope.

Use semantic controls, appropriate labels, visible focus states, keyboard accessibility, sensible touch target sizes, and accessible status/error feedback.

Do not add dependencies unless necessary and justified. Keep components maintainable and follow the repository's conventions.

## 6. Required verification

Run the project's applicable lint, formatting, type-check, unit, integration, and production build commands. Inspect existing scripts and documentation rather than guessing command names.

Test real application workflows, not just component rendering.

### Register workflow checks
1. Open Register and verify initial layout.
2. Search for an existing product.
3. Browse categories and search results.
4. Add one item and multiple different items.
5. Add the same item more than once.
6. Edit quantities and remove items.
7. Test variants/options if supported.
8. Test discounts if supported.
9. Verify subtotal, tax, rounding, and total.
10. Select a customer if supported.
11. Complete the available checkout/payment test path safely.
12. Verify transaction persistence and reporting.
13. Test hold/resume or cancellation if supported.
14. Test empty cart and empty/no-result search.
15. Test a very long product list and a long cart.
16. Test loading, API failure, unavailable stock, and validation states.
17. Verify scanner behavior if scanner support exists.

### Overview workflow checks
1. Load Overview with normal data.
2. Verify key metrics against their actual data sources.
3. Verify charts, labels, tooltips, and date/range context.
4. Test empty and sparse datasets.
5. Test delayed responses and failure states.
6. Verify recent activity and alerts are real.
7. Test responsive layouts.
8. Confirm no adjacent/shared application areas were unintentionally broken.

### Viewport verification

At minimum inspect:
- 1920 × 1080
- 1600 × 900
- 1440 × 900
- 1366 × 768
- 1280 × 720
- Tablet dimensions supported by the app
- Mobile dimensions supported by the app

For Register, specifically verify at 1366 × 768 that the product workspace, cart, total, and checkout action are all accessible without scrolling the entire page. Internal scrolling for product results/cart contents is acceptable and expected.

Use browser automation, screenshots, or available application testing tools when supported. Inspect the actual rendered UI. Do not claim visual testing occurred unless it actually did.

Do not use `overflow: hidden` as a substitute for correcting layout. Do not claim a test passed unless it was executed and passed.

If a check cannot be run due to missing infrastructure or credentials, document the exact limitation and run the strongest available alternative.

## 7. Definition of done

This assignment is complete only when:
- Register has a substantial usability improvement.
- Register is compact and fits common desktop viewports without unnecessary page-level scrolling.
- Product browsing, cart, totals, and checkout remain accessible.
- Long product lists and carts scroll only in their intended regions.
- Existing transaction, payment, pricing, tax, discount, and scanner behavior is preserved.
- Overview is visibly more polished, cohesive, organized, and readable.
- All dashboard metrics and visualizations remain grounded in real application data.
- Responsive behavior is verified at the required sizes.
- Applicable tests, lint/type checks, and build checks have been run and results documented.
- No unrelated application areas are damaged.
- Code is maintainable and relevant documentation is updated.

If the initial result does not satisfy the 1366 × 768 Register benchmark or the Overview visual-quality goal, continue refining it rather than stopping at a superficial rearrangement.

## 8. Final report

When implementation and verification are complete, report:
1. Register improvements implemented.
2. Overview improvements implemented.
3. Specific scrolling/layout improvements and the 1366 × 768 result.
4. Viewports actually tested.
5. Functional workflows tested.
6. Exact test, lint, type-check, and build commands/results.
7. Files/components changed.
8. Screenshots or visual evidence, if available.
9. Any remaining limitations or blocked checks.

Do not merge this pull request. Keep changes focused on this task and wait for review.

---

## Non-negotiable instruction

**Implement the work in this repository. Do not merely explain what should be done.**

The target is a Register that feels like a modern commercial POS station and an Overview that feels like a premium business dashboard, while the rest of DPN Aqua Labs remains intact.
