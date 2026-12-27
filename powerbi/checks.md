# Power BI against SQL

Run `powerbi/checks.dax` in Power BI Desktop, save the result as CSV and run
`python -m tests.powerbi.sql_checks report --dax <csv> --dataset <worked_example or simulated>`.
See [docs/power-bi.md](../docs/power-bi.md).

## Dataset `worked_example`: 0 difference(s) (no what-if workbook)

| case | term | DAX | SQL | expected | ok |
|---|---|---|---|---|---|
| probe_target_rule | target | 2100.00 | 2100.00 |  | yes |
| probe_target_rule | net_sales_with_target | 1918.80 | 1918.80 |  | yes |
| probe_target_rule | net_sales_without_target | 1152.10 | 1152.10 |  | yes |
| probe_target_rule | achievement | 0.9137 | 0.9137 |  | yes |
| probe_target_rule | gap_to_target | -181.20 | -181.20 |  | yes |
| probe_month_label | selected_month | 2026-03-01 | 2026-03-01 |  | yes |
| probe_month_label | year_to_date | 2656.80 | 2656.80 |  | yes |
| probe_month_label | same_month_last_year |  |  |  | yes |
| probe_month_label | growth |  |  |  | yes |
| probe_month_label | net_sales | 2656.80 | 2656.80 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-04 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-05 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-06 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-07 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-08 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-09 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-10 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-11 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2025-12 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2026-01 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2026-02 |  |  |  | yes |
| probe_chart | chart_net_sales_with_target 2026-03 | 1918.80 | 1918.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-04 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-05 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-06 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-07 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-08 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-09 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-10 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-11 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2025-12 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2026-01 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2026-02 |  |  |  | yes |
| probe_chart | chart_net_sales_without_target 2026-03 | 738.00 | 738.00 |  | yes |
| probe_chart | chart_target 2025-04 |  |  |  | yes |
| probe_chart | chart_target 2025-05 |  |  |  | yes |
| probe_chart | chart_target 2025-06 |  |  |  | yes |
| probe_chart | chart_target 2025-07 |  |  |  | yes |
| probe_chart | chart_target 2025-08 |  |  |  | yes |
| probe_chart | chart_target 2025-09 |  |  |  | yes |
| probe_chart | chart_target 2025-10 |  |  |  | yes |
| probe_chart | chart_target 2025-11 |  |  |  | yes |
| probe_chart | chart_target 2025-12 |  |  |  | yes |
| probe_chart | chart_target 2026-01 |  |  |  | yes |
| probe_chart | chart_target 2026-02 |  |  |  | yes |
| probe_chart | chart_target 2026-03 | 2100.00 | 2100.00 |  | yes |
| probe_chart | chart_months_outside_window | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_crm_months | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_month_labels | 0.00 | 0.00 |  | yes |
| probe_close | net_sales_at_close_rep_filter |  |  |  | yes |
| probe_close | net_sales_at_close | 2673.20 | 2673.20 |  | yes |
| probe_close | net_sales_at_close_two_months |  |  |  | yes |
| march_total | gross_sales | 3700.00 | 3700.00 | 3700.00 | yes |
| march_total | discounts | 170.00 | 170.00 | 170.00 | yes |
| march_total | taxes | 635.40 | 635.40 | 635.40 | yes |
| march_total | returns | 237.80 | 237.80 | 237.80 | yes |
| march_total | net_sales | 2656.80 | 2656.80 | 2656.80 | yes |
| march_total | invoiced_amount | 3530.00 | 3530.00 | 3530.00 | yes |
| march_total | valid_invoices | 4.00 | 4.00 | 4.00 | yes |
| march_total | units | 22.00 | 22.00 | 22.00 | yes |
| march_total | average_order_value | 882.50 | 882.50 | 882.50 | yes |
| march_total | average_price_per_unit | 160.45 | 160.45 | 160.45 | yes |
| march_total | discount_rate | 0.0459 | 0.0459 | 0.0459 | yes |
| march_total | target | 2100.00 | 2100.00 | 2100.00 | yes |
| march_total | net_sales_with_target | 1918.80 | 1918.80 | 1918.80 | yes |
| march_total | net_sales_without_target | 738.00 | 738.00 | 738.00 | yes |
| march_total | achievement | 0.9137 | 0.9137 | 0.9137 | yes |
| march_total | gap_to_target | -181.20 | -181.20 | -181.20 | yes |
| march_total | net_sales_at_close | 2673.20 | 2673.20 | 2673.20 | yes |
| march_total | change_after_close | -16.40 | -16.40 | -16.40 | yes |
| march_total | deals_won | 6.00 | 6.00 | 6.00 | yes |
| march_total | deals_lost | 2.00 | 2.00 | 2.00 | yes |
| march_total | win_rate | 0.7500 | 0.7500 | 0.7500 | yes |
| march_total | crm_won_amount | 4575.00 | 4575.00 | 4575.00 | yes |
| march_total | crm_minus_erp | 1045.00 | 1045.00 | 1045.00 | yes |
| march_total | explained_difference | 1025.00 | 1025.00 | 1025.00 | yes |
| march_total | unexplained_difference | 20.00 | 20.00 | 20.00 | yes |
| march_total | closes_on | 2026-04-10 | 2026-04-10 | 2026-04-10 | yes |
| march_southeast | net_sales | 1918.80 | 1918.80 | 1918.80 | yes |
| march_southeast | target | 2100.00 | 2100.00 | 2100.00 | yes |
| march_southeast | achievement | 0.9137 | 0.9137 | 0.9137 | yes |
| march_southeast | crm_won_amount | 3450.00 | 3450.00 | 3450.00 | yes |
| march_southeast | invoiced_amount | 2630.00 | 2630.00 | 2630.00 | yes |
| march_southeast | crm_minus_erp | 820.00 | 820.00 | 820.00 | yes |
| march_medical_devices | net_sales | 951.20 | 951.20 | 951.20 | yes |
| march_medical_devices | target | 1500.00 | 1500.00 | 1500.00 | yes |
| march_medical_devices | achievement | 0.6341 | 0.6341 | 0.6341 | yes |
| march_rep_without_target | sales_rep_code | R23 | R23 | R23 | yes |
| march_rep_without_target | net_sales | 738.00 | 738.00 | 738.00 | yes |
| march_rep_without_target | target |  |  |  | yes |
| march_rep_without_target | achievement |  |  |  | yes |
| april_total | gross_sales | 600.00 | 600.00 | 600.00 | yes |
| april_total | discounts | 0.00 | 0.00 | 0.00 | yes |
| april_total | taxes | 108.00 | 108.00 | 108.00 | yes |
| april_total | returns | 77.90 | 77.90 | 77.90 | yes |
| april_total | net_sales | 414.10 | 414.10 | 414.10 | yes |
| april_total | invoiced_amount | 600.00 | 600.00 | 600.00 | yes |
| april_total | crm_won_amount | 0.00 | 0.00 | 0.00 | yes |
| april_total | crm_minus_erp | -600.00 | -600.00 | -600.00 | yes |
| april_total | win_rate |  |  |  | yes |
| time_2026_04 | year_to_date | 3070.90 | 3070.90 | 3070.90 | yes |
| time_2026_04 | same_month_last_year |  |  |  | yes |
| time_2026_04 | growth |  |  |  | yes |
| time_2026_04 | net_sales | 414.10 | 414.10 |  | yes |
| time_2026_09 | year_to_date |  |  |  | yes |
| time_2026_09 | same_month_last_year |  |  |  | yes |
| time_2026_09 | growth |  |  |  | yes |
| time_2026_09 | net_sales |  |  |  | yes |
| product_filter | target |  |  |  | yes |
| product_filter | net_sales_with_target |  |  |  | yes |
| product_filter | net_sales_without_target |  |  |  | yes |
| product_filter | achievement |  |  |  | yes |
| product_filter | gap_to_target |  |  |  | yes |
| product_filter | what_if_target |  |  |  | yes |
| product_filter | what_if_achievement |  |  |  | yes |
| product_filter | deals_won |  |  |  | yes |
| product_filter | deals_lost |  |  |  | yes |
| product_filter | win_rate |  |  |  | yes |
| product_filter | crm_won_amount |  |  |  | yes |
| product_filter | crm_minus_erp |  |  |  | yes |
| product_filter | explained_difference |  |  |  | yes |
| product_filter | unexplained_difference |  |  |  | yes |
| what_if | what_if_target 2026-01 |  |  |  | yes |
| what_if | what_if_target 2026-02 |  |  |  | yes |
| what_if | what_if_target 2026-03 |  |  |  | yes |
| what_if | what_if_target 2026-04 |  |  |  | yes |
| what_if | what_if_target 2026-05 |  |  |  | yes |
| what_if | what_if_target 2026-06 |  |  |  | yes |
| what_if | what_if_target 2026-07 |  |  |  | yes |
| what_if | what_if_target 2026-08 |  |  |  | yes |
| what_if | what_if_target 2026-09 |  |  |  | yes |
| what_if | what_if_target 2026-10 |  |  |  | yes |
| what_if | what_if_target 2026-11 |  |  |  | yes |
| what_if | what_if_target 2026-12 |  |  |  | yes |
| what_if | target 2026-01 |  |  |  | yes |
| what_if | target 2026-02 |  |  |  | yes |
| what_if | target 2026-03 | 2100.00 | 2100.00 |  | yes |
| what_if | target 2026-04 |  |  |  | yes |
| what_if | target 2026-05 |  |  |  | yes |
| what_if | target 2026-06 |  |  |  | yes |
| what_if | target 2026-07 |  |  |  | yes |
| what_if | target 2026-08 |  |  |  | yes |
| what_if | target 2026-09 |  |  |  | yes |
| what_if | target 2026-10 |  |  |  | yes |
| what_if | target 2026-11 |  |  |  | yes |
| what_if | target 2026-12 |  |  |  | yes |
| what_if | what_if_achievement 2026-01 |  |  |  | yes |
| what_if | what_if_achievement 2026-02 |  |  |  | yes |
| what_if | what_if_achievement 2026-03 |  |  |  | yes |
| what_if | what_if_achievement 2026-04 |  |  |  | yes |
| what_if | what_if_achievement 2026-05 |  |  |  | yes |
| what_if | what_if_achievement 2026-06 |  |  |  | yes |
| what_if | what_if_achievement 2026-07 |  |  |  | yes |
| what_if | what_if_achievement 2026-08 |  |  |  | yes |
| what_if | what_if_achievement 2026-09 |  |  |  | yes |
| what_if | what_if_achievement 2026-10 |  |  |  | yes |
| what_if | what_if_achievement 2026-11 |  |  |  | yes |
| what_if | what_if_achievement 2026-12 |  |  |  | yes |
| pages | selected_month 2026-03 | 2026-03-01 |  |  |  |
| pages | month_state 2026-03 | fechado |  |  |  |
| pages | rep_status 2026-03 | abaixo |  |  |  |
| pages | closing_text 2026-03 | R$ 2.673,20 |  |  |  |
| pages | result_message 2026-03 | Março ficou em 91,4% da meta: faltaram R$ 181,20. |  |  |  |
| pages | crm_message 2026-03 | O CRM mostra R$ 1.045,00 a mais; R$ 20,00 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-03 | Mês fechado; mudou −R$ 16,40 depois do fechamento. 4 avisos abaixo. |  |  |  |
| pages | all_checks 2026-03 | 8.00 | 8.00 |  | yes |
| pages | failed_checks 2026-03 | 4.00 | 4.00 |  | yes |
| pages | quarantined_rows 2026-03 | 0.00 | 0.00 |  | yes |
| pages | missing_files 2026-03 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-03 | 0.00 | 0.00 |  | yes |
| pages | selected_month 2026-04 | 2026-04-01 |  |  |  |
| pages | month_state 2026-04 | aberto |  |  |  |
| pages | rep_status 2026-04 | sem meta |  |  |  |
| pages | closing_text 2026-04 | mês aberto |  |  |  |
| pages | result_message 2026-04 | Abril: não há meta. |  |  |  |
| pages | crm_message 2026-04 | O CRM mostra R$ 600,00 a menos; R$ 0,00 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-04 | Mês aberto: os números ainda podem mudar. 4 avisos abaixo. |  |  |  |
| pages | all_checks 2026-04 | 8.00 | 8.00 |  | yes |
| pages | failed_checks 2026-04 | 4.00 | 4.00 |  | yes |
| pages | quarantined_rows 2026-04 | 0.00 | 0.00 |  | yes |
| pages | missing_files 2026-04 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-04 | 0.00 | 0.00 |  | yes |

