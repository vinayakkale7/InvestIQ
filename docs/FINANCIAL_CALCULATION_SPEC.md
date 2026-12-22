# InvestIQ Financial Calculation Specification

**Status:** Proposed calculation contract for review. This document specifies calculations only; it does not change the frontend or implement an API. All example amounts are Indian rupees (INR).

## Confirmed product decisions

1. Dated transactions are authoritative for **historical** income and expenses. Profile salary and additional monthly income are estimates for **future** cash-flow planning. The annual bonus is excluded from recurring future income unless a separate dated bonus assumption is supplied.
2. Users classify expense categories as essential or non-essential. A user-entered essential monthly expense override replaces the category-derived amount for the selected planning period; it is never added to it. Return the selected source and the derived amount alongside an override.
3. Emergency earmarks may be placed only on user-selected eligible assets: bank savings, savings accounts, and liquid funds. A generic mutual fund is eligible only when explicitly identified as a liquid fund.
4. Goal and emergency savings are asset-linked earmarks. Their values are included in net worth through the parent asset exactly once.
5. Calculate loan EMI from principal, rate, and remaining tenure. Compare it with an entered EMI and show the signed discrepancy; the calculated schedule remains the baseline.
6. A year-only goal has a target date of 31 December of that year.
7. Projection scenarios require separately configured growth rates for each asset category present. No rate is inferred or supplied as an investment default.

## Shared conventions

- Use Python `Decimal` for every monetary input, intermediate value, rate, and result. Parse money from decimal strings, never binary floats. Store money to two decimal places and round displayed INR with `ROUND_HALF_UP`, except required contributions, which round **up** to the next paisa so the target is met. Keep full precision until an output or scheduled payment must be rounded.
- Set an explicit high-precision Decimal context (at least 34 significant digits) for compound formulas. Reject NaN, infinity, excess decimal places, and values outside configured magnitude/rate limits at input. Quantize imported INR amounts to paisa only after validating precision; never round an invalid input into validity. Return rates/ratios separately from INR amounts.
- Rates are supplied as percentages, converted to decimal fractions before calculation: `rate = percent / 100`. Explicitly distinguish a nominal annual lending rate from an assumed annual investment return and an annual inflation rate. The base convention below uses `annual_rate / 12` for monthly loan and investment periods. If a source supplies an *effective* annual rate, convert it using `(1 + annual_rate)^(1/12) - 1` instead and label the method.
- A calculation request has an `as_of_date` in the Asia/Kolkata calendar. Dates use ISO `YYYY-MM-DD`; monthly reporting uses calendar months. Money is non-negative on stored asset, liability, and transaction records. Negative **results** such as net worth or savings are valid.
- Keep a single asset ledger. An earmark is `{asset_id, purpose: emergency|goal, goal_id: optional, amount_inr}`; the asset remains the sole owner of its market value. A goal earmark requires a valid goal ID; an emergency earmark has no goal ID. One asset may have several earmarks, but their sum must not exceed its current value, and an earmark cannot belong to two purposes. Derive `Goal.saved` and emergency savings as sums of their earmarks. On asset value reduction or deletion, reject a change that would strand earmarks until they are reduced or reassigned. Existing browser savings without asset links are **unreconciled off-ledger amounts**: show them separately, exclude them from net worth/allocation, and do not automatically add or match them to an asset. Reconciliation requires explicit user selection of an existing asset and a capacity check; it changes earmarks, not asset value.
- A calculation result should include `as_of_date`, input basis, assumptions, units, and any `insufficient_data` flags. Never silently substitute a sample fixture for a missing real input. Historical values require dated records; current values cannot be backfilled as history.
- Examples below use exact stated inputs. Monetary outputs are shown to two decimal places; percentages are shown to two decimal places where useful. These are test vectors, not forecasts or investment advice.

## 1. Net worth calculation

**Inputs:** Current asset values and IDs; outstanding principal for each active loan; valuation `as_of_date`. Optional asset and loan categories for breakdowns. Existing frontend fields: `Item.value`, `Loan.outstanding`.

