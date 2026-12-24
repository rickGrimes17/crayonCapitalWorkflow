# TUE-008 financial model — illustrative US household cash flow
All people, amounts, salary adjustments, lease terms, travel and events fictional. Monthly net pay already accounts for payroll taxes/deductions; no assumed gross wage or tax rate. Expenses below are monthly illustrative averages; no borrowing/investment or tax optimization. A lease may have specific termination/transfer terms; example assumes no permitted immediate rent reduction. Exact pay dates and other trip costs not modeled: the script saves first, books when a flight fits the budget, and covers other costs within normal flexible budget; no claim that fares never change.

| Monthly dollars | Before raise (both) | After raise, narrator | After raise, Sam | Narrator, saving for flight | Sam if saving for trip |
|---|---:|---:|---:|---:|---:|
| Net income | 3,600 | 4,100 | 4,100 | 4,100 | 4,100 |
| Original basic/committed expenses | 2,700 | 2,700 | 2,700 | 2,700 | 2,700 |
| Additional committed rent | 0 | 350 | 0 | 350 | 0 |
| Original discretionary spending | 600 | 600 | 600 | 300 | 600 |
| Additional discretionary spending | 0 | 150 | 500 | 0 | 50 |
| Ordinary savings | 300 | 300 | 300 | 300 | 300 |
| Dedicated flight savings | 0 | 0 | 0 | 450 | 450 |
| Unallocated | 0 | 0 | 0 | 0 | 0 |

Narrator's costs of moving and deposit are assumed provided for from a previously separate moving fund, not from the emergency fund; they are unspecified, so no comparison of total balances or wealth. The two-person contrast is monthly spending and ability to change it, not equal net worth. Ordinary flexible and essential figures are hypothetical and not population benchmarks. Leftover raise before discretionary spending: narrator $150 vs Sam $500. Incremental inability to redirect next month's raise: $350, lease-specific. Two months' planned flight savings $900. If narrator instead stops only the extra discretionary spending, frees $300 over two months and would need $600 from accumulated savings or another source. Last year's no-raise comparison requires $450/mo from old flexible spending; now $300/mo. No one is unable to afford the trip in an absolute sense.

Emergency fund target: if covering three months of essential/basic outflows with zero income, $2,700 × 3 = $8,100 before; $3,050 × 3 = $9,150 after, an increase of $1,050, or 3.5 monthly $300 deposits (ignoring interest). This is a chosen illustrative reserve, not universal advice; rent may change and old essential spending can vary. If temporarily use the $600 reserve, consider replenishment and other obligations. Not all upgrades are optional, and discretionary expenses are not always entirely movable, hence the example assumes Sam's are.

Reproducible Python:
```python
before = (3600,2700,0,600,0,300,0)
narrator = (4100,2700,350,600,150,300,0)
sam = (4100,2700,0,600,500,300,0)
narrator_trip = (4100,2700,350,300,0,300,450)
sam_trip = (4100,2700,0,600,50,300,450)
for net, *uses in [before,narrator,sam,narrator_trip,sam_trip]:
    assert net == sum(uses)
assert (500-350)*2 == 300
assert 900-300 == 600
assert 450*2 == 900
assert 450-150 == 300
assert 300/600 == .5
assert (3050-2700)*3 == 1050
assert 1050/300 == 3.5
```

Sensitivity: With the same $500 raise and a $450/mo travel target, redirectable increment is $500 minus ongoing obligations (assuming all other increment can be reduced); old discretionary cuts equal max(0, $450 - redirectable increment). If commitment is $0/$150/$350/$500, this equals $0/$100/$300/$450; three-month reserve increase $0/$450/$1,050/$1,500. If a more expensive home erases other expenses or increases essential utilities, use net additional unavoidable cost instead of rent difference alone. New fixed expenses can buy real value; the model is not a prescription to minimize all commitments.

Scope: personal cash flow and reserve target, not household wealth or investment outcomes. Neither a public budget benchmark nor a promise that any particular household can save this amount.

### Owner revision reconciliation
$500 × 6 = $3,000 each; $350 × 12 = $4,200 in incremental lease commitment; $500 × 2 - $900 = $100 for Sam, total over two months. $350 × 2 = $700 in the reversible trial account; the brother's call in this hypothetical is an imagined event during the trial, compared to the real story six months after the raise. The account is voluntary, not an actual binding obligation; available to redirect. $1,050 additional three-month protection and $300 monthly contributions imply 3.5 months. The previous optional reserve-withdrawal scenario remains supporting sensitivity only, omitted from approved narration. No material model inconsistency detected. Price estimates are fictional, not a guarantee of matching future fares.