## Dataset `simulated`: 0 difference(s) (no what-if workbook)

| case | term | DAX | SQL | expected | ok |
|---|---|---|---|---|---|
| probe_target_rule | target | 2579430.00 | 2579430.00 |  | yes |
| probe_target_rule | net_sales_with_target | 2317158.87 | 2317158.87 |  | yes |
| probe_target_rule | net_sales_without_target | 6979.84 | 6979.84 |  | yes |
| probe_target_rule | achievement | 0.8983 | 0.8983 |  | yes |
| probe_target_rule | gap_to_target | -262271.13 | -262271.13 |  | yes |
| probe_month_label | selected_month | 2026-11-01 | 2026-11-01 |  | yes |
| probe_month_label | year_to_date | 13692948.14 | 13692948.14 |  | yes |
| probe_month_label | same_month_last_year | 1036070.00 | 1036070.00 |  | yes |
| probe_month_label | growth | 0.4806 | 0.4806 |  | yes |
| probe_month_label | net_sales | 1534051.90 | 1534051.90 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-04 | 1363136.84 | 1363136.84 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-05 | 1289367.59 | 1289367.59 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-06 | 1030881.24 | 1030881.24 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-07 | 1362888.17 | 1362888.17 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-08 | 1438746.99 | 1438746.99 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-09 | 1200783.81 | 1200783.81 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-10 | 1134330.60 | 1134330.60 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-11 | 1033228.70 | 1033228.70 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-12 | 1188107.22 | 1188107.22 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-01 | 1214297.82 | 1214297.82 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-02 | 1032721.53 | 1032721.53 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-03 | 1249895.25 | 1249895.25 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-04 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-05 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-06 | 6715.80 | 6715.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-07 | 21869.40 | 21869.40 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-08 | 6068.41 | 6068.41 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-09 | 14255.70 | 14255.70 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-10 | 27013.67 | 27013.67 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-11 | 2841.30 | 2841.30 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-12 | 6387.80 | 6387.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-01 | 15154.42 | 15154.42 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-02 | 6721.54 | 6721.54 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-03 | 2066.40 | 2066.40 |  | yes |
| probe_chart | chart_target 2025-04 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-05 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-06 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-07 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-08 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-09 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-10 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-11 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-12 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_months_outside_window | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_crm_months | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_month_labels | 0.00 | 0.00 |  | yes |
| probe_close | net_sales_at_close_rep_filter |  |  |  | yes |
| probe_close | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| probe_close | net_sales_at_close_two_months |  |  |  | yes |
| march_total | gross_sales | 1619235.00 | 1619235.00 |  | yes |
| march_total | discounts | 92452.50 | 92452.50 |  | yes |
| march_total | taxes | 274820.85 | 274820.85 |  | yes |
| march_total | returns | 0.00 | 0.00 |  | yes |
| march_total | net_sales | 1251961.65 | 1251961.65 |  | yes |
| march_total | invoiced_amount | 1526782.50 | 1526782.50 |  | yes |
| march_total | valid_invoices | 158.00 | 158.00 |  | yes |
| march_total | units | 3403.00 | 3403.00 |  | yes |
| march_total | average_order_value | 9663.18 | 9663.18 |  | yes |
| march_total | average_price_per_unit | 448.66 | 448.66 |  | yes |
| march_total | discount_rate | 0.0571 | 0.0571 |  | yes |
| march_total | target | 1289715.00 | 1289715.00 |  | yes |
| march_total | net_sales_with_target | 1249895.25 | 1249895.25 |  | yes |
| march_total | net_sales_without_target | 2066.40 | 2066.40 |  | yes |
| march_total | achievement | 0.9691 | 0.9691 |  | yes |
| march_total | gap_to_target | -39819.75 | -39819.75 |  | yes |
| march_total | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| march_total | change_after_close | 0.00 | 0.00 |  | yes |
| march_total | deals_won | 159.00 | 159.00 |  | yes |
| march_total | deals_lost | 103.00 | 103.00 |  | yes |
| march_total | win_rate | 0.6069 | 0.6069 |  | yes |
| march_total | crm_won_amount | 1538974.50 | 1538974.50 |  | yes |
| march_total | crm_minus_erp | 12192.00 | 12192.00 |  | yes |
| march_total | explained_difference | 12115.50 | 12115.50 |  | yes |
| march_total | unexplained_difference | 76.50 | 76.50 |  | yes |
| march_total | closes_on | 2026-04-10 | 2026-04-10 |  | yes |
| march_southeast | net_sales | 261290.13 | 261290.13 |  | yes |
| march_southeast | target | 254100.00 | 254100.00 |  | yes |
| march_southeast | achievement | 1.0283 | 1.0283 |  | yes |
| march_southeast | crm_won_amount | 340341.00 | 340341.00 |  | yes |
| march_southeast | invoiced_amount | 318646.50 | 318646.50 |  | yes |
| march_southeast | crm_minus_erp | 21694.50 | 21694.50 |  | yes |
| march_medical_devices | net_sales | 311413.04 | 311413.04 |  | yes |
| march_medical_devices | target | 259140.00 | 259140.00 |  | yes |
| march_medical_devices | achievement | 1.2017 | 1.2017 |  | yes |
| march_rep_without_target | sales_rep_code | R23 | R23 |  | yes |
| march_rep_without_target | net_sales | 72892.67 | 72892.67 |  | yes |
| march_rep_without_target | target | 41895.00 | 41895.00 |  | yes |
| march_rep_without_target | achievement | 1.6906 | 1.6906 |  | yes |
| april_total | gross_sales | 1393250.00 | 1393250.00 |  | yes |
| april_total | discounts | 78747.00 | 78747.00 |  | yes |
| april_total | taxes | 236610.54 | 236610.54 |  | yes |
| april_total | returns | 5715.40 | 5715.40 |  | yes |
| april_total | net_sales | 1072177.06 | 1072177.06 |  | yes |
| april_total | invoiced_amount | 1314503.00 | 1314503.00 |  | yes |
| april_total | crm_won_amount | 1322851.00 | 1322851.00 |  | yes |
| april_total | crm_minus_erp | 8348.00 | 8348.00 |  | yes |
| april_total | win_rate | 0.6032 | 0.6032 |  | yes |
| time_2026_04 | year_to_date | 4593034.02 | 4593034.02 |  | yes |
| time_2026_04 | same_month_last_year | 1363136.84 | 1363136.84 |  | yes |
| time_2026_04 | growth | -0.2134 | -0.2134 |  | yes |
| time_2026_04 | net_sales | 1072177.06 | 1072177.06 |  | yes |
| time_2026_09 | year_to_date | 10883510.47 | 10883510.47 |  | yes |
| time_2026_09 | same_month_last_year | 1215039.51 | 1215039.51 |  | yes |
| time_2026_09 | growth | 0.1508 | 0.1508 |  | yes |
| time_2026_09 | net_sales | 1398210.70 | 1398210.70 |  | yes |
| product_filter | target |  |  |  | yes |
| product_filter | net_sales_with_target |  |  |  | yes |
| product_filter | net_sales_without_target |  |  |  | yes |
| product_filter | achievement |  |  |  | yes |
| product_filter | gap_to_target |  |  |  | yes |
| product_filter | what_if_target |  |  |  | yes |
| product_filter | what_if_achievement |  |  |  | yes |
| product_filter | deals_won |  |  |  | yes |
| product_filter | deals_lost |  |  |  | yes |
| product_filter | win_rate |  |  |  | yes |
| product_filter | crm_won_amount |  |  |  | yes |
| product_filter | crm_minus_erp |  |  |  | yes |
| product_filter | explained_difference |  |  |  | yes |
| product_filter | unexplained_difference |  |  |  | yes |
| what_if | what_if_target 2026-01 |  |  |  | yes |
| what_if | what_if_target 2026-02 |  |  |  | yes |
| what_if | what_if_target 2026-03 |  |  |  | yes |
| what_if | what_if_target 2026-04 |  |  |  | yes |
| what_if | what_if_target 2026-05 |  |  |  | yes |
| what_if | what_if_target 2026-06 |  |  |  | yes |
| what_if | what_if_target 2026-07 |  |  |  | yes |
| what_if | what_if_target 2026-08 |  |  |  | yes |
| what_if | what_if_target 2026-09 |  |  |  | yes |
| what_if | what_if_target 2026-10 |  |  |  | yes |
| what_if | what_if_target 2026-11 |  |  |  | yes |
| what_if | what_if_target 2026-12 |  |  |  | yes |
| what_if | target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-04 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-05 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-06 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-07 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-08 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-09 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-10 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-11 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-12 | 1225229.25 | 1225229.25 |  | yes |
| what_if | what_if_achievement 2026-01 |  |  |  | yes |
| what_if | what_if_achievement 2026-02 |  |  |  | yes |
| what_if | what_if_achievement 2026-03 |  |  |  | yes |
| what_if | what_if_achievement 2026-04 |  |  |  | yes |
| what_if | what_if_achievement 2026-05 |  |  |  | yes |
| what_if | what_if_achievement 2026-06 |  |  |  | yes |
| what_if | what_if_achievement 2026-07 |  |  |  | yes |
| what_if | what_if_achievement 2026-08 |  |  |  | yes |
| what_if | what_if_achievement 2026-09 |  |  |  | yes |
| what_if | what_if_achievement 2026-10 |  |  |  | yes |
| what_if | what_if_achievement 2026-11 |  |  |  | yes |
| what_if | what_if_achievement 2026-12 |  |  |  | yes |
| pages | selected_month 2026-03 | 2026-03-01 |  |  |  |
| pages | month_state 2026-03 | fechado |  |  |  |
| pages | rep_status 2026-03 | abaixo |  |  |  |
| pages | closing_text 2026-03 | R$ 1.251.961,65 |  |  |  |
| pages | result_message 2026-03 | Março ficou em 96,9% da meta: faltaram R$ 39.819,75. |  |  |  |
| pages | crm_message 2026-03 | O CRM mostra R$ 12.192,00 a mais; R$ 76,50 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-03 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-03 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-03 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-03 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-03 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-03 | 10.00 | 10.00 |  | yes |
| pages | selected_month 2026-04 | 2026-04-01 |  |  |  |
| pages | month_state 2026-04 | fechado |  |  |  |
| pages | rep_status 2026-04 | abaixo |  |  |  |
| pages | closing_text 2026-04 | R$ 1.072.177,06 |  |  |  |
| pages | result_message 2026-04 | Abril ficou em 82,8% da meta: faltaram R$ 222.451,38. |  |  |  |
| pages | crm_message 2026-04 | O CRM mostra R$ 8.348,00 a mais; R$ 63,00 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-04 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-04 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-04 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-04 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-04 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-04 | 10.00 | 10.00 |  | yes |