**Formulas:**

```text
total_assets = Σ current_asset_value
total_liabilities = Σ outstanding_principal
net_worth = total_assets − total_liabilities
```

**Outputs:** Total assets, total liabilities, net worth, category subtotals, and the valuation date.

**Assumptions:** Assets use user-entered current market values; liabilities use remaining principal, not original loan amount or future interest. Earmarked goal/emergency funds already present in the asset ledger are not added again. This is a point-in-time snapshot, not historical growth.

**Validation and edge cases:** Empty lists yield zero. Reject negative asset values or outstanding principal and duplicate IDs in one ledger. Net worth may be negative. A stale valuation date may be flagged but does not change the formula. A jointly owned asset requires the user's ownership share before inclusion.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Assets ₹12,085,000; outstanding loans ₹4,150,000, matching the initial demo totals. | Assets ₹12,085,000.00; liabilities ₹4,150,000.00; net worth **₹7,935,000.00**. |
| 2 | Asset ₹100,000; loan outstanding ₹150,000. | Net worth **−₹50,000.00**. |

## 2. Financial health analysis

**Inputs:** Monthly income and expenses from dated transactions in a chosen historical reporting period; calculated contractual monthly EMI; essential monthly expenses; earmarked emergency savings; current assets and liabilities. Profile salary and additional income are used only for an explicitly labelled future estimate. Existing frontend sources are transactions, loans, emergency settings, and assets.

**Formulas and outputs:** Return explainable indicators, their denominators, and data coverage. Do **not** calculate an arbitrary composite score.

```text
monthly_surplus = income − expenses
savings_rate = monthly_surplus / income                    when income > 0
debt_service_ratio = contractual_monthly_EMI / income     when income > 0
emergency_months = emergency_savings / essential_expenses when essential_expenses > 0
liability_to_asset_ratio = liabilities / assets           when assets > 0
```

Also return net worth and simple observations such as `negative_cash_flow`, `EMI_exceeds_income`, or `emergency_coverage_below_selected_target`, each tied to its formula. Thresholds for any displayed bands must be documented and configurable; do not imply a universal medical-style or credit-style score.

**Assumptions:** Expenses include EMI transactions if the user records them. The EMI indicator uses loan obligations once; do not add EMI to expenses again when computing surplus. If recorded EMI transactions are absent, report that cash-flow expenses may be incomplete; keep the debt ratio based on contractual EMI. Use one specified month or an explicitly labelled average of complete months. Essential expenses include unavoidable living costs and contractual debt payments.

**Validation and edge cases:** At zero income, savings and debt ratios are `null`, not zero or infinity; surplus is still calculated. At zero essential expenses, emergency months is `null`. At zero assets, liability-to-asset ratio is `null`. Missing or partial-month data produces `insufficient_data`, not a favorable status. Negative surplus remains negative. Suppress an indicator if its numerator is unavailable; zero is a valid value only when the source is known complete. The previous frontend `82/100` fixture has no counterpart in this contract.

| Example | Inputs | Expected indicators |
| --- | --- | --- |
| 1 | Income ₹100,000; expenses ₹60,000 including EMI ₹20,000; essential expenses ₹30,000; emergency savings ₹180,000; assets ₹500,000; liabilities ₹100,000. | Surplus ₹40,000.00; savings rate **40%**; debt service **20%**; emergency coverage **6 months**; liability/assets **20%**; net worth ₹400,000.00. |
| 2 | Income ₹50,000; expenses ₹55,000 including EMI ₹25,000; essential expenses ₹30,000; emergency savings ₹15,000; assets ₹100,000; liabilities ₹150,000. | Surplus **−₹5,000.00**; savings rate **−10%**; debt service **50%**; emergency coverage **0.5 month**; liability/assets **150%**; net worth −₹50,000.00. Report the negative cash flow and low coverage facts without inventing a score. |

## 3. Income and expense analysis

