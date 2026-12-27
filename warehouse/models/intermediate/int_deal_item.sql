-- The items of each deal as rows. The CRM writes amounts as text, and a deal does not repeat a product.
select
    deal.opportunity_id,
    item.value ->> 'product_code' as product_code,
    cast(item.value ->> 'units' as integer) as units,
    cast(item.value ->> 'amount' as numeric(14, 2)) as amount
from {{ ref('int_crm_opportunity') }} as deal
cross join lateral jsonb_array_elements(deal.items) as item
