# 0005. Control spend in three places

- Status: accepted
- Date: 2026-12-23

## Context
The project must not pass USD 4 a month. AWS Budgets works with costs that arrive hours late, so an alert alone
can come after the money is spent.

## Decision
1. **Before spending.** The planner adds up the seconds that Glue reports, which are current, and stops the run if
   one more load could take the month above USD 2. A load also has a one-hour limit.
2. **During unusual traffic.** An alarm closes the API when it gets more than 200 requests in five minutes.
3. **As a last resort.** At 80% of the budget, a Lambda pauses the daily run and closes the API.

The brake never deletes anything, and it sends an email.

## Alternatives considered
- **Only budget alerts.** They depend on someone reading an email in time.
- **Destroy everything automatically.** Safer for the bill, but a false alarm would delete the history that ONS no longer offers.
- **AWS WAF for the API.** Good protection, but its fixed monthly price is above the whole budget.

## Consequences
- After the brake acts, a person has to review the spend and run `terraform apply` to turn things on again.
- Someone can close the API on purpose by sending traffic. For a portfolio, being offline is better than being billed.
- The budget covers the whole AWS account, so other projects in it can also trigger the brake.