**Inputs:** Dated transactions with ID, kind (`Income` or `Expense`), category, positive amount, and report period. An expense in the EMI category may optionally reference a loan ID for reconciliation. Profile salary and additional monthly income are inputs to a separate future-estimate calculation, never historical transaction totals. Annual bonus requires an explicit dated assumption before inclusion in a future period.

**Formulas:**

```text
income_month = Σ Income transactions dated in month
expense_month = Σ Expense transactions dated in month
net_cash_flow = income_month − expense_month
savings_rate = net_cash_flow / income_month       if income_month > 0
category_share = category_expense / expense_month if expense_month > 0
```

**Outputs:** Monthly income, expenses, surplus/deficit, savings rate, income and expense totals by category, category shares, and a dated monthly series for charts.

**Future estimate:** `estimated_recurring_monthly_income = profile.salary + profile.additional`. Label this as an estimate; do not combine it with dated income transactions for the same month. Estimate future surplus only when a separately identified future expense assumption is supplied. The profile bonus is not divided by 12 or silently treated as recurring income.

**Assumptions:** Transaction date controls month assignment. Cash-flow totals sum **transactions only**. A recorded EMI transaction is already an expense; never add `Loan.emi` or a generated amortization payment to transaction expenses. The loan register supplies contractual obligations for debt-service analysis and may be compared with linked EMI transactions, but a mismatch is a data-quality warning, not a second expense. Annual bonuses appear only in the month recorded, or in a separately labelled normalized estimate if that option is later specified. Reports may include partial months but must label them.

**Validation and edge cases:** Reject negative or zero transaction amounts, invalid dates, unknown kinds, and duplicate transaction IDs. An empty month returns zero recorded totals with `savings_rate: null` and a completeness indicator; it does not prove income or spending was truly zero. Zero income with expenses returns a negative cash flow and a null savings rate. Do not silently create a transaction from a loan EMI. Reject duplicate linkage of one transaction to multiple loans. Refunds and transfers need explicit transaction kinds or handling rules before inclusion; do not treat a transfer between owned assets as income. Expense category shares use only positive expense totals.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | In one month, income ₹80,000 + ₹20,000; expenses ₹25,000 household + ₹15,000 EMI. | Income ₹100,000.00; expenses ₹40,000.00; surplus **₹60,000.00**; savings rate **60%**; household share 62.5%, EMI share 37.5%. |
| 2 | In one month, income ₹50,000; expenses ₹30,000 essentials + ₹25,000 other. | Expenses ₹55,000.00; deficit **−₹5,000.00**; savings rate **−10%**. |

## 4. Emergency fund planning

**Inputs:** Chosen coverage months; category-level essential/non-essential selections; historical expense transactions for a specified month or documented averaging period; optional user-entered essential monthly expense override; earmarked emergency savings from selected eligible asset records; optional number of months to close the gap. Existing frontend stores coverage and savings; its essential-expense number is currently a fixture and must become a derived or overridden input.

**Formulas:**

```text
derived_essential_expenses = Σ expense transactions in user-selected essential categories
essential_monthly_expenses = manual_override if supplied, else derived_essential_expenses
target = essential_monthly_expenses × coverage_months
gap = max(target − emergency_savings, 0)
funded_percent = min(emergency_savings / target × 100, 100) if target > 0
monthly_contribution = ceil_to_paisa(gap / months_to_close) if months_to_close > 0
```

**Outputs:** Target, savings, gap, funded percentage, actual months of coverage, and an optional required monthly contribution. Preserve excess savings as a separate surplus value rather than a percentage above 100%.

**Assumptions:** Users choose which expense categories are essential; rent, food, utilities, healthcare, and EMI may be suggested for classification but are not silently selected. A manual override is a **replacement**, not an increment. Return `essential_expense_source` (`categories` or `manual_override`), the reporting period, and both the derived and effective amounts. If an EMI is absent from recorded transactions, identify the missing obligation rather than silently insert it into cash-flow totals. Emergency savings are earmarked only within user-selected Bank Savings/savings-account assets or assets explicitly classified as Liquid Fund; they are counted in net worth only through their parent asset. Unreconciled off-ledger savings may be shown as provisional coverage but must be labelled and excluded from net worth. The simple contribution calculation assumes no investment return or inflation over the funding period; a return-aware variant needs separate assumptions.

