-- What a person should look at in the CRM. Names are never compared.
select distinct
    'SHARED_TAX_ID' as check_code,
    tax_id as subject
from {{ ref('int_customer_account') }}
where accounts_with_tax_id > 1

union all

select
    'NO_TAX_ID',
    account_id
from {{ ref('int_customer_account') }}
where tax_id is null
