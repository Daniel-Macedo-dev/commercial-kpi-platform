select
    rep.sales_rep_code,
    rep.name,
    rep.region_code,
    region.name_en as region_en,
    region.name_pt as region_pt,
    rep.channel_code,
    channel.name_en as channel_en,
    channel.name_pt as channel_pt
from {{ ref('int_crm_sales_rep') }} as rep
left join {{ ref('regions') }} as region using (region_code)
left join {{ ref('channels') }} as channel using (channel_code)
