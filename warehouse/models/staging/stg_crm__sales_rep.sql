select
    sales_rep_code,
    name,
    region_code,
    channel_code,
    updated_at
from {{ source('raw', 'crm_sales_rep') }}
