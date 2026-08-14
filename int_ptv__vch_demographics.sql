{{
  config(
    materialized = 'table',
    )
}}

with demo as (
  select
      cd,
      cycle_year,
      n,
      turnout,
      twoway_pres,
      twoway_senate,
      twoway_gov,
      twoway_ushouse,

      -- creating the cat column
      case
        when catalist_cat1 = 'Party Registration' then 'Registered Partisanship'
        when catalist_cat1 = 'Vote Choice Index (2024)' then 'Modeled Partisanship'
        when catalist_cat1 = 'College' then 'College'
        when catalist_cat1 = 'Gender' then 'Sex'
        when catalist_cat1 = 'Age (3 Breaks)' then 'Age'
        when catalist_cat1 = 'Race' then 'Race'
        when catalist_cat1 in ('Age (3 Breaks) / Race', 'Race Binary','Race / Gender','Race / College') then 'Custom Race'
        else 'N/A'
      end as cat,

      -- creating internal_cat column

      case
        when catalist_cat1 = 'Party Registration' then 'cycle_party_reg'
        when catalist_cat1 = 'Vote Choice Index (2024)' then 'cycle_party_modeled'
        when catalist_cat1 = 'College' then 'cycle_college_graduate_binary'
        when catalist_cat1 = 'Gender' then 'cycle_sex'
        when catalist_cat1 = 'Age (3 Breaks)' then 'cycle_age_cat_simple'
        when catalist_cat1 = 'Race' then 'cycle_race'
        when catalist_cat1 = 'Race / Gender' then 'cycle_race_gender'
        when catalist_cat1 = 'Race / College' and catalist_grp1 in ('White Non-College', 'White College') then 'cycle_college_graduate_race_binary'
        when catalist_cat1 = 'Race / College' and catalist_grp1 in ('Latino College', 'Latino Non-College') then 'cycle_college_race'
        when catalist_cat1 = 'Age (3 Breaks) / Race' then 'cycle_race_age'
        else 'N/A'
      end as internal_cat,

      -- creating demo column
      case
        -- specific cd / group combinations
        when cd = 'CA-45' and catalist_grp1 = 'Vietnamese AAPI' then 'Vietnamese'
        when cd = 'CA-45' and catalist_grp1 = 'Other AAPI' then 'Other AANHPI'
        when cd = 'FL-27' and catalist_grp1 = 'Cuban Latino' then 'Cuban Hisp / Latino'
        when cd in ('FL-27', 'NJ-09') and catalist_grp1 = 'Other Latino' then 'Other Hisp / Latino'
        when cd = 'NJ-09' and catalist_grp1 = 'Puerto Rican Latino' then 'Puerto Rican Hisp / Latino'
        when cd = 'NJ-09' and catalist_grp1 = 'Dominican Latino' then 'Dominican Hisp / Latino'
        when cd = 'AK-01' and catalist_grp1 = 'Native' then 'AK Native / Native'
        when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48') and catalist_grp1 in ('Latina Women') then 'Hisp / Latina Women'
        when cd in ('NM-02', 'TX-34','CA-09','CA-22','CA-13','CA-21','CA-48') and catalist_grp1 in ('Latino Men') then 'Hisp / Latino Men' 
        when cd in ('CA-13','CA-22','TX-28') and catalist_grp1 = 'Latino College' then 'Hispanic College'
        when cd in ('CA-13','CA-22','TX-28') and catalist_grp1 = 'Latino Non-College' then 'Hispanic Non-College'
        when cd = 'TX-15' and catalist_grp1 in ('Latino / Currently 18-39') then 'Hisp / Latino Under 40'
        when cd = 'TX-15' and catalist_grp1 in ('Latino / Currently 40-64','Latino / Currently 65+') then 'Hisp / Latino 40+'
        
        -- general group clean up (join this on crosswalk once it's made)
        when catalist_grp1 in ('Currently 18-39') then '18 to 39'
        when catalist_grp1 in ('Currently 40-64') then '40 to 64'
        when catalist_grp1 in ('Currently 65+') then '65 plus'
        when catalist_grp1 = 'Republican (0-30)' then 'Republican'
        when catalist_grp1 = 'Middle (30-70)' then 'Independent / Other'
        when catalist_grp1 = 'Democrat (70-100)' then 'Democrat'
        when catalist_grp1 = 'Ind/Other/Unknown' then 'Independent / Other'
        when catalist_grp1 = 'Black' then 'African American / Black'
        when catalist_grp1 in ('Latino') then 'Hispanic / Latino'
        when catalist_grp1 in ('AAPI') then 'AANHPI'
        
        -- for all other relevant records, use the original group name
        else catalist_grp1
      end as demo

  from
      {{ref('stg_catalist_vch_wide')}}
  where
      row_type = 'VCH One Way'

),

custom_race as (
  select
    cd,
    cycle_year,
    n,
    turnout,
    twoway_pres,
    twoway_senate,
    twoway_gov,
    twoway_ushouse,
    -- creating the cat column
    'Custom Race' as cat,
    'cycle_race_custom' as internal_cat,
  
    -- custom demos
    case
      when cd in ('NC-01','NY-04','VA-07','IN-01','TN-05') and catalist_cat1 in ('Race') and catalist_grp1 in ('Black') then 'African American / Black'
      when cd in ('NC-01','NY-04','VA-07','IN-01','TN-05') and catalist_cat1 in ('Race') and catalist_grp1 not in ('Black','White') then 'Non-Black VOC'
      when cd = 'NY-03' and catalist_cat1 in ('Race') and catalist_grp1 in ('AAPI') then 'AANHPI'
      when cd = 'NY-03' and catalist_cat1 in ('Race') and catalist_grp1 not in ('AAPI','White') then 'Non-AANHPI VOC'
      when cd = 'NM-02' and catalist_cat1 in ('Race') and catalist_grp1 in ('Latino') then 'Hispanic / Latino'
      when cd = 'NM-02' and catalist_cat1 in ('Race') and catalist_grp1 not in ('Latino') then 'Non-Hispanic'
      when cd = 'AK-01' and catalist_cat1 in ('Race') and catalist_grp1 not in ('Native', 'White') then 'Non-White, Non-Native'
    else 'N/A' end as demo, 

  from
    {{ref('stg_catalist_vch_wide')}}

  where row_type = 'VCH One Way'
),

custom_non_white as (
  select
    cd,
    cycle_year,
    n,
    turnout,
    twoway_pres,
    twoway_senate,
    twoway_gov,
    twoway_ushouse,
    -- creating the cat column
    'Custom Race' as cat,
    'cycle_race_non_white' as internal_cat,
  
    -- custom demos
    case
      when catalist_cat1 in ('Race') and catalist_grp1 not in ('White') then 'Non-White'
    else 'N/A' end as demo, 

  from
    {{ref('stg_catalist_vch_wide')}}

  where row_type = 'VCH One Way'
),

--building out the custom partisanship stuff
party_registered as (
  select
    cd,
    cycle_year,
    n,
    turnout,
    twoway_pres,
    twoway_senate,
    twoway_gov,
    twoway_ushouse,
    case 
      when catalist_grp1 = 'Ind/Other/Unknown' then 'Independent / Other'
    else catalist_grp1 end as demo
  from
    {{ref('stg_catalist_vch_wide')}}
  where row_type = 'VCH One Way' and catalist_cat1 = 'Party Registration'
),

party_modeled as (
  -- isolate the 'Vote Choice Index' (modeled) data
  select
    cd,
    cycle_year,
    n,
    turnout,
    twoway_pres,
    twoway_senate,
    twoway_gov,
    twoway_ushouse,
    case 
      when catalist_grp1 = 'Republican (0-30)' then 'Republican'
      when catalist_grp1 = 'Middle (30-70)' then 'Independent / Other'
      when catalist_grp1 = 'Democrat (70-100)' then 'Democrat'
    else null end as demo
  from
    {{ref('stg_catalist_vch_wide')}}
  where row_type = 'VCH One Way' and catalist_cat1 = 'Vote Choice Index (2024)'
),

custom_partisanship as (
  select
    coalesce(r.cd, m.cd) as cd,
    coalesce(r.cycle_year, m.cycle_year) as cycle_year,
    'Combined Partisanship' as cat,
    'cycle_party_combined' as internal_cat,
    coalesce(r.demo, m.demo) as demo,
    coalesce(r.n, m.n) as n,
    coalesce(r.turnout, m.turnout) as turnout,
    coalesce(r.twoway_pres, m.twoway_pres) as twoway_pres,
    coalesce(r.twoway_senate, m.twoway_senate) as twoway_senate,
    coalesce(r.twoway_gov, m.twoway_gov) as twoway_gov,
    coalesce(r.twoway_ushouse, m.twoway_ushouse) as twoway_ushouse
  from party_registered as r
  full outer join party_modeled as m
    on r.cd = m.cd and r.cycle_year = m.cycle_year and r.demo = m.demo
),

--pulling topline data from ncec instead of vch to match what is in the target tracker

ncec_toplines as (
  select
    cd,
    cycle_year,
    'All' as cat,
    'cycle_all' as internal_cat,
    'All' as demo,
    1 as n,
    1 as turnout,
    coalesce(
        max(case when metric_name = 'dem2way.pres' then metric_value else null end),
        max(case when metric_name = 'dem2way.pres_prelim' then metric_value else null end)
    ) as twoway_pres,
    coalesce(
        max(case when metric_name = 'dem2way.ussen' then metric_value else null end),
        max(case when metric_name = 'dem2way.ussen_prelim' then metric_value else null end)
    ) as twoway_senate,
    coalesce(
        max(case when metric_name = 'dem2way.gov' then metric_value else null end),
        max(case when metric_name = 'dem2way.gpv_prelim' then metric_value else null end)
    ) as twoway_gov,
    coalesce(
        max(case when metric_name = 'dem2way.ushse' then metric_value else null end),
        max(case when metric_name = 'dem2way.ushse_prelim' then metric_value else null end)
    ) as twoway_ushouse
  from {{ref('stg_long_ncec_metrics')}}
    where summary_level = 'CD (US HOUSE)'
    and metric_name in ('dem2way.pres', 'dem2way.ussen', 'dem2way.gov', 'dem2way.ushse','dem2way.pres_prelim', 'dem2way.ussen_prelim', 'dem2way.gov_prelim', 'dem2way.ushse_prelim')
    and geo_metric_recency = 1
  group by 1, 2
),

ncec_media_market as (
  select
    cd,
    cycle_year,
    'Media Market' as cat,
    'cycle_media_market' as internal_cat,
    media_market as demo,
    1 as n,
    1 as turnout,
    coalesce(
        max(case when metric_name = 'dem2way.pres' then metric_value else null end),
        max(case when metric_name = 'dem2way.pres_prelim' then metric_value else null end)
    ) as twoway_pres,
    coalesce(
        max(case when metric_name = 'dem2way.ussen' then metric_value else null end),
        max(case when metric_name = 'dem2way.ussen_prelim' then metric_value else null end)
    ) as twoway_senate,
    coalesce(
        max(case when metric_name = 'dem2way.gov' then metric_value else null end),
        max(case when metric_name = 'dem2way.gpv_prelim' then metric_value else null end)
    ) as twoway_gov,
    coalesce(
        max(case when metric_name = 'dem2way.ushse' then metric_value else null end),
        max(case when metric_name = 'dem2way.ushse_prelim' then metric_value else null end)
    ) as twoway_ushouse
  from {{ref('stg_long_ncec_metrics')}} ncec
    where summary_level = 'MEDIA MARKET, CD'
    and metric_name in ('dem2way.pres', 'dem2way.ussen', 'dem2way.gov', 'dem2way.ushse','dem2way.pres_prelim', 'dem2way.ussen_prelim', 'dem2way.gov_prelim', 'dem2way.ushse_prelim')
    and geo_metric_recency = 1
  group by cd, cycle_year, media_market
),

ncec_county as (
  select
    cd,
    cycle_year,
    'County' as cat,
    'cycle_county_name' as internal_cat,
    county_name as demo,
    1 as n,
    1 as turnout,
    coalesce(
        max(case when metric_name = 'dem2way.pres' then metric_value else null end),
        max(case when metric_name = 'dem2way.pres_prelim' then metric_value else null end)
    ) as twoway_pres,
    coalesce(
        max(case when metric_name = 'dem2way.ussen' then metric_value else null end),
        max(case when metric_name = 'dem2way.ussen_prelim' then metric_value else null end)
    ) as twoway_senate,
    coalesce(
        max(case when metric_name = 'dem2way.gov' then metric_value else null end),
        max(case when metric_name = 'dem2way.gpv_prelim' then metric_value else null end)
    ) as twoway_gov,
    coalesce(
        max(case when metric_name = 'dem2way.ushse' then metric_value else null end),
        max(case when metric_name = 'dem2way.ushse_prelim' then metric_value else null end)
    ) as twoway_ushouse
  from {{ref('stg_long_ncec_metrics')}} ncec
    where summary_level = 'COUNTY, CD'
    and metric_name in ('dem2way.pres', 'dem2way.ussen', 'dem2way.gov', 'dem2way.ushse','dem2way.pres_prelim', 'dem2way.ussen_prelim', 'dem2way.gov_prelim', 'dem2way.ushse_prelim')
    and geo_metric_recency = 1
  group by cd, cycle_year, county_name
),

ncec_custom_geo as (
  select
    cd,
    cycle_year,
    'Custom Geography' as cat,
    'cycle_custom_geo' as internal_cat,
    custom_geo as demo,
    1 as n,
    1 as turnout,
    coalesce(
        max(case when metric_name = 'dem2way.pres' then metric_value else null end),
        max(case when metric_name = 'dem2way.pres_prelim' then metric_value else null end)
    ) as twoway_pres,
    coalesce(
        max(case when metric_name = 'dem2way.ussen' then metric_value else null end),
        max(case when metric_name = 'dem2way.ussen_prelim' then metric_value else null end)
    ) as twoway_senate,
    coalesce(
        max(case when metric_name = 'dem2way.gov' then metric_value else null end),
        max(case when metric_name = 'dem2way.gpv_prelim' then metric_value else null end)
    ) as twoway_gov,
    coalesce(
        max(case when metric_name = 'dem2way.ushse' then metric_value else null end),
        max(case when metric_name = 'dem2way.ushse_prelim' then metric_value else null end)
    ) as twoway_ushouse
  from {{ref('stg_long_ncec_metrics')}} ncec
    where summary_level = 'CUSTOM GEO'
    and metric_name in ('dem2way.pres', 'dem2way.ussen', 'dem2way.gov', 'dem2way.ushse','dem2way.pres_prelim', 'dem2way.ussen_prelim', 'dem2way.gov_prelim', 'dem2way.ushse_prelim')
    and geo_metric_recency = 1
  group by cd, cycle_year, custom_geo
),

--unioning topline data with demo data
unioned_demo as (
  select
    d.cd,
    d.cycle_year,
    d.cat,
    d.internal_cat,
    d.demo,
    d.n,
    d.turnout,
    d.twoway_pres,
    d.twoway_senate,
    d.twoway_gov,
    d.twoway_ushouse,
  from demo d
  where d.cat not in ('N/A')

  union distinct

  select
    cr.cd,
    cr.cycle_year,
    cr.cat,
    cr.internal_cat,
    cr.demo,
    cr.n,
    cr.turnout,
    cr.twoway_pres,
    cr.twoway_senate,
    cr.twoway_gov,
    cr.twoway_ushouse,
  from custom_race cr
  where cr.demo not in ('N/A')

  union distinct

  select
    cw.cd,
    cw.cycle_year,
    cw.cat,
    cw.internal_cat,
    cw.demo,
    cw.n,
    cw.turnout,
    cw.twoway_pres,
    cw.twoway_senate,
    cw.twoway_gov,
    cw.twoway_ushouse,
  from custom_non_white cw
  where cw.demo not in ('N/A')

  union distinct

  select
    cp.cd,
    cp.cycle_year,
    cp.cat,
    cp.internal_cat,
    cp.demo,
    cp.n,
    cp.turnout,
    cp.twoway_pres,
    cp.twoway_senate,
    cp.twoway_gov,
    cp.twoway_ushouse,
  from custom_partisanship cp

  union distinct

  select
    nt.cd,
    nt.cycle_year,
    nt.cat,
    nt.internal_cat,
    nt.demo,
    nt.n,
    nt.turnout,
    nt.twoway_pres,
    nt.twoway_senate,
    nt.twoway_gov,
    nt.twoway_ushouse
  from ncec_toplines nt

  union distinct

  select
    nmm.cd,
    nmm.cycle_year,
    nmm.cat,
    nmm.internal_cat,
    nmm.demo,
    nmm.n,
    nmm.turnout,
    nmm.twoway_pres,
    nmm.twoway_senate,
    nmm.twoway_gov,
    nmm.twoway_ushouse
  from ncec_media_market nmm

  union distinct

  select
    nc.cd,
    nc.cycle_year,
    nc.cat,
    nc.internal_cat,
    nc.demo,
    nc.n,
    nc.turnout,
    nc.twoway_pres,
    nc.twoway_senate,
    nc.twoway_gov,
    nc.twoway_ushouse
  from ncec_county nc

  union distinct

  select
    ncg.cd,
    ncg.cycle_year,
    ncg.cat,
    ncg.internal_cat,
    ncg.demo,
    ncg.n,
    ncg.turnout,
    ncg.twoway_pres,
    ncg.twoway_senate,
    ncg.twoway_gov,
    ncg.twoway_ushouse
  from ncec_custom_geo ncg
),

--must aggregate again since grouping other races together in demo and custom_demo causes duplicates
aggregated_unioned_demo as (
  select
    cd,
    cycle_year,
    cat,
    internal_cat,
    demo,
    sum(n * turnout * twoway_pres) / nullif(sum(n * turnout), 0) as twoway_pres,
    sum(n * turnout * twoway_senate) / nullif(sum(n * turnout), 0) as twoway_senate,
    sum(n * turnout * twoway_gov) / nullif(sum(n * turnout), 0) as twoway_gov,
    sum(n * turnout * twoway_ushouse) / nullif(sum(n * turnout), 0) as twoway_ushouse
  from
    unioned_demo ud
  group by
    cd, cycle_year, cat, internal_cat, demo
)

select 
  *
from aggregated_unioned_demo aud