**Validation and edge cases:** Coverage and months-to-close must be positive integers; savings and expenses must be non-negative. An override must be a valid INR amount and belongs to a specified reporting period; removing it restores the category-derived amount. If no categories have been classified and no override exists, essential expenses are missing, not zero. If essential expenses are zero or missing, target, gap, funded percent, and contribution are `null` with `insufficient_data`; a zero target must not be presented as fully funded. If savings exceed a known target, gap and required contribution are zero. Do not count the same cash toward a goal and the emergency fund. Reject an emergency earmark on a non-eligible asset; a generic `Mutual Funds` category is insufficient evidence of a liquid fund.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Essential expenses ₹30,000/month; 6-month target; earmarked savings ₹60,000; close gap in 12 months. | Target **₹180,000.00**; gap **₹120,000.00**; funded 33.33%; actual coverage 2 months; contribution **₹10,000.00/month**. |
| 2 | Essential expenses ₹25,000/month; 3-month target; savings ₹90,000. | Target ₹75,000.00; gap **₹0.00**; funded 100%; coverage 3.6 months; surplus over target ₹15,000.00. |

## 5. Loan EMI and interest calculation

**Inputs:** Outstanding principal `P`, nominal annual interest rate `a`, remaining tenure `n` in months, payment frequency (monthly for the current UI), and as-of date. Existing loans also contain original principal and an entered EMI; return a comparison with calculated EMI rather than silently replacing it.

**Formulas:** For monthly rate `r = a / 12` as a decimal fraction:

```text
EMI = P × r × (1+r)^n / ((1+r)^n − 1)   if r > 0
EMI = P / n                              if r = 0
interest_month = opening_balance × r
principal_month = payment − interest_month
closing_balance = opening_balance − principal_month
total_remaining_interest = Σ interest_month
```

**Schedule rounding rule:** Calculate the formula EMI at full Decimal precision, then round the regular payment once to paisa with `ROUND_HALF_UP`. For each month, round `opening_balance × r` to paisa with `ROUND_HALF_UP`. For months before the last, `payment = min(regular_EMI, opening_balance + rounded_interest)`; reject negative amortization when `payment <= rounded_interest` and principal remains. On month `n`, set `payment = opening_balance + rounded_interest`, which clears the balance exactly even if it differs from the regular EMI by a few paisa. Set `principal = payment − rounded_interest`, `closing_balance = opening_balance − principal`, and require `closing_balance = 0.00` after the final row. Sum the **rounded row values** for total interest and total payments, and verify `sum(principal) = P` and `sum(payments) = P + sum(interest)`. The headline `n × unrounded_EMI − P` is only an unrounded estimate.

**Outputs:** Calculated EMI, entered EMI and difference if available, total remaining payments and interest, payoff date, and monthly amortization rows. Original minus outstanding may be shown as a *change in principal*, not assumed to be cumulative cash payments.

**EMI comparison:** `emi_difference = entered_EMI − calculated_regular_EMI`, both quantized to paisa. Return both amounts and the signed difference. If the difference is nonzero, show a discrepancy and direct the user to check the lender's terms; zero difference means only that the displayed monthly amounts agree, not that a lender's schedule is identical. An entered EMI does not alter the calculated amortization schedule.

**Assumptions:** Standard reducing-balance loan with fixed monthly rate, end-of-month payments, no fees, prepayment, rate changes, or arrears. Indian lenders may use different day-count or reset methods; the result must be labelled as an estimate when loan terms differ.

