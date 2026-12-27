select
    customer_account.customer_id,
    customer_account.tax_id,
    account.name,
    account_id as lead_account_id
from {{ ref('int_customer_account') }} as customer_account
inner join {{ ref('int_crm_account') }} as account using (account_id)
where customer_account.is_lead_account