## Dataset `simulated`: 0 difference(s) (sample what-if workbook)

| case | term | DAX | SQL | expected | ok |
|---|---|---|---|---|---|
| probe_target_rule | target | 2579430.00 | 2579430.00 |  | yes |
| probe_target_rule | net_sales_with_target | 2317158.87 | 2317158.87 |  | yes |
| probe_target_rule | net_sales_without_target | 6979.84 | 6979.84 |  | yes |
| probe_target_rule | achievement | 0.8983 | 0.8983 |  | yes |
| probe_target_rule | gap_to_target | -262271.13 | -262271.13 |  | yes |
| probe_month_label | selected_month | 2026-11-01 | 2026-11-01 |  | yes |
| probe_month_label | year_to_date | 13692948.14 | 13692948.14 |  | yes |
| probe_month_label | same_month_last_year | 1036070.00 | 1036070.00 |  | yes |
| probe_month_label | growth | 0.4806 | 0.4806 |  | yes |
| probe_month_label | net_sales | 1534051.90 | 1534051.90 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-04 | 1363136.84 | 1363136.84 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-05 | 1289367.59 | 1289367.59 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-06 | 1030881.24 | 1030881.24 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-07 | 1362888.17 | 1362888.17 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-08 | 1438746.99 | 1438746.99 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-09 | 1200783.81 | 1200783.81 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-10 | 1134330.60 | 1134330.60 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-11 | 1033228.70 | 1033228.70 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-12 | 1188107.22 | 1188107.22 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-01 | 1214297.82 | 1214297.82 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-02 | 1032721.53 | 1032721.53 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-03 | 1249895.25 | 1249895.25 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-04 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-05 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-06 | 6715.80 | 6715.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-07 | 21869.40 | 21869.40 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-08 | 6068.41 | 6068.41 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-09 | 14255.70 | 14255.70 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-10 | 27013.67 | 27013.67 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-11 | 2841.30 | 2841.30 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-12 | 6387.80 | 6387.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-01 | 15154.42 | 15154.42 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-02 | 6721.54 | 6721.54 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-03 | 2066.40 | 2066.40 |  | yes |
| probe_chart | chart_target 2025-04 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-05 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-06 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-07 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-08 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-09 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-10 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-11 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-12 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_months_outside_window | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_crm_months | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_month_labels | 0.00 | 0.00 |  | yes |
| probe_close | net_sales_at_close_rep_filter |  |  |  | yes |
| probe_close | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| probe_close | net_sales_at_close_two_months |  |  |  | yes |
| march_total | gross_sales | 1619235.00 | 1619235.00 |  | yes |
| march_total | discounts | 92452.50 | 92452.50 |  | yes |
| march_total | taxes | 274820.85 | 274820.85 |  | yes |
| march_total | returns | 0.00 | 0.00 |  | yes |
| march_total | net_sales | 1251961.65 | 1251961.65 |  | yes |
| march_total | invoiced_amount | 1526782.50 | 1526782.50 |  | yes |
| march_total | valid_invoices | 158.00 | 158.00 |  | yes |
| march_total | units | 3403.00 | 3403.00 |  | yes |
| march_total | average_order_value | 9663.18 | 9663.18 |  | yes |
| march_total | average_price_per_unit | 448.66 | 448.66 |  | yes |
| march_total | discount_rate | 0.0571 | 0.0571 |  | yes |
| march_total | target | 1289715.00 | 1289715.00 |  | yes |
| march_total | net_sales_with_target | 1249895.25 | 1249895.25 |  | yes |
| march_total | net_sales_without_target | 2066.40 | 2066.40 |  | yes |
| march_total | achievement | 0.9691 | 0.9691 |  | yes |
| march_total | gap_to_target | -39819.75 | -39819.75 |  | yes |
| march_total | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| march_total | change_after_close | 0.00 | 0.00 |  | yes |
| march_total | deals_won | 159.00 | 159.00 |  | yes |
| march_total | deals_lost | 103.00 | 103.00 |  | yes |
| march_total | win_rate | 0.6069 | 0.6069 |  | yes |
| march_total | crm_won_amount | 1538974.50 | 1538974.50 |  | yes |
| march_total | crm_minus_erp | 12192.00 | 12192.00 |  | yes |
| march_total | explained_difference | 12115.50 | 12115.50 |  | yes |
| march_total | unexplained_difference | 76.50 | 76.50 |  | yes |
| march_total | closes_on | 2026-04-10 | 2026-04-10 |  | yes |
| march_southeast | net_sales | 261290.13 | 261290.13 |  | yes |
| march_southeast | target | 254100.00 | 254100.00 |  | yes |
| march_southeast | achievement | 1.0283 | 1.0283 |  | yes |
| march_southeast | crm_won_amount | 340341.00 | 340341.00 |  | yes |
| march_southeast | invoiced_amount | 318646.50 | 318646.50 |  | yes |
| march_southeast | crm_minus_erp | 21694.50 | 21694.50 |  | yes |
| march_medical_devices | net_sales | 311413.04 | 311413.04 |  | yes |
| march_medical_devices | target | 259140.00 | 259140.00 |  | yes |
| march_medical_devices | achievement | 1.2017 | 1.2017 |  | yes |
| march_rep_without_target | sales_rep_code | R23 | R23 |  | yes |
| march_rep_without_target | net_sales | 72892.67 | 72892.67 |  | yes |
| march_rep_without_target | target | 41895.00 | 41895.00 |  | yes |
| march_rep_without_target | achievement | 1.6906 | 1.6906 |  | yes |
| april_total | gross_sales | 1393250.00 | 1393250.00 |  | yes |
| april_total | discounts | 78747.00 | 78747.00 |  | yes |
| april_total | taxes | 236610.54 | 236610.54 |  | yes |
| april_total | returns | 5715.40 | 5715.40 |  | yes |
| april_total | net_sales | 1072177.06 | 1072177.06 |  | yes |
| april_total | invoiced_amount | 1314503.00 | 1314503.00 |  | yes |
| april_total | crm_won_amount | 1322851.00 | 1322851.00 |  | yes |
| april_total | crm_minus_erp | 8348.00 | 8348.00 |  | yes |
| april_total | win_rate | 0.6032 | 0.6032 |  | yes |
| time_2026_04 | year_to_date | 4593034.02 | 4593034.02 |  | yes |
| time_2026_04 | same_month_last_year | 1363136.84 | 1363136.84 |  | yes |
| time_2026_04 | growth | -0.2134 | -0.2134 |  | yes |
| time_2026_04 | net_sales | 1072177.06 | 1072177.06 |  | yes |
| time_2026_09 | year_to_date | 10883510.47 | 10883510.47 |  | yes |
| time_2026_09 | same_month_last_year | 1215039.51 | 1215039.51 |  | yes |
| time_2026_09 | growth | 0.1508 | 0.1508 |  | yes |
| time_2026_09 | net_sales | 1398210.70 | 1398210.70 |  | yes |
| product_filter | target |  |  |  | yes |
| product_filter | net_sales_with_target |  |  |  | yes |
| product_filter | net_sales_without_target |  |  |  | yes |
| product_filter | achievement |  |  |  | yes |
| product_filter | gap_to_target |  |  |  | yes |
| product_filter | what_if_target |  |  |  | yes |
| product_filter | what_if_achievement |  |  |  | yes |
| product_filter | deals_won |  |  |  | yes |
| product_filter | deals_lost |  |  |  | yes |
| product_filter | win_rate |  |  |  | yes |
| product_filter | crm_won_amount |  |  |  | yes |
| product_filter | crm_minus_erp |  |  |  | yes |
| product_filter | explained_difference |  |  |  | yes |
| product_filter | unexplained_difference |  |  |  | yes |
| what_if | what_if_target 2026-01 | 24155.00 | 24155.00 |  | yes |
| what_if | what_if_target 2026-02 | 24155.00 | 24155.00 |  | yes |
| what_if | what_if_target 2026-03 | 41460.00 | 41460.00 |  | yes |
| what_if | what_if_target 2026-04 | 41460.00 | 41460.00 |  | yes |
| what_if | what_if_target 2026-05 | 14630.00 | 14630.00 |  | yes |
| what_if | what_if_target 2026-06 | 12130.00 | 12130.00 |  | yes |
| what_if | what_if_target 2026-07 | 11573.50 | 11573.50 |  | yes |
| what_if | what_if_target 2026-08 | 11573.50 | 11573.50 |  | yes |
| what_if | what_if_target 2026-09 | 12569.75 | 12569.75 |  | yes |
| what_if | what_if_target 2026-10 | 12569.75 | 12569.75 |  | yes |
| what_if | what_if_target 2026-11 | 11473.75 | 11473.75 |  | yes |
| what_if | what_if_target 2026-12 | 11473.75 | 11473.75 |  | yes |
| what_if | target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-04 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-05 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-06 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-07 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-08 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-09 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-10 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-11 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-12 | 1225229.25 | 1225229.25 |  | yes |
| what_if | what_if_achievement 2026-01 | 0.6414 | 0.6414 |  | yes |
| what_if | what_if_achievement 2026-02 | 2.0755 | 2.0755 |  | yes |
| what_if | what_if_achievement 2026-03 | 0.4138 | 0.4138 |  | yes |
| what_if | what_if_achievement 2026-04 | 0.5183 | 0.5183 |  | yes |
| what_if | what_if_achievement 2026-05 | 3.9740 | 3.9740 |  | yes |
| what_if | what_if_achievement 2026-06 | 1.8068 | 1.8068 |  | yes |
| what_if | what_if_achievement 2026-07 | 0.8871 | 0.8871 |  | yes |
| what_if | what_if_achievement 2026-08 | 1.0243 | 1.0243 |  | yes |
| what_if | what_if_achievement 2026-09 | 1.0250 | 1.0250 |  | yes |
| what_if | what_if_achievement 2026-10 | 2.0575 | 2.0575 |  | yes |
| what_if | what_if_achievement 2026-11 | 0.0000 | 0.0000 |  | yes |
| what_if | what_if_achievement 2026-12 | 1.2584 | 1.2584 |  | yes |
| pages | selected_month 2026-03 | 2026-03-01 |  |  |  |
| pages | month_state 2026-03 | fechado |  |  |  |
| pages | rep_status 2026-03 | abaixo |  |  |  |
| pages | closing_text 2026-03 | R$ 1.251.961,65 |  |  |  |
| pages | result_message 2026-03 | Março ficou em 96,9% da meta: faltaram R$ 39.819,75. |  |  |  |
| pages | crm_message 2026-03 | O CRM mostra R$ 12.192,00 a mais; R$ 76,50 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-03 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-03 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-03 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-03 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-03 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-03 | 10.00 | 10.00 |  | yes |
| pages | selected_month 2026-04 | 2026-04-01 |  |  |  |
| pages | month_state 2026-04 | fechado |  |  |  |
| pages | rep_status 2026-04 | abaixo |  |  |  |
| pages | closing_text 2026-04 | R$ 1.072.177,06 |  |  |  |
| pages | result_message 2026-04 | Abril ficou em 82,8% da meta: faltaram R$ 222.451,38. |  |  |  |
| pages | crm_message 2026-04 | O CRM mostra R$ 8.348,00 a mais; R$ 63,00 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-04 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-04 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-04 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-04 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-04 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-04 | 10.00 | 10.00 |  | yes |