**Validation and edge cases:** Reject negative principal/rate, non-integer months, and `n <= 0` for a nonzero balance. Zero balance yields EMI and interest zero and an empty schedule regardless of tenure. A zero rate uses simple division with the same final-payment adjustment. If rounding the regular EMI to paisa would not reduce principal in any non-final month, reject the requested schedule as non-amortizing; do not produce an increasing balance. Flag an entered EMI that does not cover monthly interest and display **every** nonzero entered-versus-calculated difference. An entered EMI does not change the computed schedule. Outstanding cannot exceed original principal for a standard loan record unless a separate capitalization rule is adopted. Due dates use calendar month ends following `as_of_date`; disclose that actual lender due dates and day-count interest may differ.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Outstanding ₹100,000; annual rate 12%; 12 months. | Monthly rate 1%; unrounded EMI ₹8,884.878867…; regular EMI **₹8,884.88**. Month 1 interest ₹1,000.00, closing balance ₹92,115.12. Final payment **₹8,884.85** (interest ₹87.97); schedule interest **₹6,618.53**, payments **₹106,618.53**, closing balance ₹0.00. The separate unrounded interest estimate rounds to ₹6,618.55. |
| 2 | Outstanding ₹120,000; annual rate 0%; 12 months. | EMI **₹10,000.00**; total interest **₹0.00**; total payments ₹120,000.00. |

## 6. Goal-based financial planning

**Inputs:** Goal ID, present-day target cost `C`, amount already earmarked `S`, target date, annual inflation rate `i`, assumed annual investment return `R`, and contribution frequency. The existing `year` field maps to **31 December of that year** until an exact date is collected; show that assumption. Goal savings must refer to earmarked assets or be marked off-ledger.

**Date and payment convention:** Use an explicit `as_of_date` and `target_date`, both local calendar dates. Do not count a payment on `as_of_date`. Schedule one contribution at each calendar month end strictly after `as_of_date` and on or before `target_date`; `m` is the number of those dates. A legacy goal with only `year` has an effective target date of 31 December in that year. Inflation uses `t = actual_calendar_days(as_of_date, target_date) / 365` (ACT/365 Fixed), evaluated with Decimal precision. For example, 2026-12-31 to 2027-12-31 gives `t = 1` and 12 payment dates. Investment growth below counts full scheduled month-end periods; it does not accrue a partial-month return between the last month end and a later-in-month target date. Return the effective target date, `m`, and `t` so the convention is visible. Both goal and general wealth projections use month-end contributions.

**Formulas:** Let `m` be the count above, `t` the ACT/365 year fraction, and `q = R / 12` for monthly investment growth.

```text
future_target = C × (1+i)^t
future_value_of_saved = S × (1+q)^m
funding_gap_at_target = max(future_target − future_value_of_saved, 0)
required_monthly = ceil_to_paisa(funding_gap_at_target × q / ((1+q)^m − 1)) if q ≠ 0 and m > 0
required_monthly = ceil_to_paisa(funding_gap_at_target / m) if q = 0
today_gap = max(C − S, 0)       // informational; not the future funding gap
```

**Outputs:** Future nominal target, present savings, projected value of present savings, future funding gap, required monthly contribution, months remaining, and explicit return/inflation assumptions. A feasibility indicator may compare required contribution with an explicitly chosen available monthly surplus; it must show both numbers.

**Assumptions:** `C` is a cost in today's rupees; inflation raises it to the target date. Contributions occur at month end; saved amount and contributions grow for `m` full monthly periods at the chosen rate. For a negative assumed return, `q > −1` is required and the same annuity formula applies. The contribution is rounded up; resulting final value may exceed target by at most the accumulated effect of a paisa per payment. Do not use the stored manual `snapshot` or `status` as calculated progress. Separate “saved/target today” from “on track for future target.”

