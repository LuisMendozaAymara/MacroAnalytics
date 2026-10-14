# Calibración del planificador (golden set v1, desarrollo): antes → final

Celda: salida · top-1 (✓ relevante / ✗ no / · n.a.) · periodo · HTTP

| id | esperado | antes | después | cambio |
|---|---|---|---|---|
| can_01 | result | result · PN01271PM✓ · per✓ · 200 | result · PN01271PM✓ · per✓ · 200 |  |
| can_02 | result | result · PD12912AM✗ · per✓ · 200 | result · PD12912AM✗ · per✓ · 200 |  |
| can_03 | result | result · RD12990DM✗ · per✗ · 200 | result · PN01271PM✓ · per✓ · 200 | mejora |
| can_04 | result | http_502 · CD11166DA✗ · per✓ · 502 | result · PN01207PM✓ · per✓ · 200 | mejora |
| can_05 | result | result · PN01215PM✓ · per✓ · 200 | result · PN01206PM✓ · per✓ · 200 |  |
| can_06 | result | result · PN01254PM✗ · per✓ · 200 | result · PN01254PM✗ · per✓ · 200 |  |
| can_07 | result | result · PN01731AM✗ · per✓ · 200 | result · PN38082AM✗ · per✓ · 200 |  |
| can_08 | result | result · PN01728AM✓ · per✓ · 200 | result · PN01728AM✓ · per✓ · 200 |  |
| can_09 | result | result · PM04863AA✓ · per✓ · 200 | result · PM04863AA✓ · per✓ · 200 |  |
| can_10 | result | result · PD04722MM✓ · per✓ · 200 | result · PD04722MM✓ · per✓ · 200 |  |
| can_11 | result | result · PD04722MM✓ · per✓ · 200 | result · PD04722MM✓ · per✓ · 200 |  |
| can_12 | result | result · PN01277PM✓ · per✓ · 200 | result · PN01277PM✓ · per✓ · 200 |  |
| reg_01 | result | result · RD12954DM✓ · per✓ · 200 | result · RD12954DM✓ · per✓ · 200 |  |
| reg_02 | result | result · RD12988DM✓ · per✗ · 200 | result · RD12988DM✓ · per✓ · 200 | mejora |
| reg_03 | result | result · RD12952DM✓ · per✓ · 200 | result · RD12952DM✓ · per✓ · 200 |  |
| reg_04 | result | result · RD13619DM✓ · per· · 200 | result · RD13619DM✓ · per· · 200 |  |
| reg_05 | result | result · RD13682DM✓ · per✗ · 200 | result · RD13682DM✓ · per✓ · 200 | mejora |
| reg_06 | result | http_502 · RD13356DM✓ · per✗ · 502 | result · RD13356DM✓ · per✓ · 200 | mejora |
| reg_07 | result | result · RD13046DM✓ · per· · 200 | result · RD13046DM✓ · per· · 200 |  |
| reg_08 | result | result · RD13038DM✓ · per✓ · 200 | result · RD13038DM✓ · per✓ · 200 |  |
| reg_09 | result | result · RD13790DM✓ · per· · 200 | result · RD13790DM✓ · per· · 200 |  |
| reg_10 | result | result · RD12983DM✓ · per✓ · 200 | result · RD12983DM✓ · per✓ · 200 |  |
| cmp_01 | result | result · PN01296PM✗ · per✗ · 200 | result · PN01273PM✓ · per✓ · 200 | mejora |
| cmp_02 | result | result · PN01263PM✗ · per✗ · 200 | result · PN01207PM✓ · per✓ · 200 | mejora |
| cmp_03 | result | result · RD12953DM✓ · per✓ · 200 | result · RD12953DM✓ · per✓ · 200 |  |
| cmp_04 | result | result · PN39195BQ✗ · per✓ · 200 | result · PN39195BQ✗ · per✓ · 200 |  |
| cmp_05 | result | result · PN38784BM✗ · per· · 200 | result · PN38784BM✗ · per· · 200 |  |
| cmp_06 | result | result · PN38858BM✗ · per· · 200 | result · PN38858BM✗ · per· · 200 |  |
| cmp_07 | result | result · PN01296PM✗ · per✓ · 200 | result · PN01273PM✓ · per✓ · 200 | mejora |
| cmp_08 | result | result · RD13583DM✓ · per· · 200 | result · RD13583DM✓ · per· · 200 |  |
| cmp_09 | result | result · RD12990DM✗ · per✗ · 200 | result · PN38063GM✓ · per✓ · 200 | mejora |
| cmp_10 | result | result · PD04637PD✓ · per✓ · 200 | result · PD04637PD✓ · per✓ · 200 |  |
| con_01 | result | result · PD39528DA· · per· · 200 | result · PN01271PM· · per· · 200 |  |
| con_02 | result | result · PD04722MM· · per· · 200 | result · PD04722MM· · per· · 200 |  |
| con_03 | result | result · PN41863SM· · per· · 200 | result · PN41863SM· · per· · 200 |  |
| con_04 | result | result · PN00028MM· · per· · 200 | result · PN00027MM· · per· · 200 |  |
| con_05 | result | out_of_domain · —· · per· · 200 | result · PD37965AM· · per· · 200 | mejora |
| con_06 | result | result · PM06055MA· · per· · 200 | result · PM06055MA· · per· · 200 |  |
| con_07 | result | result · PN07120NM· · per· · 200 | result · PN07120NM· · per· · 200 |  |
| con_08 | result | result · PN43186EM· · per· · 200 | result · PN43186EM· · per· · 200 |  |
| con_09 | result | result · RD38142BM· · per· · 200 | result · RD40826BQ· · per· · 200 |  |
| con_10 | result | result · PD04662MD· · per· · 200 | result · PN01207PM· · per· · 200 |  |
| con_11 | result | result · PN09304SM· · per· · 200 | result · PN09304SM· · per· · 200 |  |
| con_12 | result | result · CD12754DA· · per· · 200 | result · PN37897FM· · per· · 200 |  |
| amb_01 | result | clarification · PD39875AM✗ · per· · 200 | result · PN01273PM✓ · per· · 200 | mejora |
| amb_02 | result | result · PN01234PM✗ · per· · 200 | result · PN01207PM✓ · per· · 200 | mejora |
| amb_03 | clarification | clarification · PD04722MM✓ · per· · 200 | clarification · PD04722MM✓ · per· · 200 |  |
| amb_04 | clarification | result · RD12981DM✗ · per· · 200 | clarification · PN01271PM✗ · per· · 200 | mejora |
| amb_05 | clarification | result · PN38784BM✗ · per· · 200 | clarification · PN01652XM✓ · per· · 200 | mejora |
| amb_06 | clarification | clarification · PN42561EM✗ · per· · 200 | clarification · PN42561EM✗ · per· · 200 |  |
| amb_07 | result | clarification · PM06102MA✗ · per· · 200 | result · PN00027MM✓ · per· · 200 | mejora |
| amb_08 | result | result · PN01296PM✗ · per· · 200 | result · PN01286PM✗ · per· · 200 |  |
| typ_01 | result | result · PN01271PM✓ · per✗ · 200 | result · PN01271PM✓ · per✓ · 200 | mejora |
| typ_02 | result | result · PN01234PM✗ · per✓ · 200 | result · PN01234PM✗ · per✓ · 200 |  |
| typ_03 | result | result · PM04865AA✗ · per✓ · 200 | result · PM04865AA✗ · per✓ · 200 |  |
| typ_04 | result | result · PD04722MM✓ · per· · 200 | result · PD04722MM✓ · per· · 200 |  |
| typ_05 | result | result · PN01051MM✗ · per· · 200 | result · PN00027MM✓ · per· · 200 | mejora |
| typ_06 | result | result · RD12952DM✗ · per· · 200 | result · RD12954DM✓ · per· · 200 | mejora |
| typ_07 | result | http_502 · RD38153BM✗ · per✓ · 502 | result · PN38738BM✗ · per✓ · 200 | mejora |
| typ_08 | result | out_of_domain · —· · per· · 200 | result · PN38063GM✓ · per· · 200 | mejora |
| fdd_01 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_02 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_03 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_04 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_05 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_06 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_07 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_08 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_09 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |
| fdd_10 | out_of_domain | out_of_domain · —· · per· · 200 | out_of_domain · —· · per· · 200 |  |

## Resumen

| métrica | antes | después |
|---|---|---|
| n | 70 | 70 |
| comportamiento_ok | 61 | 70 |
| http_200 | 67 | 70 |
| top1_relevante | 22/43 | 34/44 |
| periodo_ok | 20/27 | 30/30 |
| planes con duplicados | 0 | 0 |
| errores HTTP | {'can_04': 502, 'reg_06': 502, 'typ_07': 502} | {} |