## Dataset `simulated`: 0 difference(s) (one March cell raised from 2500 to 3500)

| case | term | DAX | SQL | expected | ok |
|---|---|---|---|---|---|
| probe_target_rule | target | 2579430.00 | 2579430.00 |  | yes |
| probe_target_rule | net_sales_with_target | 2317158.87 | 2317158.87 |  | yes |
| probe_target_rule | net_sales_without_target | 6979.84 | 6979.84 |  | yes |
| probe_target_rule | achievement | 0.8983 | 0.8983 |  | yes |
| probe_target_rule | gap_to_target | -262271.13 | -262271.13 |  | yes |
| probe_month_label | selected_month | 2026-11-01 | 2026-11-01 |  | yes |
| probe_month_label | year_to_date | 13692948.14 | 13692948.14 |  | yes |
| probe_month_label | same_month_last_year | 1036070.00 | 1036070.00 |  | yes |
| probe_month_label | growth | 0.4806 | 0.4806 |  | yes |
| probe_month_label | net_sales | 1534051.90 | 1534051.90 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-04 | 1363136.84 | 1363136.84 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-05 | 1289367.59 | 1289367.59 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-06 | 1030881.24 | 1030881.24 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-07 | 1362888.17 | 1362888.17 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-08 | 1438746.99 | 1438746.99 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-09 | 1200783.81 | 1200783.81 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-10 | 1134330.60 | 1134330.60 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-11 | 1033228.70 | 1033228.70 |  | yes |
| probe_chart | chart_net_sales_with_target 2025-12 | 1188107.22 | 1188107.22 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-01 | 1214297.82 | 1214297.82 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-02 | 1032721.53 | 1032721.53 |  | yes |
| probe_chart | chart_net_sales_with_target 2026-03 | 1249895.25 | 1249895.25 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-04 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-05 | 0.00 | 0.00 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-06 | 6715.80 | 6715.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-07 | 21869.40 | 21869.40 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-08 | 6068.41 | 6068.41 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-09 | 14255.70 | 14255.70 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-10 | 27013.67 | 27013.67 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-11 | 2841.30 | 2841.30 |  | yes |
| probe_chart | chart_net_sales_without_target 2025-12 | 6387.80 | 6387.80 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-01 | 15154.42 | 15154.42 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-02 | 6721.54 | 6721.54 |  | yes |
| probe_chart | chart_net_sales_without_target 2026-03 | 2066.40 | 2066.40 |  | yes |
| probe_chart | chart_target 2025-04 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-05 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-06 | 1228300.00 | 1228300.00 |  | yes |
| probe_chart | chart_target 2025-07 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-08 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-09 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-10 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-11 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2025-12 | 1166885.00 | 1166885.00 |  | yes |
| probe_chart | chart_target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| probe_chart | chart_months_outside_window | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_crm_months | 0.00 | 0.00 |  | yes |
| probe_blank_months | blank_month_labels | 0.00 | 0.00 |  | yes |
| probe_close | net_sales_at_close_rep_filter |  |  |  | yes |
| probe_close | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| probe_close | net_sales_at_close_two_months |  |  |  | yes |
| march_total | gross_sales | 1619235.00 | 1619235.00 |  | yes |
| march_total | discounts | 92452.50 | 92452.50 |  | yes |
| march_total | taxes | 274820.85 | 274820.85 |  | yes |
| march_total | returns | 0.00 | 0.00 |  | yes |
| march_total | net_sales | 1251961.65 | 1251961.65 |  | yes |
| march_total | invoiced_amount | 1526782.50 | 1526782.50 |  | yes |
| march_total | valid_invoices | 158.00 | 158.00 |  | yes |
| march_total | units | 3403.00 | 3403.00 |  | yes |
| march_total | average_order_value | 9663.18 | 9663.18 |  | yes |
| march_total | average_price_per_unit | 448.66 | 448.66 |  | yes |
| march_total | discount_rate | 0.0571 | 0.0571 |  | yes |
| march_total | target | 1289715.00 | 1289715.00 |  | yes |
| march_total | net_sales_with_target | 1249895.25 | 1249895.25 |  | yes |
| march_total | net_sales_without_target | 2066.40 | 2066.40 |  | yes |
| march_total | achievement | 0.9691 | 0.9691 |  | yes |
| march_total | gap_to_target | -39819.75 | -39819.75 |  | yes |
| march_total | net_sales_at_close | 1251961.65 | 1251961.65 |  | yes |
| march_total | change_after_close | 0.00 | 0.00 |  | yes |
| march_total | deals_won | 159.00 | 159.00 |  | yes |
| march_total | deals_lost | 103.00 | 103.00 |  | yes |
| march_total | win_rate | 0.6069 | 0.6069 |  | yes |
| march_total | crm_won_amount | 1538974.50 | 1538974.50 |  | yes |
| march_total | crm_minus_erp | 12192.00 | 12192.00 |  | yes |
| march_total | explained_difference | 12115.50 | 12115.50 |  | yes |
| march_total | unexplained_difference | 76.50 | 76.50 |  | yes |
| march_total | closes_on | 2026-04-10 | 2026-04-10 |  | yes |
| march_southeast | net_sales | 261290.13 | 261290.13 |  | yes |
| march_southeast | target | 254100.00 | 254100.00 |  | yes |
| march_southeast | achievement | 1.0283 | 1.0283 |  | yes |
| march_southeast | crm_won_amount | 340341.00 | 340341.00 |  | yes |
| march_southeast | invoiced_amount | 318646.50 | 318646.50 |  | yes |
| march_southeast | crm_minus_erp | 21694.50 | 21694.50 |  | yes |
| march_medical_devices | net_sales | 311413.04 | 311413.04 |  | yes |
| march_medical_devices | target | 259140.00 | 259140.00 |  | yes |
| march_medical_devices | achievement | 1.2017 | 1.2017 |  | yes |
| march_rep_without_target | sales_rep_code | R23 | R23 |  | yes |
| march_rep_without_target | net_sales | 72892.67 | 72892.67 |  | yes |
| march_rep_without_target | target | 41895.00 | 41895.00 |  | yes |
| march_rep_without_target | achievement | 1.6906 | 1.6906 |  | yes |
| april_total | gross_sales | 1393250.00 | 1393250.00 |  | yes |
| april_total | discounts | 78747.00 | 78747.00 |  | yes |
| april_total | taxes | 236610.54 | 236610.54 |  | yes |
| april_total | returns | 5715.40 | 5715.40 |  | yes |
| april_total | net_sales | 1072177.06 | 1072177.06 |  | yes |
| april_total | invoiced_amount | 1314503.00 | 1314503.00 |  | yes |
| april_total | crm_won_amount | 1322851.00 | 1322851.00 |  | yes |
| april_total | crm_minus_erp | 8348.00 | 8348.00 |  | yes |
| april_total | win_rate | 0.6032 | 0.6032 |  | yes |
| time_2026_04 | year_to_date | 4593034.02 | 4593034.02 |  | yes |
| time_2026_04 | same_month_last_year | 1363136.84 | 1363136.84 |  | yes |
| time_2026_04 | growth | -0.2134 | -0.2134 |  | yes |
| time_2026_04 | net_sales | 1072177.06 | 1072177.06 |  | yes |
| time_2026_09 | year_to_date | 10883510.47 | 10883510.47 |  | yes |
| time_2026_09 | same_month_last_year | 1215039.51 | 1215039.51 |  | yes |
| time_2026_09 | growth | 0.1508 | 0.1508 |  | yes |
| time_2026_09 | net_sales | 1398210.70 | 1398210.70 |  | yes |
| product_filter | target |  |  |  | yes |
| product_filter | net_sales_with_target |  |  |  | yes |
| product_filter | net_sales_without_target |  |  |  | yes |
| product_filter | achievement |  |  |  | yes |
| product_filter | gap_to_target |  |  |  | yes |
| product_filter | what_if_target |  |  |  | yes |
| product_filter | what_if_achievement |  |  |  | yes |
| product_filter | deals_won |  |  |  | yes |
| product_filter | deals_lost |  |  |  | yes |
| product_filter | win_rate |  |  |  | yes |
| product_filter | crm_won_amount |  |  |  | yes |
| product_filter | crm_minus_erp |  |  |  | yes |
| product_filter | explained_difference |  |  |  | yes |
| product_filter | unexplained_difference |  |  |  | yes |
| what_if | what_if_target 2026-01 | 24155.00 | 24155.00 |  | yes |
| what_if | what_if_target 2026-02 | 24155.00 | 24155.00 |  | yes |
| what_if | what_if_target 2026-03 | 42460.00 | 42460.00 |  | yes |
| what_if | what_if_target 2026-04 | 41460.00 | 41460.00 |  | yes |
| what_if | what_if_target 2026-05 | 14630.00 | 14630.00 |  | yes |
| what_if | what_if_target 2026-06 | 12130.00 | 12130.00 |  | yes |
| what_if | what_if_target 2026-07 | 11573.50 | 11573.50 |  | yes |
| what_if | what_if_target 2026-08 | 11573.50 | 11573.50 |  | yes |
| what_if | what_if_target 2026-09 | 12569.75 | 12569.75 |  | yes |
| what_if | what_if_target 2026-10 | 12569.75 | 12569.75 |  | yes |
| what_if | what_if_target 2026-11 | 11473.75 | 11473.75 |  | yes |
| what_if | what_if_target 2026-12 | 11473.75 | 11473.75 |  | yes |
| what_if | target 2026-01 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-02 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-03 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-04 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-05 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-06 | 1289715.00 | 1289715.00 |  | yes |
| what_if | target 2026-07 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-08 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-09 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-10 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-11 | 1225229.25 | 1225229.25 |  | yes |
| what_if | target 2026-12 | 1225229.25 | 1225229.25 |  | yes |
| what_if | what_if_achievement 2026-01 | 0.6414 | 0.6414 |  | yes |
| what_if | what_if_achievement 2026-02 | 2.0755 | 2.0755 |  | yes |
| what_if | what_if_achievement 2026-03 | 0.4041 | 0.4041 |  | yes |
| what_if | what_if_achievement 2026-04 | 0.5183 | 0.5183 |  | yes |
| what_if | what_if_achievement 2026-05 | 3.9740 | 3.9740 |  | yes |
| what_if | what_if_achievement 2026-06 | 1.8068 | 1.8068 |  | yes |
| what_if | what_if_achievement 2026-07 | 0.8871 | 0.8871 |  | yes |
| what_if | what_if_achievement 2026-08 | 1.0243 | 1.0243 |  | yes |
| what_if | what_if_achievement 2026-09 | 1.0250 | 1.0250 |  | yes |
| what_if | what_if_achievement 2026-10 | 2.0575 | 2.0575 |  | yes |
| what_if | what_if_achievement 2026-11 | 0.0000 | 0.0000 |  | yes |
| what_if | what_if_achievement 2026-12 | 1.2584 | 1.2584 |  | yes |
| pages | selected_month 2026-03 | 2026-03-01 |  |  |  |
| pages | month_state 2026-03 | fechado |  |  |  |
| pages | rep_status 2026-03 | abaixo |  |  |  |
| pages | closing_text 2026-03 | R$ 1.251.961,65 |  |  |  |
| pages | result_message 2026-03 | Março ficou em 96,9% da meta: faltaram R$ 39.819,75. |  |  |  |
| pages | crm_message 2026-03 | O CRM mostra R$ 12.192,00 a mais; R$ 76,50 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-03 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-03 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-03 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-03 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-03 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-03 | 10.00 | 10.00 |  | yes |
| pages | selected_month 2026-04 | 2026-04-01 |  |  |  |
| pages | month_state 2026-04 | fechado |  |  |  |
| pages | rep_status 2026-04 | abaixo |  |  |  |
| pages | closing_text 2026-04 | R$ 1.072.177,06 |  |  |  |
| pages | result_message 2026-04 | Abril ficou em 82,8% da meta: faltaram R$ 222.451,38. |  |  |  |
| pages | crm_message 2026-04 | O CRM mostra R$ 8.348,00 a mais; R$ 63,00 seguem sem explicação. |  |  |  |
| pages | trust_message 2026-04 | Mês fechado; mudou R$ 0,00 depois do fechamento. 82 avisos abaixo. |  |  |  |
| pages | all_checks 2026-04 | 91.00 | 91.00 |  | yes |
| pages | failed_checks 2026-04 | 82.00 | 82.00 |  | yes |
| pages | quarantined_rows 2026-04 | 6.00 | 6.00 |  | yes |
| pages | missing_files 2026-04 | 0.00 | 0.00 |  | yes |
| pages | replaced_files 2026-04 | 10.00 | 10.00 |  | yes |