**Validation and edge cases:** Reject negative target/savings, investment return `<= −100%`, inflation `<= −100%`, invalid dates, and missing target date. A target date before `as_of_date` is overdue; report the current gap and no monthly contribution. If `m = 0`, report an immediate funding gap and do not divide by zero. If projected saved funds already meet the future target, required contribution is zero. A past-due goal cannot be labelled “on track” by the calculation. Earmarks cannot exceed available assets, and the same asset value cannot be reserved twice.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | As of 2026-12-31, target 2027-12-31; today-cost target ₹120,000; saved ₹24,000; inflation 0%; return 0%. | 12 month-end payments; future target ₹120,000.00; future gap ₹96,000.00; required **₹8,000.00/month**. |
| 2 | As of 2026-12-31, target 2027-12-31; today-cost target ₹100,000; saved ₹10,000; inflation 12%; return 0%. | ACT/365 `t = 1`; 12 month-end payments; future target **₹112,000.00**; future gap ₹102,000.00; required **₹8,500.00/month**. |

## 7. Asset allocation analysis

**Inputs:** Current asset ID, value, and canonical category; as-of date. Existing categories include stocks, mutual funds, ETFs, gold, bank savings, fixed deposits, property, land, vehicles, and other assets.

**Formulas:**

```text
category_value = Σ values of assets in category
category_share = category_value / total_assets × 100 if total_assets > 0
financial_share = financial_assets / total_assets × 100 if total_assets > 0
physical_share = physical_assets / total_assets × 100 if total_assets > 0
```

**Outputs:** Rupee value and percent per category, financial/physical totals and shares, and an optional concentration observation. Specify whether an “investment allocation” view excludes bank savings and property; its denominator must then be the included investment total, not all assets.

**Assumptions:** Each asset has one canonical category. `Other Physical Assets` is a legacy alias for `Other Assets`. Bank savings and fixed deposits are financial assets, but need an explicit decision on whether they count as “investments.” Earmarks are labels on assets, not additional allocation entries.

**Validation and edge cases:** Reject negative values and duplicate asset IDs. Zero-value assets may appear in the register but contribute zero to allocation. If total assets is zero, shares are `null` and charts show an empty state. Round category percentages for display only; rounded shares may total 99.99% or 100.01%.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Stocks ₹80,000; gold ₹20,000. | Total ₹100,000.00; stocks **80%**; gold **20%**. |
| 2 | Bank savings ₹50,000, of which ₹30,000 is earmarked for a goal; property ₹150,000. | Total assets **₹200,000.00**; financial 25%; physical 75%. The earmark adds **₹0** to assets or allocation. |

## 8. Inflation adjustment

**Inputs:** Amount `A`, annual inflation rate `i`, horizon `t` in years, and requested direction (`future_nominal_cost` or `today_purchasing_power`).

**Formulas:**

```text
future_nominal_cost = A × (1+i)^t
today_purchasing_power_of_future_amount = A / (1+i)^t
```

**Outputs:** Original amount, adjusted amount, rate, years, and a label stating the direction. These operations are inverses only when the same rate and horizon are used.

**Assumptions:** Constant annual inflation, annual compounding, INR in both periods. Inflation does not create an investment return; it changes the purchasing-power comparison. For fractional years, define the date-count convention in the request and response.

**Validation and edge cases:** Reject negative time and inflation `<= −100%`; zero time or zero inflation returns the original amount. An unknown direction is invalid. Do not label a future nominal amount as “today's value.”

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Cost today ₹100,000; 6% inflation; 2 years. | Future nominal cost **₹112,360.00**. |
| 2 | Future amount ₹120,000; 5% inflation; 1 year. | Purchasing power in today's INR **₹114,285.71**. |

## 9. Future wealth projection

**Inputs:** Opening asset balances by category, opening loan balances, monthly contribution and its category allocation, horizon in months, category-specific nominal annual growth assumptions, annual inflation, and debt repayment assumptions. The current UI supplies preset horizon, return scenario, contribution, and inflation; its opening values and outcomes are fixtures.

**Configurable growth assumptions:** Supply these as independent annual nominal percentage inputs per scenario. The table defines mappings, not default forecasts.

