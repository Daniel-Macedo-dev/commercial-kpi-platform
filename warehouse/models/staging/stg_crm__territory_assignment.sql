select
    account_id,
    region_code,
    valid_from,
    updated_at
from {{ source('raw', 'crm_territory_assignment') }}
