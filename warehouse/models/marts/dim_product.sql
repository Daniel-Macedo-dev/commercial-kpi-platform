select
    product_code,
    name,
    product_line_code
from {{ ref('products') }}
