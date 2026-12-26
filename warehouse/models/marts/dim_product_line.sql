select
    product_line_code,
    name_en,
    name_pt
from {{ ref('product_lines') }}