| Assumption key | Existing asset categories | Baseline treatment |
| --- | --- | --- |
| `equity_growth_pct` | Stocks, ETFs classified as equity | Monthly growth at `rate / 12`. |
| `mutual_fund_growth_pct` | Mutual Funds | Monthly growth at its own rate; fund subtype may later refine it. |
| `gold_growth_pct` | Gold | Monthly growth at its own rate. |
| `cash_growth_pct` | Bank Savings and other explicitly liquid cash | Monthly growth at its own rate; zero is valid. |
| `fixed_deposit_growth_pct` | Fixed Deposits | Monthly model rate unless an actual deposit maturity/compounding schedule is supplied. |
| `property_growth_pct` | Residential Flat, House, Plot / Land, Commercial Property | Monthly model appreciation at its own rate; no rental income is assumed. |

Do not copy one category rate into another. Vehicles and `Other Assets` also require their own explicit configured rate when present, including an explicit **0%** if the user wants a constant nominal value. No missing rate is treated as zero. Category mapping, rate, compounding convention, and assumption source must be returned with every scenario. For the baseline monthly model use `q_category = annual_nominal_rate_category / 12`, including property and cash, solely as a transparent modelling convention. If an FD's actual maturity or compounding schedule is known, calculate it separately and disclose that basis. Allocate each monthly contribution to one or more categories with shares summing to 100%; do not apply the whole contribution to each category. The `Conservative`/`Moderate`/`Aggressive` frontend labels can select sets of category rates, but cannot replace them with a single undisclosed portfolio return.

For a simple investment account, let `B` be the opening value, `c` the monthly contribution, `q = R/12` the monthly growth rate, and `n` the number of scheduled month ends through the projection date. Let `i` be annual inflation as a decimal fraction.

```text
future_investment_value = B × (1+q)^n + c × ((1+q)^n − 1) / q  if q ≠ 0
future_investment_value = B + c × n                           if q = 0
total_contributions = c × n
investment_gain = future_investment_value − B − total_contributions
projected_net_worth = projected_total_assets − projected_loan_balances
t = actual_elapsed_calendar_days(as_of_date, projection_date) / 365
real_net_worth_in_today_INR = projected_net_worth / (1+i)^t
```

Apply the investment formula separately to each asset category using its opening balance, allocated contribution, and own rate; sum the category results once. Compute each month's loan balance from the amortization schedule in module 5. Earmarks are included through their parent assets, never as extra projected assets.

### Projection dates and real-value adjustment

Month zero is `as_of_date` in the Asia/Kolkata calendar. Each subsequent month is a calendar month end strictly after that date. A mid-month start uses the current month's end as month one. A start on a month end uses the following month's end as month one. Chart points include the opening date, the selected month-end intervals, and the final projection date, even when the final month falls between intervals. Contributions occur at each scheduled month end.

Use ACT/365 Fixed at each chart point. Count the calendar days after `as_of_date` through the point's `projection_date` and divide by 365. Count 29 February when it occurs in that span. The denominator stays 365, so a 365-day span gives `t = 1` and a 366-day span gives `t = 366 / 365`. A zero-month projection has `t = 0` and real net worth equals nominal net worth.

Calculate real net worth from unrounded nominal net worth using Decimal arithmetic. Round nominal and real INR outputs separately to the paisa with `ROUND_HALF_UP`.

**Outputs:** At each interval, nominal assets, liabilities, net worth, invested balance, contributions, gains, and inflation-adjusted net worth in today's INR. Show scenario assumptions alongside the chart. Nominal and real series must have separate labels.

**Assumptions:** The example formula assumes fixed category rates, no tax, fees, withdrawals, or contribution increases. A production projection must declare category growth and debt rules. The presets `Conservative`, `Moderate`, and `Aggressive` are assumptions, not predicted outcomes.

**Validation and edge cases:** Reject negative or non-integer horizon, negative contribution, a contribution split not totalling 100%, duplicate asset IDs, category return `<= −100%`, or a missing required category assumption. Permit zero return and zero assets. Prevent a contribution from exceeding the selected available surplus only if the product explicitly treats it as a feasibility constraint; otherwise flag the mismatch. Negative projected net worth is valid. If inflation is `<= −100%`, real-value conversion is invalid. A zero-month projection returns the opening position. Do not append illustrative history to actual history.

