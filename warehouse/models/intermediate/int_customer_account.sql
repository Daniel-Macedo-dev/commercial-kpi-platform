-- The customer of each CRM account. Accounts belong together only when they have the same tax ID.
with identified as (
    select
        account_id,
        coalesce(tax_id, 'account:' || account_id) as customer_id,
        tax_id
    from {{ ref('int_crm_account') }}
)

select
    account_id,
    customer_id,
    tax_id,
    -- Counts the tax IDs, so it is 0 for an account without one.
    count(tax_id) over (partition by customer_id) as accounts_with_tax_id,
    row_number() over (partition by customer_id order by account_id collate "C") = 1 as is_lead_account
from identified
