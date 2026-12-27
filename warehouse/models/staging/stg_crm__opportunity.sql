select
    opportunity_id,
    account_id,
    sales_rep_code,
    stage,
    created_at,
    closed_at,
    updated_at,
    items
from {{ source('raw', 'crm_opportunity') }}