| Example | Inputs | Expected result |
| --- | --- | --- |
| 1 | Opening equity is ₹10,000 with zero debt on `2026-12-31`. Allocate ₹1,000 to equity at each of 12 month ends through `2027-12-31`. The annual nominal equity return is 12% (`q = 1%`) and inflation is 6% over 365 days (`t = 1`). | Nominal investment/net worth is **₹23,950.75**, including ₹12,000.00 in contributions and **₹1,950.75** in gains. Real net worth is **₹22,595.05 in today's INR**. |
| 2 | Opening assets are ₹100,000 with zero contributions and zero growth. The simplified test holds the ₹20,000 liability constant over the same 365-day interval (`t = 1`), with 5% inflation. | Nominal net worth is **₹80,000.00** and real net worth is **₹76,190.48 in today's INR**. A production loan projection uses the loan's amortization schedule. |

## 10. Financial recommendations

**Inputs:** Verified results from modules 1–9; data completeness flags; user-selected emergency target, goal priority and deadline, and available monthly surplus. No recommendation may use a sample value when a real input is missing.

**Rules and formulas:** Recommendations are deterministic explanations, not a new score. Initial rules can include:

```text
emergency_gap > 0               → suggest contribution = ceil_to_paisa(gap / chosen_months_to_close)
monthly_surplus < 0             → identify deficit = abs(monthly_surplus)
required_goal_contribution > available_monthly_surplus
                                → identify funding difference = required − available
entered_EMI > calculated_EMI    → prompt user to verify loan terms; do not infer a prepayment plan
high allocation share           → report the exact category share and an explicitly documented threshold
```

For debt repayment suggestions, calculate and show interest and payoff effects using the loan schedule with a user-specified extra payment. Prioritize by the chosen objective (for example, highest rate for estimated interest reduction) and state that objective; do not claim a universal best choice.

**Outputs:** A stable list of rule ID, priority, supporting figures, calculation basis, action, and any missing data. Priority may follow documented conditions (such as negative monthly cash flow before optional investing); it is not a financial-health score. The frontend can later turn these facts into explanations without changing the numbers.

**Assumptions:** Suggestions are conditional on the supplied data and selected time horizon. A debt suggestion must not count an EMI twice in cash flow. A goal suggestion must not allocate the same available surplus to multiple goals without showing the combined commitment.

**Validation and edge cases:** Suppress rules whose denominators or required inputs are missing. Avoid contradictory suggestions when no surplus exists. A zero gap yields no funding suggestion. A recommendation should be reproducible from its input snapshot and rule version. Do not present guaranteed returns or personalized regulated advice.

| Example | Inputs | Expected recommendation output |
| --- | --- | --- |
| 1 | Emergency target ₹180,000; earmarked savings ₹60,000; chosen close period 12 months; monthly surplus ₹20,000. | State gap **₹120,000.00** and suggest **₹10,000.00/month** for 12 months; show that this uses 50% of the stated surplus. |
| 2 | Monthly income ₹50,000; expenses ₹55,000; goal requires ₹8,500/month. | Report **₹5,000.00 monthly deficit** and a goal funding shortfall of at least **₹8,500.00/month** relative to available surplus of ₹0. Do not suggest an unaffordable automatic contribution. |

## Implementation notes

- The decisions above settle the calculation data sources, asset earmarks, EMI comparison, goal dates, and projection-rate policy. The current frontend fixtures remain illustrative until real inputs and calculations replace them.
- Existing browser savings must be explicitly linked to selected asset records during migration; do not infer a link from matching amounts or names.
- The backend should return `insufficient_data` when essential classifications, eligible earmarks, or category growth assumptions needed for a requested calculation are missing. It must not supply invented returns or silently count an EMI twice.
