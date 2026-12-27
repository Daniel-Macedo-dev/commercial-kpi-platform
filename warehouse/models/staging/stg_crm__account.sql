select
    account_id,
    name,
    tax_id,
    updated_at
from {{ source('raw', 'crm_account') }}
